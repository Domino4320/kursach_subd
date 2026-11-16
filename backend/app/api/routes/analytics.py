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


async def _search_wb_alternatives(
    title: str,
    current_price: float,
    exclude_article: str,
    limit: int = 5,
) -> list[dict[str, Any]]:
    words = [w for w in re.findall(r"[а-яА-ЯёЁa-zA-Z0-9]+", title or "") if len(w) > 2]
    query = " ".join(words[:4])
    if not query:
        return []

    url = "https://search.wb.ru/exactmatch/ru/common/v7/search"
    params = {
        "appType": 1,
        "curr": "rub",
        "dest": -1257786,
        "query": query,
        "resultset": "catalog",
        "sort": "popular",
        "spp": 30,
    }
    try:
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            "Accept": "*/*",
            "Accept-Language": "ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7",
            "Origin": "https://www.wildberries.ru",
            "Referer": "https://www.wildberries.ru/",
        }
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.get(url, params=params, headers=headers)
            if resp.status_code != 200:
                return []
            products = resp.json().get("data", {}).get("products", [])
    except Exception:
        return []

    results: list[dict[str, Any]] = []
    for item in products:
        art = str(item.get("id", ""))
        if not art or art == str(exclude_article):
            continue
        sizes = item.get("sizes") or []
        price_u = None
        if sizes and isinstance(sizes[0], dict):
            price_info = sizes[0].get("price") or {}
            price_u = price_info.get("product") or price_info.get("basic")
        if not price_u:
            price_u = item.get("salePriceU") or item.get("priceU")
        if not price_u:
            continue
        alt_price = round(float(price_u) / 100.0, 2)
        if alt_price <= 0 or (current_price > 0 and alt_price >= current_price):
            continue

        rating = float(item.get("reviewRating") or item.get("rating") or 0)
        reviews = int(item.get("feedbacks") or 0)
        saving = round(current_price - alt_price, 2) if current_price > 0 else 0.0
        saving_pct = (saving / current_price * 100.0) if current_price > 0 else 0.0
        benefit_index = round(saving_pct * (0.6 + 0.4 * (rating / 5.0)), 1)

        results.append(
            {
                "product_id": None,
                "article": art,
                "marketplace_code": "wb",
                "title": item.get("name") or f"Товар #{art}",
                "brand": item.get("brand") or "",
                "current_price": alt_price,
                "price_saving_rub": saving,
                "rating": rating,
                "reviews_count": reviews,
                "benefit_index": benefit_index,
                "url": f"https://www.wildberries.ru/catalog/{art}/detail.aspx",
            }
        )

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

    rows = await db.execute(
        text("SELECT * FROM fn_find_better_alternatives(:pid, :lim)"),
        {"pid": product_id, "lim": limit * 3},
    )
    raw_candidates = [dict(r) for r in rows.mappings().all()]

    # Фильтруем локальных кандидатов по пересечению ключевых слов (чтобы к шапке не предлагались кроссовки)
    title_stems = {w[:4].lower() for w in re.findall(r"[а-яА-ЯёЁa-zA-Z0-9]+", product.title or "") if len(w) > 2}
    candidates: list[dict[str, Any]] = []
    cur_price = float(product.current_price or 0)
    for c in raw_candidates:
        c_stems = {w[:4].lower() for w in re.findall(r"[а-яА-ЯёЁa-zA-Z0-9]+", c.get("title") or "") if len(w) > 2}
        if title_stems and not (title_stems & c_stems):
            continue
        saving = float(c.get("price_saving_rub") or 0)
        rating = float(c.get("rating") or 0)
        saving_pct = (saving / cur_price * 100.0) if cur_price > 0 else 0.0
        c["benefit_index"] = round(saving_pct * (0.6 + 0.4 * (rating / 5.0)), 1)
        candidates.append(c)
        if len(candidates) >= limit:
            break

    # Если в локальной БД мало аналогов — ищем дополнительные товары в локальном каталоге по ключевым словам
    if len(candidates) < limit and title_stems:
        existing_ids = {c.get("candidate_id") for c in candidates if c.get("candidate_id")} | {product_id}
        all_prods_res = await db.execute(
            select(Product).where(Product.status == "active", Product.in_stock.is_(True))
        )
        for p_item in all_prods_res.scalars().all():
            if p_item.id in existing_ids:
                continue
            p_stems = {w[:4].lower() for w in re.findall(r"[а-яА-ЯёЁa-zA-Z0-9]+", p_item.title or "") if len(w) > 2}
            if not (title_stems & p_stems):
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
                    "marketplace_code": p_item.marketplace.code,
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

    if len(candidates) < limit:
        live_alts = await _search_wb_alternatives(
            title=product.title,
            current_price=cur_price,
            exclude_article=product.article,
            limit=limit - len(candidates),
        )
        candidates.extend(live_alts)

    if not candidates:
        return {
            "product_id": product_id,
            "alternatives": [],
            "message": "Выгодных аналогов на маркетплейсе не найдено",
        }
    return {
        "product_id": product_id,
        "alternatives": candidates,
        "message": f"Найдено предложений: {len(candidates)}",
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
