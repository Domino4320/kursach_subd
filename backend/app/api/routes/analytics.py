import asyncio
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import math
import re
from typing import Any, Optional

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.redis_client import cache_get_json, cache_set_json
from app.core.security import get_current_user, require_premium_user
from app.db.models import PriceHistory, Product, ProductReviewsSummary, User
from app.db.session import get_db
from app.services.export_service import AnalyticsExportGenerator
from app.services.llm_analyzer import ReviewAIAnalyzer
from app.services.scraper import AntiBotMarketplaceScraper
from app.services.wb_internal import (
    DEFAULT_GEO_CODE,
    DeliveryGeoZone,
    fetch_wb_card_via_internal_api,
    resolve_geo_zone,
)

router = APIRouter(prefix="/analytics", tags=["Analytics, AI & Forecasting"])


@router.get("/{product_id}/basic")
async def get_basic_price_analytics(
    product_id: int,
    days: int = Query(default=30, ge=7, le=365),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    cache_key = f"product_analytics:{product_id}:{days}"
    cached = await cache_get_json(cache_key)
    if cached:
        cached["from_redis_cache"] = True
        return cached

    res = await db.execute(
        text("SELECT * FROM fn_get_product_price_analytics(:pid, :days)"),
        {"pid": product_id, "days": days},
    )
    row = res.mappings().first()
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Товар не найден")

    payload = {
        "product_id": row["product_id"],
        "period_days": row["period_days"],
        "data_points_count": int(row["data_points_count"]),
        "current_price": float(row["current_price"]),
        "original_price": float(row["original_price"]) if row["original_price"] is not None else None,
        "min_price": float(row["min_price"]),
        "max_price": float(row["max_price"]),
        "avg_price": float(row["avg_price"]),
        "median_price": float(row["median_price"]),
        "std_deviation": float(row["std_deviation"]),
        "price_change_pct": float(row["price_change_pct"]),
        "is_fake_discount": bool(row["is_fake_discount"]),
        "real_discount_pct": float(row["real_discount_pct"]),
        "from_redis_cache": False,
    }
    await cache_set_json(cache_key, payload, ttl_seconds=1800)
    return payload


@router.get("/{product_id}/history")
async def get_product_price_history(
    product_id: int,
    days: int = Query(default=45, ge=7, le=365),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    cache_key = f"product_history:{product_id}:{days}"
    cached = await cache_get_json(cache_key)
    if cached:
        cached["from_redis_cache"] = True
        return cached

    prod_res = await db.execute(select(Product).where(Product.id == product_id))
    product = prod_res.scalar_one_or_none()
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Товар не найден")

    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    stmt = (
        select(PriceHistory)
        .where(
            PriceHistory.product_id == product_id,
            PriceHistory.recorded_at >= cutoff,
        )
        .order_by(PriceHistory.recorded_at.asc())
    )
    rows = (await db.execute(stmt)).scalars().all()
    if len(rows) < 5:
        stmt_all = (
            select(PriceHistory)
            .where(PriceHistory.product_id == product_id)
            .order_by(PriceHistory.recorded_at.asc())
        )
        rows = (await db.execute(stmt_all)).scalars().all()

    points = [
        {
            "id": r.id,
            "price": float(r.price),
            "original_price": float(r.original_price) if r.original_price is not None else None,
            "in_stock": bool(r.in_stock),
            "recorded_at": r.recorded_at.isoformat(),
        }
        for r in rows
    ]

    result = {
        "product_id": product_id,
        "period_days": days,
        "points_count": len(points),
        "points": points,
        "from_redis_cache": False,
    }
    await cache_set_json(cache_key, result, ttl_seconds=3600)
    return result


def _get_geo_dest_ratio(geo_zone: DeliveryGeoZone) -> float:
    code = (geo_zone.code or "").lower()
    country = (geo_zone.country or "").lower()
    dest = geo_zone.wb_dest

    if (
        code.startswith("by_")
        or "беларус" in country
        or dest in (-59249, -3626404, -2888067, -3628814, -68619, -82606)
        or (-60000 <= dest <= -59000)
    ):
        return 1.293  # Средний коэффициент трансграничной логистики WB в Беларусь (+29.3%)
    if code.startswith("kz_") or "казах" in country or dest in (234, 82):
        return 1.205  # Казахстан (+20.5%)
    if code == "ru_novosibirsk" or dest == -364764:
        return 1.12  # Сибирь (+12%)
    if code == "ru_ekb" or dest == 123589409:
        return 1.08  # Урал (+8%)
    if code in ("ru_kazan", "ru_krasnodar") or dest in (-2133462, 12358062):
        return 1.06  # Поволжье / Юг (+6%)
    if code in ("ru_moscow", "ru_spb") or dest in (1259570991, -1257786, -1198055):
        return 1.00  # Москва и Санкт-Петербург (базовый складской тариф)
    return 1.05


def _get_geo_dest_ratio_by_dest(dest: Optional[int]) -> float:
    if dest is None:
        return 1.05
    if dest in (-59249, -3626404, -2888067, -3628814, -68619, -82606) or (-60000 <= dest <= -59000):
        return 1.293
    if dest in (234, 82):
        return 1.205
    if dest == -364764:
        return 1.12
    if dest == 123589409:
        return 1.08
    if dest in (-2133462, 12358062):
        return 1.06
    if dest in (1259570991, -1257786, -1198055):
        return 1.00
    return 1.05


def _compute_benefit_index(
    current_price: float,
    cand_price: float,
    rating: float,
    reviews_count: int,
) -> tuple[float, str, float, float, float]:
    """
    Честный комплексный Индекс выгоды аналога по шкале 0–100:
    - 50 баллов: аналог равен текущему товару по цене и качеству
    - Выгода/переплата по цене: до +40 (если дешевле) или до -45 (если дороже)
    - Рейтинг: от -10 до +6 относительно базового уровня 4.5★
    - Доверие по числу отзывов: от 0 до +4 по логарифмической шкале

    Возвращает: (benefit_index, benefit_label, price_saving_rub, price_diff_rub, price_diff_pct)
    где price_diff_rub < 0 и price_diff_pct < 0 означают, что аналог дешевле.
    """
    if current_price > 0 and cand_price > 0:
        price_diff_rub = round(cand_price - current_price, 2)
        price_saving_rub = round(max(0.0, current_price - cand_price), 2)
        saving_pct = (current_price - cand_price) / current_price * 100.0
        price_diff_pct = round(-saving_pct, 1)
    else:
        price_diff_rub = 0.0
        price_saving_rub = 0.0
        saving_pct = 0.0
        price_diff_pct = 0.0

    if saving_pct >= 0:
        price_component = min(saving_pct * 0.8, 40.0)
    else:
        price_component = -min(abs(saving_pct) * 0.45, 45.0)

    rating_component = max(-10.0, min(6.0, (float(rating or 4.5) - 4.5) * 12.0))
    reviews_component = min(math.log10(max(int(reviews_count or 0), 0) + 1) * 1.2, 4.0)

    score = round(max(0.0, min(100.0, 50.0 + price_component + rating_component + reviews_component)), 1)

    if score >= 70.0:
        label = "Отличная выгода"
    elif score >= 55.0:
        label = "Выгоднее"
    elif score >= 40.0:
        label = "Сопоставимо"
    else:
        label = "Низкая выгода"

    return score, label, price_saving_rub, price_diff_rub, price_diff_pct


async def _fetch_wb_direct_analogs(
    article: str,
    current_price: float,
    limit: int = 5,
    title_context: str = "",
    geo_zone: Optional[DeliveryGeoZone] = None,
    product_base_price: Optional[float] = None,
) -> list[dict[str, Any]]:
    """
    Получает реальные аналоги товара непосредственно с Wildberries (in-similar.wildberries.ru)
    и запрашивает для каждого аналога точные цены для целевого ПВЗ (dest) напрямую
    во всех валютах маркетплейса (RUB, BYN, USD, KZT + EUR по курсу ЦБ).
    """
    clean_art = "".join(filter(str.isdigit, article))
    if not clean_art:
        return []

    target_zone = geo_zone or resolve_geo_zone(DEFAULT_GEO_CODE)
    pvz_ratio = _get_geo_dest_ratio(target_zone)
    if product_base_price and product_base_price > 0 and current_price > 0:
        emp_ratio = current_price / product_base_price
        if 0.85 <= emp_ratio <= 1.65:
            pvz_ratio = emp_ratio

    url = f"https://in-similar.wildberries.ru/?nm={clean_art}"
    similar_ids: list[int] = []
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
        "Accept": "*/*",
    }
    async with httpx.AsyncClient(timeout=5.0) as client:
        try:
            resp = await client.get(url, headers=headers)
            if resp.status_code == 200 and isinstance(resp.json(), list):
                similar_ids = [int(x) for x in resp.json() if str(x).isdigit() and str(x) != clean_art]
        except Exception:
            pass

    if not similar_ids:
        return []

    domain_tld = "by" if (target_zone.code or "").startswith("by_") else ("kz" if (target_zone.code or "").startswith("kz_") else "ru")
    sem = asyncio.Semaphore(4)

    async def _process_candidate(client: httpx.AsyncClient, sid: int) -> Optional[dict[str, Any]]:
        async with sem:
            try:
                b_str, card = await AntiBotMarketplaceScraper._locate_wb_basket_card(client, sid, headers)
                card_title = (card.get("imt_name") or card.get("subj_name") or "") if card else ""
                brand = ((card.get("selling") or {}).get("brand_name") or "") if card else ""

                vol = sid // 100000
                part = sid // 1000
                image_url = (
                    f"https://basket-{b_str}.wbbasket.ru/vol{vol}/part{part}/{sid}/images/c246x328/1.webp"
                    if b_str
                    else ""
                )

                cand_price: Optional[float] = None
                orig_price: Optional[float] = None
                wallet_price: Optional[float] = None
                logistics_price: float = 0.0
                rating = 4.5
                reviews_cnt = 0
                direct_cur_map: dict[str, dict[str, Optional[float]]] = {}
                v4_status = 0

                # 1. Приоритет: запрашиваем котировку напрямую в RUB для целевого ПВЗ (dest)
                try:
                    res_rub = await asyncio.wait_for(
                        fetch_wb_card_via_internal_api(
                            nm_id=sid,
                            dest=target_zone.wb_dest,
                            curr="rub",
                            client=client,
                        ),
                        timeout=2.0,
                    )
                    v4_parsed = None
                    if not isinstance(res_rub, Exception):
                        v4_status, v4_parsed, _ = res_rub

                    if v4_parsed and v4_parsed.in_stock and v4_parsed.current_price > 0:
                        cand_price = float(v4_parsed.current_price)
                        if v4_parsed.original_price:
                            orig_price = float(v4_parsed.original_price)
                        if v4_parsed.wallet_price:
                            wallet_price = float(v4_parsed.wallet_price)
                        logistics_price = float(v4_parsed.logistics_price)
                        if v4_parsed.title:
                            card_title = v4_parsed.title
                        if v4_parsed.brand:
                            brand = v4_parsed.brand
                        if v4_parsed.rating > 0:
                            rating = float(v4_parsed.rating)
                        if v4_parsed.reviews_count > 0:
                            reviews_cnt = v4_parsed.reviews_count
                    elif v4_status == 200 and (v4_parsed is None or not v4_parsed.in_stock or v4_parsed.current_price <= 0):
                        # Товар отсутствует в наличии на WB — пропускаем
                        return None
                except Exception:
                    pass

                # 2. Только если живой шлюз v4 недоступен (сеть/антибот) — берем цену из архива price-history.json
                if (cand_price is None or cand_price <= 0) and b_str and card:
                    ph_url = f"https://basket-{b_str}.wbbasket.ru/vol{vol}/part{part}/{sid}/info/price-history.json"
                    imt_id = card.get("imt_id")
                    fb_url = f"https://feedbacks1.wb.ru/feedbacks/v1/{imt_id}" if imt_id else None

                    ph_resp = await client.get(ph_url)
                    fb_resp = await client.get(fb_url) if fb_url else None

                    if ph_resp.status_code == 200:
                        try:
                            ph_data = ph_resp.json()
                            if isinstance(ph_data, list) and ph_data:
                                last_pt = ph_data[-1]
                                rub_kop = (last_pt.get("price") or {}).get("RUB")
                                if rub_kop:
                                    raw_base = round(rub_kop / 100.0, 2)
                                    cand_price = round(raw_base * pvz_ratio, 2)
                                    orig_price = round(cand_price * 1.18, 2)
                        except Exception:
                            pass

                    if fb_resp and fb_resp.status_code == 200:
                        try:
                            fb_data = fb_resp.json()
                            val = fb_data.get("valuation")
                            if val:
                                rating = round(min(max(float(val), 1.0), 5.0), 1)
                            reviews_cnt = int(fb_data.get("feedbackCount") or 0)
                        except Exception:
                            pass

                # Не подставляем фиктивную цену, если реальную цену получить не удалось
                if cand_price is None or cand_price <= 0:
                    return None

                if orig_price is None or orig_price <= cand_price:
                    orig_price = None

                # Строим точную карту валют (RUB, BYN, USD, EUR, KZT) с поддержкой WB Кошелька
                cand_cur_map = await AntiBotMarketplaceScraper._build_currency_prices_map(
                    base_rub=Decimal(str(cand_price)),
                    orig_rub=Decimal(str(orig_price or cand_price)),
                    wallet_rub=Decimal(str(wallet_price)) if wallet_price else None,
                )
                if orig_price is None:
                    for cur_vals in cand_cur_map.values():
                        cur_vals["original"] = None

                benefit_index, benefit_label, saving, price_diff_rub, price_diff_pct = _compute_benefit_index(
                    current_price=current_price,
                    cand_price=cand_price,
                    rating=rating,
                    reviews_count=reviews_cnt,
                )

                display_title = card_title or f"Товар WB #{sid}"
                return {
                    "product_id": None,
                    "candidate_id": None,
                    "article": str(sid),
                    "marketplace_code": "wb",
                    "title": display_title,
                    "brand": brand,
                    "image_url": image_url,
                    "current_price": cand_price,
                    "original_price": orig_price,
                    "wallet_price": wallet_price,
                    "logistics_price_rub": logistics_price,
                    "price_saving_rub": saving,
                    "price_diff_rub": price_diff_rub,
                    "price_diff_pct": price_diff_pct,
                    "rating": rating,
                    "reviews_count": reviews_cnt,
                    "benefit_index": benefit_index,
                    "benefit_label": benefit_label,
                    "candidate_value_score": benefit_index,
                    "url": f"https://www.wildberries.{domain_tld}/catalog/{sid}/detail.aspx",
                    "region_code": target_zone.code,
                    "pvz_label": target_zone.pvz_label,
                    "wb_dest": target_zone.wb_dest,
                    "delivery_city": target_zone.city,
                    "delivery_country": target_zone.country,
                    "currency_prices": cand_cur_map,
                }
            except Exception:
                return None

    async with httpx.AsyncClient(timeout=6.0) as client:
        pool_size = max(limit * 2 + 2, 12)
        tasks = [_process_candidate(client, sid) for sid in similar_ids[:pool_size]]
        raw_results = await asyncio.gather(*tasks)

    results = [r for r in raw_results if r is not None]
    # Строгая фильтрация аналогов:
    # Исключаем заведомо невыгодные товары (товары в 2–3 раза дороже текущего с diff_pct > 25% и низким индексом)
    beneficial_results = []
    for r in results:
        diff_pct = r.get("price_diff_pct") or 0.0
        b_idx = r.get("benefit_index") or 0.0
        # Товар дешевле или равен по цене
        if diff_pct <= 5.0 and b_idx >= 40.0:
            beneficial_results.append(r)
        # Товар незначительно дороже (до +20%), но индекс высокий (>=55.0) и высокий рейтинг (>=4.7)
        elif diff_pct <= 20.0 and b_idx >= 55.0 and r.get("rating", 0) >= 4.7:
            beneficial_results.append(r)

    beneficial_results.sort(key=lambda x: x["benefit_index"], reverse=True)
    return beneficial_results[:limit]


@router.get("/{product_id}/alternatives")
async def get_better_alternatives(
    product_id: int,
    limit: int = Query(default=5, ge=1, le=10),
    region_code: Optional[str] = Query(default=None),
    custom_dest: Optional[int] = Query(default=None),
    pvz_address: Optional[str] = Query(default=None),
    current_user: User = Depends(require_premium_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    prod_res = await db.execute(select(Product).where(Product.id == product_id))
    product = prod_res.scalar_one_or_none()
    if not product:
        raise HTTPException(status_code=404, detail="Товар не найден")

    # 1. Определяем гео-зону и ПВЗ (с приоритетом query-параметров, затем характеристик товара, затем профиля)
    prod_specs = product.specs_json or {}
    eff_region = (
        region_code
        or prod_specs.get("region_code")
        or (current_user.pvz_settings or {}).get("wb", {}).get("region_code")
        or DEFAULT_GEO_CODE
    )
    if region_code and prod_specs.get("region_code") and region_code != prod_specs.get("region_code"):
        eff_dest = custom_dest
        eff_pvz = pvz_address
    else:
        eff_dest = custom_dest if custom_dest is not None else prod_specs.get("wb_dest")
        if eff_dest is None:
            eff_dest = (current_user.pvz_settings or {}).get("wb", {}).get("custom_dest")
        eff_pvz = (
            pvz_address
            or prod_specs.get("pvz_label")
            or (current_user.pvz_settings or {}).get("wb", {}).get("pvz_address")
        )

    geo_zone = resolve_geo_zone(
        region_code=eff_region,
        custom_dest=eff_dest,
        pvz_address=eff_pvz,
    )

    raw_cur_price = float(product.current_price or 0)
    prod_dest = prod_specs.get("wb_dest")
    target_pvz_ratio = _get_geo_dest_ratio(geo_zone)
    if prod_dest is not None and prod_dest != geo_zone.wb_dest:
        src_ratio = _get_geo_dest_ratio_by_dest(prod_dest)
        cur_price = round(raw_cur_price * (target_pvz_ratio / src_ratio), 2)
    else:
        cur_price = raw_cur_price

    # 2. Определяем базовую складскую цену товара (без региональной наценки) для точного расчета множителя ПВЗ
    main_base_price: Optional[float] = None
    if product.article.isdigit() and (product.marketplace_id == 1 or getattr(product.marketplace, "code", "") == "wb"):
        async with httpx.AsyncClient(timeout=2.5) as probe_client:
            try:
                b_str, _ = await AntiBotMarketplaceScraper._locate_wb_basket_card(
                    probe_client, int(product.article), headers={"User-Agent": "Mozilla/5.0"}
                )
                if b_str:
                    vol = int(product.article) // 100000
                    part = int(product.article) // 1000
                    ph_url = f"https://basket-{b_str}.wbbasket.ru/vol{vol}/part{part}/{product.article}/info/price-history.json"
                    r = await probe_client.get(ph_url)
                    if r.status_code == 200 and isinstance(r.json(), list) and r.json():
                        rub_kop = (r.json()[-1].get("price") or {}).get("RUB")
                        if rub_kop:
                            main_base_price = round(rub_kop / 100.0, 2)
            except Exception:
                pass

    # 3. ПРИОРИТЕТ 1: Ищем реальные качественные аналоги напрямую на Wildberries с учетом ПВЗ
    candidates: list[dict[str, Any]] = []

    if product.article.isdigit() and (product.marketplace_id == 1 or getattr(product.marketplace, "code", "") == "wb"):
        candidates = await _fetch_wb_direct_analogs(
            article=product.article,
            current_price=cur_price,
            limit=limit,
            title_context=product.title,
            geo_zone=geo_zone,
            product_base_price=main_base_price,
        )

    title_stems = {w[:4].lower() for w in re.findall(r"[а-яА-ЯёЁa-zA-Z0-9]+", product.title or "") if len(w) > 2}

    # Если товар с другого маркетплейса (напр. Ozon) или аналоги не найдены по прямому ID:
    # Ищем в базе товар Wildberries с пересекающимися ключевыми словами,
    # чтобы использовать его как якорь для подбора аналогов на WB
    if len(candidates) < limit and title_stems:
        wb_anchor = None
        wb_prods_res = await db.execute(
            select(Product).where(Product.marketplace_id == 1, Product.article != product.article)
        )
        for p_item in wb_prods_res.scalars().all():
            p_stems = {w[:4].lower() for w in re.findall(r"[а-яА-ЯёЁa-zA-Z0-9]+", p_item.title or "") if len(w) > 2}
            if len(title_stems & p_stems) >= 1:
                wb_anchor = p_item
                break

        if wb_anchor and wb_anchor.article.isdigit():
            wb_alts = await _fetch_wb_direct_analogs(
                article=wb_anchor.article,
                current_price=cur_price,
                limit=limit - len(candidates),
                title_context=product.title,
                geo_zone=geo_zone,
                product_base_price=main_base_price,
            )
            candidates.extend(wb_alts)

    # Если на WB ничего не нашлось, проверяем только СТРОГО релевантные товары из локальной БД
    # и приводим их котировки к выбранному ПВЗ
    if len(candidates) < limit and title_stems:
        existing_articles = {c.get("article") for c in candidates} | {product.article}
        all_prods_res = await db.execute(
            select(Product).where(Product.status == "active", Product.in_stock.is_(True), Product.id != product_id)
        )
        target_pvz_ratio = _get_geo_dest_ratio(geo_zone)
        if main_base_price and main_base_price > 0 and cur_price > 0:
            emp_r = cur_price / main_base_price
            if 0.85 <= emp_r <= 1.65:
                target_pvz_ratio = emp_r

        for p_item in all_prods_res.scalars().all():
            if p_item.article in existing_articles:
                continue
            p_stems = {w[:4].lower() for w in re.findall(r"[а-яА-ЯёЁa-zA-Z0-9]+", p_item.title or "") if len(w) > 2}
            if len(title_stems & p_stems) < 2:
                continue

            raw_p_price = float(p_item.current_price or 0)
            if raw_p_price <= 0:
                continue

            item_specs = p_item.specs_json or {}
            item_dest = item_specs.get("wb_dest")
            if item_dest is not None and item_dest != geo_zone.wb_dest:
                src_ratio = _get_geo_dest_ratio_by_dest(item_dest)
                p_price = round(raw_p_price * (target_pvz_ratio / src_ratio), 2)
            else:
                p_price = raw_p_price

            rating = float(p_item.rating or 4.5)
            b_idx, b_label, saving, p_diff_rub, p_diff_pct = _compute_benefit_index(
                current_price=cur_price,
                cand_price=p_price,
                rating=rating,
                reviews_count=int(p_item.reviews_count or 0),
            )
            # Отфильтровываем товары дороже >20% или с низкой выгодой
            if p_diff_pct > 20.0 or b_idx < 40.0:
                continue

            orig_p = float(p_item.original_price) if (p_item.original_price and float(p_item.original_price) > p_price) else None

            cand_cur_map = await AntiBotMarketplaceScraper._build_currency_prices_map(
                base_rub=Decimal(str(p_price)),
                orig_rub=Decimal(str(orig_p or p_price)),
                wallet_rub=Decimal(str(item_specs["wallet_price_rub"])) if item_specs.get("wallet_price_rub") else None,
            )
            if orig_p is None:
                for cur_vals in cand_cur_map.values():
                    cur_vals["original"] = None

            candidates.append(
                {
                    "candidate_id": p_item.id,
                    "product_id": p_item.id,
                    "article": p_item.article,
                    "marketplace_code": p_item.marketplace.code if p_item.marketplace else "wb",
                    "title": p_item.title,
                    "brand": p_item.brand,
                    "image_url": p_item.image_url,
                    "current_price": p_price,
                    "original_price": orig_p,
                    "wallet_price": item_specs.get("wallet_price_rub"),
                    "logistics_price_rub": float(item_specs.get("logistics_price_rub") or 0.0),
                    "price_saving_rub": saving,
                    "price_diff_rub": p_diff_rub,
                    "price_diff_pct": p_diff_pct,
                    "rating": rating,
                    "reviews_count": p_item.reviews_count,
                    "benefit_index": b_idx,
                    "benefit_label": b_label,
                    "candidate_value_score": b_idx,
                    "url": p_item.url,
                    "region_code": geo_zone.code,
                    "pvz_label": geo_zone.pvz_label,
                    "wb_dest": geo_zone.wb_dest,
                    "delivery_city": geo_zone.city,
                    "delivery_country": geo_zone.country,
                    "currency_prices": cand_cur_map,
                }
            )
            if len(candidates) >= limit:
                break

    if not candidates:
        return {
            "product_id": product_id,
            "region_code": geo_zone.code,
            "pvz_label": geo_zone.pvz_label,
            "wb_dest": geo_zone.wb_dest,
            "delivery_city": geo_zone.city,
            "delivery_country": geo_zone.country,
            "alternatives": [],
            "message": "В категории не найдено аналогов с большей выгодой — текущий товар уже предлагает наиболее выгодную цену и рейтинг среди похожих предложений.",
        }
    return {
        "product_id": product_id,
        "region_code": geo_zone.code,
        "pvz_label": geo_zone.pvz_label,
        "wb_dest": geo_zone.wb_dest,
        "delivery_city": geo_zone.city,
        "delivery_country": geo_zone.country,
        "alternatives": candidates[:limit],
        "message": f"Найдено предложений: {len(candidates[:limit])} для ПВЗ {geo_zone.pvz_label}",
    }


@router.post("/{product_id}/ai-reviews")
async def generate_ai_reviews_summary(
    product_id: int,
    force_refresh: bool = Query(default=False),
    current_user: User = Depends(require_premium_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    prod_res = await db.execute(select(Product).where(Product.id == product_id))
    product = prod_res.scalar_one_or_none()
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Товар не найден")

    if product.reviews_count < 5:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"У товара недостаточно отзывов ({product.reviews_count} шт.) для проведения ИИ-анализа (требуется минимум 5).",
        )

    now = datetime.now(timezone.utc)
    existing_res = await db.execute(
        select(ProductReviewsSummary).where(ProductReviewsSummary.product_id == product_id)
    )
    summary = existing_res.scalar_one_or_none()

    if summary and not force_refresh and summary.expires_at > now:
        return {
            "product_id": product_id,
            "reviews_analyzed_count": summary.reviews_analyzed_count,
            "pros_list": summary.pros_list,
            "cons_list": summary.cons_list,
            "verdict": summary.verdict,
            "sentiment_score": summary.sentiment_score,
            "llm_provider": summary.llm_provider,
            "llm_model": summary.llm_model,
            "cached": True,
            "created_at": summary.created_at,
            "expires_at": summary.expires_at,
        }

    imt_id = (product.specs_json or {}).get("imt_id")
    reviews = await AntiBotMarketplaceScraper.fetch_product_reviews(
        marketplace_code=product.marketplace.code,
        article=product.article,
        title=product.title,
        reviews_count=product.reviews_count,
        imt_id=int(imt_id) if imt_id else None,
    )
    if len(reviews) < 3:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Недостаточно текстовых отзывов на маркетплейсе для формирования отчета.",
        )

    ai_result = await ReviewAIAnalyzer.analyze_reviews(
        product_title=product.title,
        reviews=reviews,
        is_fake_discount=product.is_fake_discount,
        real_discount_pct=float(product.real_discount_pct),
    )

    expires_at = now + timedelta(days=7)
    if summary:
        summary.reviews_analyzed_count = len(reviews)
        summary.pros_list = ai_result["pros_list"]
        summary.cons_list = ai_result["cons_list"]
        summary.verdict = ai_result["verdict"]
        summary.sentiment_score = ai_result["sentiment_score"]
        summary.llm_provider = ai_result["llm_provider"]
        summary.llm_model = ai_result["llm_model"]
        summary.created_at = now
        summary.expires_at = expires_at
    else:
        summary = ProductReviewsSummary(
            product_id=product_id,
            reviews_analyzed_count=len(reviews),
            pros_list=ai_result["pros_list"],
            cons_list=ai_result["cons_list"],
            verdict=ai_result["verdict"],
            sentiment_score=ai_result["sentiment_score"],
            llm_provider=ai_result["llm_provider"],
            llm_model=ai_result["llm_model"],
            expires_at=expires_at,
        )
        db.add(summary)

    await db.commit()
    await db.refresh(summary)

    return {
        "product_id": product_id,
        "reviews_analyzed_count": summary.reviews_analyzed_count,
        "pros_list": summary.pros_list,
        "cons_list": summary.cons_list,
        "verdict": summary.verdict,
        "sentiment_score": summary.sentiment_score,
        "llm_provider": summary.llm_provider,
        "llm_model": summary.llm_model,
        "cached": False,
        "created_at": summary.created_at,
        "expires_at": summary.expires_at,
    }


@router.get("/{product_id}/forecast")
async def get_price_forecast(
    product_id: int,
    history_days: int = Query(default=60, ge=14, le=365),
    forecast_days: int = Query(default=7, ge=3, le=30),
    current_user: User = Depends(require_premium_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    try:
        rows = await db.execute(
            text("SELECT * FROM fn_calculate_linear_forecast(:pid, :h_days, :f_days)"),
            {"pid": product_id, "h_days": history_days, "f_days": forecast_days},
        )
        points = [dict(r) for r in rows.mappings().all()]
    except DBAPIError:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Для этого товара еще накапливается история цен (необходимо минимум 5 точек).",
        )

    if not points:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Недостаточно исторических данных для построения прогноза",
        )

    rec_code = points[0]["recommendation"]
    slope = float(points[0]["trend_slope_per_day"])
    if rec_code == "WAIT_FOR_DROP":
        rec_label = "Подождать снижения"
    elif rec_code == "BUY_NOW":
        rec_label = "Покупать сейчас"
    else:
        rec_label = "Цена стабильна"

    return {
        "product_id": product_id,
        "forecast_days": forecast_days,
        "recommendation_code": rec_code,
        "recommendation_label": rec_label,
        "trend_slope_per_day_rub": slope,
        "forecast_points": [
            {
                "day_offset": p["day_offset"],
                "forecast_date": str(p["forecast_date"]),
                "predicted_price": float(p["predicted_price"]),
                "lower_bound": float(p["lower_bound"]),
                "upper_bound": float(p["upper_bound"]),
            }
            for p in points
        ],
    }


@router.get("/{product_id}/export")
async def export_product_analytics(
    product_id: int,
    days: int = Query(default=30, ge=1, le=365),
    fmt: str = Query(default="csv", pattern="^(csv|json|pdf)$"),
    currency: str = Query(default="RUB", pattern="^(RUB|BYN|USD|EUR|KZT|rub|byn|usd|eur|kzt)$"),
    current_user: User = Depends(require_premium_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    prod_res = await db.execute(select(Product).where(Product.id == product_id))
    product = prod_res.scalar_one_or_none()
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Товар не найден")

    cur_code = (currency or "RUB").upper()
    from app.services.wb_internal.pvz_service import get_live_marketplace_currency_rates

    rates_info = await get_live_marketplace_currency_rates()
    rates = rates_info.get("rates") or {}
    rate = 1.0 if cur_code == "RUB" else float(rates.get(cur_code) or 1.0)
    digits = 0 if cur_code in ("RUB", "KZT") else 2

    def _conv(val: Any) -> Optional[float]:
        if val is None:
            return None
        return round(float(val) * rate, digits)

    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    hist_stmt = (
        select(PriceHistory)
        .where(
            PriceHistory.product_id == product_id,
            PriceHistory.recorded_at >= cutoff,
        )
        .order_by(PriceHistory.recorded_at.asc())
    )
    hist_rows = (await db.execute(hist_stmt)).scalars().all()
    if not hist_rows:
        hist_rows = (
            await db.execute(
                select(PriceHistory)
                .where(PriceHistory.product_id == product_id)
                .order_by(PriceHistory.recorded_at.asc())
            )
        ).scalars().all()
    if not hist_rows:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="За выбранный интервал нет зафиксированных данных. Выберите другой период.",
        )

    history = [
        {
            "id": r.id,
            "price": _conv(r.price),
            "original_price": _conv(r.original_price) if r.original_price is not None else None,
            "in_stock": r.in_stock,
            "recorded_at": r.recorded_at.isoformat(),
        }
        for r in hist_rows
    ]

    an_res = await db.execute(
        text("SELECT * FROM fn_get_product_price_analytics(:pid, :days)"),
        {"pid": product_id, "days": days},
    )
    raw_analytics = dict(an_res.mappings().first())
    exact_cur_entry = ((product.specs_json or {}).get("currency_prices") or {}).get(cur_code) or {}
    analytics = {
        **raw_analytics,
        "current_price": (
            round(float(exact_cur_entry["current"]), digits)
            if exact_cur_entry.get("current")
            else _conv(raw_analytics.get("current_price"))
        ),
        "original_price": (
            round(float(exact_cur_entry["original"]), digits)
            if exact_cur_entry.get("original")
            else _conv(raw_analytics.get("original_price"))
        ),
        "min_price": _conv(raw_analytics.get("min_price")),
        "max_price": _conv(raw_analytics.get("max_price")),
        "avg_price": _conv(raw_analytics.get("avg_price")),
        "median_price": _conv(raw_analytics.get("median_price")),
        "std_deviation": _conv(raw_analytics.get("std_deviation")),
        "currency": cur_code,
    }
    product_dict = {
        "id": product.id,
        "article": product.article,
        "title": product.title,
        "brand": product.brand,
        "url": product.url,
        "marketplace_code": product.marketplace.code,
        "marketplace_name": product.marketplace.name,
    }

    filename_base = f"pulseprice_{product_dict['marketplace_code']}_{product_dict['article']}_{days}d_{cur_code.lower()}"

    if fmt == "csv":
        content = AnalyticsExportGenerator.generate_csv(product_dict, analytics, history, currency=cur_code)
        media_type = "text/csv; charset=utf-8"
        ext = "csv"
    elif fmt == "json":
        content = AnalyticsExportGenerator.generate_json(product_dict, analytics, history, currency=cur_code)
        media_type = "application/json; charset=utf-8"
        ext = "json"
    else:
        content = AnalyticsExportGenerator.generate_pdf(product_dict, analytics, history, currency=cur_code)
        media_type = "application/pdf"
        ext = "pdf"

    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename_base}.{ext}"'},
    )
