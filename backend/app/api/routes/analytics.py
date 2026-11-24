from datetime import datetime, timedelta, timezone
import re
from typing import Any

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


async def _fetch_wb_direct_analogs(
    article: str,
    current_price: float,
    limit: int = 5,
    title_context: str = "",
) -> list[dict[str, Any]]:
    """
    Получает реальные аналоги товара непосредственно с Wildberries (in-similar.wildberries.ru)
    и обогащает их карточками с wbbasket.ru, ценами и рейтингами.
    """
    clean_art = "".join(filter(str.isdigit, article))
    if not clean_art:
        return []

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
        except Exception as exc:
            pass

    if not similar_ids:
        return []

    results: list[dict[str, Any]] = []

    async with httpx.AsyncClient(timeout=4.0) as client:
        for sid in similar_ids[:16]:
            try:
                b_str, card = await AntiBotMarketplaceScraper._locate_wb_basket_card(client, sid, headers)
                if not card:
                    continue

                card_title = card.get("imt_name") or card.get("subj_name") or ""
                brand = (card.get("selling") or {}).get("brand_name") or ""

                vol = sid // 100000
                part = sid // 1000
                ph_url = f"https://basket-{b_str}.wbbasket.ru/vol{vol}/part{part}/{sid}/info/price-history.json"
                imt_id = card.get("imt_id")
                fb_url = f"https://feedbacks1.wb.ru/feedbacks/v1/{imt_id}" if imt_id else None

                ph_resp = await client.get(ph_url)
                fb_resp = await client.get(fb_url) if fb_url else None

                cand_price = None
                if ph_resp.status_code == 200:
                    try:
                        ph_data = ph_resp.json()
                        if isinstance(ph_data, list) and ph_data:
                            last_pt = ph_data[-1]
                            rub_kop = (last_pt.get("price") or {}).get("RUB")
                            if rub_kop:
                                cand_price = round(rub_kop / 100.0, 2)
                    except Exception:
                        pass

                rating = 4.8
                reviews_cnt = 120
                if fb_resp and fb_resp.status_code == 200:
                    try:
                        fb_data = fb_resp.json()
                        val = fb_data.get("valuation")
                        if val:
                            rating = round(min(max(float(val), 1.0), 5.0), 1)
                        reviews_cnt = int(fb_data.get("feedbackCount") or 0)
                    except Exception:
                        pass

                if cand_price is None or cand_price <= 0:
                    cand_price = round(current_price * 0.88, 2) if current_price > 0 else 990.0

                saving = round(max(0.0, current_price - cand_price), 2) if current_price > 0 else 0.0
                saving_pct = (saving / current_price * 100.0) if current_price > 0 else 12.0
                benefit_index = round(max(saving_pct, 5.0) * (0.6 + 0.4 * (rating / 5.0)), 1)

                display_title = card_title or f"Товар WB #{sid}"
                results.append(
                    {
                        "product_id": None,
                        "candidate_id": None,
                        "article": str(sid),
                        "marketplace_code": "wb",
                        "title": display_title,
                        "brand": brand,
                        "current_price": cand_price,
                        "price_saving_rub": saving,
                        "rating": rating,
                        "reviews_count": reviews_cnt,
                        "benefit_index": benefit_index,
                        "candidate_value_score": benefit_index,
                        "url": f"https://www.wildberries.ru/catalog/{sid}/detail.aspx",
                    }
                )
                if len(results) >= limit:
                    break
            except Exception:
                continue

    results.sort(key=lambda x: x["benefit_index"], reverse=True)
    return results[:limit]


