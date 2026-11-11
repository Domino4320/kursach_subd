from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.redis_client import cache_get_json, cache_set_json
from app.core.security import get_current_user, require_premium_user
from app.db.models import Product, ProductReviewsSummary, User
from app.db.session import get_db
from app.services.export_service import AnalyticsExportGenerator
from app.services.llm_analyzer import ReviewAIAnalyzer
from app.services.scraper import AntiBotMarketplaceScraper

router = APIRouter(prefix="/analytics", tags=["Analytics, AI & Forecasting (UC-08, UC-09, UC-11..UC-15)"])


@router.get("/{product_id}/basic")
async def get_basic_price_analytics(
    product_id: int,
    days: int = Query(default=30, ge=7, le=365),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """
    UC-08: Просмотр базовой аналитики (минимальная, максимальная, средняя, медианная цена)
    + UC-14 (индикаторы фейковой скидки).
    Проверяет кэш в Redis; при промахе вызывает хранимую функцию PostgreSQL fn_get_product_price_analytics.
    """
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
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Товар не найден в системе")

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
    """
    UC-09: Просмотр истории цен товара за выбранный период с кэшированием в Redis (TTL 1 час).
    """
    cache_key = f"product_history:{product_id}:{days}"
    cached = await cache_get_json(cache_key)
    if cached:
        cached["from_redis_cache"] = True
        return cached

    prod_res = await db.execute(select(Product).where(Product.id == product_id))
    product = prod_res.scalar_one_or_none()
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Товар не найден в системе")

    rows = await db.execute(
        text(
            """
            SELECT id, price, original_price, in_stock, recorded_at
            FROM price_history
            WHERE product_id = :pid
              AND recorded_at >= NOW() - (:days || ' days')::INTERVAL
            ORDER BY recorded_at ASC
            """
        ),
        {"pid": product_id, "days": str(days)},
    )
    points = [
        {
            "id": r["id"],
            "price": float(r["price"]),
            "original_price": float(r["original_price"]) if r["original_price"] is not None else None,
            "in_stock": bool(r["in_stock"]),
            "recorded_at": r["recorded_at"].isoformat(),
        }
        for r in rows.mappings().all()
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


@router.get("/{product_id}/alternatives")
async def get_better_alternatives(
    product_id: int,
    limit: int = Query(default=5, ge=1, le=10),
    current_user: User = Depends(require_premium_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """
    UC-11 (Premium): Поиск и рекомендация более выгодных аналогов.
    Вызывает хранимую функцию PostgreSQL fn_find_better_alternatives с расчетом Value Score.
    """
    rows = await db.execute(
        text("SELECT * FROM fn_find_better_alternatives(:pid, :lim)"),
        {"pid": product_id, "lim": limit},
    )
    candidates = [dict(r) for r in rows.mappings().all()]
    if not candidates:
        return {
            "product_id": product_id,
            "alternatives": [],
            "message": "Аналогов с лучшим соотношением цена/качество не найдено",
        }
    return {
        "product_id": product_id,
        "alternatives": candidates,
        "message": f"Найдено {len(candidates)} более выгодных предложений в категории",
    }


@router.post("/{product_id}/ai-reviews")
async def generate_ai_reviews_summary(
    product_id: int,
    force_refresh: bool = Query(default=False),
    current_user: User = Depends(require_premium_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """
    UC-12 (Premium): Генерация ИИ-выжимки по отзывам о товаре + долговечный кэш (Вопрос оптимизации №3).
    """
    prod_res = await db.execute(select(Product).where(Product.id == product_id))
    product = prod_res.scalar_one_or_none()
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Товар не найден")

    # Исключение UC-12 п.1: У товара менее 5-10 отзывов
    if product.reviews_count < 5:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="У товара менее 5–10 отзывов: данных недостаточно для корректного ИИ-анализа.",
        )

    # Шаг 2: Проверяем наличие свежей выжимки в долговечном кэше БД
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

    # Шаг 3: Фоновый модуль собирает отзывы о товаре
    reviews = await AntiBotMarketplaceScraper.fetch_product_reviews(
        marketplace_code=product.marketplace.code,
        article=product.article,
        title=product.title,
        reviews_count=product.reviews_count,
    )
    if len(reviews) < 3:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Недостаточно текстовых отзывов для проведения ИИ-анализа",
        )

    # Шаги 4-5: Передаем в LLM (GigaChat / YandexGPT / Mistral / Local NLP)
    ai_result = await ReviewAIAnalyzer.analyze_reviews(
        product_title=product.title,
        reviews=reviews,
        is_fake_discount=product.is_fake_discount,
        real_discount_pct=float(product.real_discount_pct),
    )

    expires_at = now + timedelta(days=7)
    if summary:
        summary.reviews_analyzed_count = ai_result["reviews_analyzed_count"]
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
            reviews_analyzed_count=ai_result["reviews_analyzed_count"],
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
    history_days: int = Query(default=60, ge=14, le=180),
    forecast_days: int = Query(default=7, ge=3, le=30),
    current_user: User = Depends(require_premium_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """
    UC-13 (Premium): Построение прогноза динамики цен на ближайшие 7 дней.
    Вызывает хранимую функцию PostgreSQL fn_calculate_linear_forecast (линейная регрессия REGR_SLOPE + STDDEV).
    """
    try:
        rows = await db.execute(
            text("SELECT * FROM fn_calculate_linear_forecast(:pid, :h_days, :f_days)"),
            {"pid": product_id, "h_days": history_days, "f_days": forecast_days},
        )
        points = [dict(r) for r in rows.mappings().all()]
    except DBAPIError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"История цен слишком короткая для построения прогноза: {str(exc.orig)}",
        )

    if not points:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Недостаточно исторических данных для построения прогноза",
        )

    rec_code = points[0]["recommendation"]
    slope = float(points[0]["trend_slope_per_day"])
    if rec_code == "WAIT_FOR_DROP":
        rec_label = "Подождать снижения цены (нисходящий тренд)"
    elif rec_code == "BUY_NOW":
        rec_label = "Покупать сейчас (прогнозируется рост цены)"
    else:
        rec_label = "Цена стабильна (можно покупать при необходимости)"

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
    """
    UC-15 (Premium): Экспорт истории цен и аналитики в форматах CSV, JSON или PDF.
    """
    prod_res = await db.execute(
        text(
            """
            SELECT p.*, m.code AS marketplace_code, m.name AS marketplace_name
            FROM products p
            JOIN marketplaces m ON m.id = p.marketplace_id
            WHERE p.id = :pid
            """
        ),
        {"pid": product_id},
    )
    product_row = prod_res.mappings().first()
    if not product_row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Товар не найден")

    hist_res = await db.execute(
        text(
            """
            SELECT id, price, original_price, in_stock, recorded_at
            FROM price_history
            WHERE product_id = :pid
              AND recorded_at >= NOW() - (:days || ' days')::INTERVAL
            ORDER BY recorded_at ASC
            """
        ),
        {"pid": product_id, "days": str(days)},
    )
    history = [dict(r) for r in hist_res.mappings().all()]
    if not history:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="За выбранный временной интервал нет зафиксированных точек истории цен. Выберите другой период.",
        )

    an_res = await db.execute(
        text("SELECT * FROM fn_get_product_price_analytics(:pid, :days)"),
        {"pid": product_id, "days": days},
    )
    analytics = dict(an_res.mappings().first())
    product_dict = dict(product_row)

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