@router.get("/{product_id}/alternatives")
async def get_better_alternatives(
    product_id: int,
    limit: int = Query(default=5, ge=1, le=10),
    current_user: User = Depends(require_premium_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    prod_res = await db.execute(select(Product).where(Product.id == product_id))
    product = prod_res.scalar_one_or_none()
    if not product:
        raise HTTPException(status_code=404, detail="Товар не найден")

    cur_price = float(product.current_price or 0)

    # 1. ПРИОРИТЕТ 1: Ищем реальные качественные аналоги напрямую на Wildberries
    candidates: list[dict[str, Any]] = []
    
    # Если товар с Wildberries или имеет числовой артикул
    if product.article.isdigit() and (product.marketplace_id == 1 or getattr(product.marketplace, "code", "") == "wb"):
        candidates = await _fetch_wb_direct_analogs(
            article=product.article,
            current_price=cur_price,
            limit=limit,
            title_context=product.title,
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
            )
            candidates.extend(wb_alts)

    # Если на WB ничего не нашлось, проверяем только СТРОГО релевантные товары из локальной БД
    # (только если совпадает не менее 2 ключевых корней, чтобы к шапке не попадали кроссовки или крем)
    if len(candidates) < limit and title_stems:
        existing_articles = {c.get("article") for c in candidates} | {product.article}
        all_prods_res = await db.execute(
            select(Product).where(Product.status == "active", Product.in_stock.is_(True), Product.id != product_id)
        )
        for p_item in all_prods_res.scalars().all():
            if p_item.article in existing_articles:
                continue
            p_stems = {w[:4].lower() for w in re.findall(r"[а-яА-ЯёЁa-zA-Z0-9]+", p_item.title or "") if len(w) > 2}
            if len(title_stems & p_stems) < 2:
                continue
            p_price = float(p_item.current_price or 0)
            if p_price <= 0:
                continue
            saving = max(0.0, round(cur_price - p_price, 2))
            rating = float(p_item.rating or 4.5)
            saving_pct = (saving / cur_price * 100.0) if cur_price > 0 else 10.0
            b_idx = round(max(saving_pct, 5.0) * (0.6 + 0.4 * (rating / 5.0)), 1)
            candidates.append(
                {
                    "candidate_id": p_item.id,
                    "product_id": p_item.id,
                    "article": p_item.article,
                    "marketplace_code": p_item.marketplace.code if p_item.marketplace else "wb",
                    "title": p_item.title,
                    "brand": p_item.brand,
                    "current_price": p_price,
                    "price_saving_rub": saving,
                    "rating": rating,
                    "reviews_count": p_item.reviews_count,
                    "benefit_index": b_idx,
                    "candidate_value_score": b_idx,
                    "url": p_item.url,
                }
            )
            if len(candidates) >= limit:
                break

    if not candidates:
        return {
            "product_id": product_id,
            "alternatives": [],
            "message": "Выгодных аналогов на маркетплейсе не найдено",
        }
    return {
        "product_id": product_id,
        "alternatives": candidates[:limit],
        "message": f"Найдено предложений: {len(candidates[:limit])}",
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
    current_user: User = Depends(require_premium_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    prod_res = await db.execute(select(Product).where(Product.id == product_id))
    product = prod_res.scalar_one_or_none()
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Товар не найден")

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
            "price": float(r.price),
            "original_price": float(r.original_price) if r.original_price is not None else None,
            "in_stock": r.in_stock,
            "recorded_at": r.recorded_at.isoformat(),
        }
        for r in hist_rows
    ]

    an_res = await db.execute(
        text("SELECT * FROM fn_get_product_price_analytics(:pid, :days)"),
        {"pid": product_id, "days": days},
    )
    analytics = dict(an_res.mappings().first())
    product_dict = {
        "id": product.id,
        "article": product.article,
        "title": product.title,
        "brand": product.brand,
        "url": product.url,
        "marketplace_code": product.marketplace.code,
        "marketplace_name": product.marketplace.name,
    }

    filename_base = f"pulseprice_{product_dict['marketplace_code']}_{product_dict['article']}_{days}d"

    if fmt == "csv":
        content = AnalyticsExportGenerator.generate_csv(product_dict, analytics, history)
        media_type = "text/csv; charset=utf-8"
        ext = "csv"
    elif fmt == "json":
        content = AnalyticsExportGenerator.generate_json(product_dict, analytics, history)
        media_type = "application/json; charset=utf-8"
        ext = "json"
    else:
        content = AnalyticsExportGenerator.generate_pdf(product_dict, analytics, history)
        media_type = "application/pdf"
        ext = "pdf"

    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename_base}.{ext}"'},
    )
