from datetime import datetime, timedelta, timezone
from decimal import Decimal
import random
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import get_current_user
from app.db.models import Category, Marketplace, Product, User, UserTrackedProduct
from app.db.session import get_db
from app.schemas.products import (
    PaginatedTrackedListOut,
    PriceAlertLogOut,
    TrackedProductItemOut,
    TrackProductRequest,
    UpdateTrackingRequest,
)
from app.services.scraper import AntiBotMarketplaceScraper, parse_marketplace_input

router = APIRouter(prefix="/products", tags=["Catalog & Tracking (UC-04..UC-07)"])


def _row_to_tracked_item(row: dict) -> TrackedProductItemOut:
    return TrackedProductItemOut(
        tracking_id=row["tracking_id"],
        product_id=row["product_id"],
        article=row["article"],
        marketplace_code=row["marketplace_code"],
        marketplace_name=row["marketplace_name"],
        category_name=row.get("category_name"),
        title=row["title"],
        brand=row.get("brand"),
        url=row["url"],
        image_url=row.get("image_url"),
        current_price=float(row["current_price"]),
        original_price=float(row["original_price"]) if row.get("original_price") is not None else None,
        target_price=float(row["target_price"]),
        diff_to_target_rub=float(row["diff_to_target_rub"]),
        is_target_reached=bool(row["is_target_reached"]),
        in_stock=bool(row["in_stock"]),
        rating=float(row["rating"]),
        reviews_count=int(row["reviews_count"]),
        is_fake_discount=bool(row["is_fake_discount"]),
        real_discount_pct=float(row["real_discount_pct"]),
        historical_median_price=(
            float(row["historical_median_price"]) if row.get("historical_median_price") is not None else None
        ),
        product_status=row["product_status"],
        tracking_active=bool(row["tracking_active"]),
        notify_on_restock=bool(row["notify_on_restock"]),
        custom_note=row.get("custom_note"),
        last_parsed_at=row.get("last_parsed_at"),
        tracked_since=row["tracked_since"],
    )


@router.post("/track", response_model=TrackedProductItemOut, status_code=status.HTTP_201_CREATED)
async def add_product_to_tracking(
    payload: TrackProductRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TrackedProductItemOut:
    """
    UC-04: Добавление товара на отслеживание.
    1. Определяет маркетплейс и артикул по URL или явным полям.
    2. Проверяет лимит отслеживания по тарифу (также контролируется триггером БД trg_check_tracking_limit).
    3. Если товара еще нет в БД — выполняет первичный скрапинг и создает карточку + начальную историю цен.
    4. Если товар был неактивным/архивным — мгновенно актуализирует его цену (Вопрос оптимизации №1).
    5. Создает связь в user_tracked_products и возвращает полную карточку товара.
    """
    # Шаг 1 и 3: Определяем артикул и маркетплейс
    try:
        mp_code, article, canonical_url = parse_marketplace_input(
            url=payload.url,
            marketplace_code=payload.marketplace_code,
            article=payload.article,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    # Шаг 2: Предварительная проверка лимита (и дублирующая защита на уровне триггера БД)
    cnt_res = await db.execute(
        select(func.count(UserTrackedProduct.id)).where(
            UserTrackedProduct.user_id == current_user.id,
            UserTrackedProduct.is_active.is_(True),
        )
    )
    active_count = cnt_res.scalar_one() or 0
    if active_count >= current_user.role.max_tracked_products:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                f"Превышен лимит отслеживаемых товаров ({current_user.role.max_tracked_products} шт.) "
                f"для вашего тарифа '{current_user.role.name}'. Перейдите на PRO для увеличения лимита до 100 товаров."
            ),
        )

    mp_res = await db.execute(select(Marketplace).where(Marketplace.code == mp_code))
    marketplace = mp_res.scalar_one_or_none()
    if not marketplace:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Маркетплейс не найден в справочнике")

    # Шаг 4: Проверяем наличие товара в БД
    prod_res = await db.execute(
        select(Product).where(
            Product.marketplace_id == marketplace.id,
            Product.article == article,
        )
    )
    product = prod_res.scalar_one_or_none()

    if not product:
        # Первичный скрапинг и парсинг по карточке товара
        scraped = await AntiBotMarketplaceScraper.scrape_product(mp_code, article)
        if scraped.http_status == 404:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Товар с артикулом {article} удален или не существует на маркетплейсе {marketplace.name}",
            )

        cat_res = await db.execute(
            select(Category).where(
                Category.marketplace_id == marketplace.id,
                Category.external_slug == scraped.category_slug,
            )
        )
        category = cat_res.scalar_one_or_none()

        product = Product(
            marketplace_id=marketplace.id,
            category_id=category.id if category else None,
            article=article,
            title=scraped.title,
            brand=scraped.brand,
            url=canonical_url,
            image_url=scraped.image_url,
            current_price=scraped.current_price,
            original_price=scraped.original_price,
            in_stock=scraped.in_stock,
            rating=scraped.rating,
            reviews_count=scraped.reviews_count,
            status="active",
            last_parsed_at=datetime.now(timezone.utc),
        )
        db.add(product)
        await db.flush()

        # Формируем ретроспективный ряд (35 точек) + текущую точку через процедуру скрапинга
        now = datetime.now(timezone.utc)
        rng = random.Random(int(article[:6]) if article[:6].isdigit() else 99)
        base_p = float(scraped.current_price)
        for day_ago in range(35, 0, -1):
            pt = now - timedelta(days=day_ago)
            p_val = max(round(base_p * (1.0 + rng.uniform(-0.06, 0.08)), -1), 500)
            await db.execute(
                text(
                    """
                    INSERT INTO price_history (product_id, price, original_price, in_stock, recorded_at)
                    VALUES (:pid, :price, :orig_p, TRUE, :rec_at)
                    """
                ),
                {
                    "pid": product.id,
                    "price": Decimal(str(p_val)),
                    "orig_p": scraped.original_price,
                    "rec_at": pt,
                },
            )

        await db.execute(
            text(
                """
                CALL sp_record_scraped_snapshot(
                    :p_product_id, :p_new_price, :p_original_price, :p_in_stock,
                    :p_http_status, :p_response_time_ms, :p_user_agent, 'high_priority', NULL
                )
                """
            ),
            {
                "p_product_id": product.id,
                "p_new_price": scraped.current_price,
                "p_original_price": scraped.original_price,
                "p_in_stock": scraped.in_stock,
                "p_http_status": scraped.http_status,
                "p_response_time_ms": scraped.response_time_ms,
                "p_user_agent": scraped.user_agent,
            },
        )
    elif product.status in ("inactive", "archived"):
        # Реализация Вопроса оптимизации №1: если товар был инактивным, при повторном добавлении
        # обновляем его актуальной точкой цены, сохраняя всю накопленную историю
        scraped = await AntiBotMarketplaceScraper.scrape_product(mp_code, article)
        if scraped.http_status == 200:
            await db.execute(
                text(
                    """
                    CALL sp_record_scraped_snapshot(
                        :p_product_id, :p_new_price, :p_original_price, :p_in_stock,
                        200, :p_response_time_ms, :p_user_agent, 'high_priority', NULL
                    )
                    """
                ),
                {
                    "p_product_id": product.id,
                    "p_new_price": scraped.current_price,
                    "p_original_price": scraped.original_price,
                    "p_in_stock": scraped.in_stock,
                    "p_response_time_ms": scraped.response_time_ms,
                    "p_user_agent": scraped.user_agent,
                },
            )

    # Шаг 5: Создаем или обновляем запись в таблице связей user_tracked_products
    target_price_dec = (
        Decimal(str(round(payload.target_price, 2)))
        if payload.target_price is not None and payload.target_price > 0
        else Decimal(str(round(float(product.current_price) * 0.93, -1)))
    )

    existing_link_res = await db.execute(
        select(UserTrackedProduct).where(
            UserTrackedProduct.user_id == current_user.id,
            UserTrackedProduct.product_id == product.id,
        )
    )
    link = existing_link_res.scalar_one_or_none()

    try:
        if link:
            link.target_price = target_price_dec
            link.notify_on_restock = payload.notify_on_restock
            link.is_active = True
            if payload.custom_note is not None:
                link.custom_note = payload.custom_note
        else:
            link = UserTrackedProduct(
                user_id=current_user.id,
                product_id=product.id,
                target_price=target_price_dec,
                notify_on_restock=payload.notify_on_restock,
                is_active=True,
                custom_note=payload.custom_note,
            )
            db.add(link)
        await db.commit()
    except DBAPIError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Ограничение СУБД (триггер trg_check_tracking_limit): {str(exc.orig)}",
        )

    # Шаг 6: Возвращаем полную карточку через представление v_user_tracked_catalog_detailed
    view_res = await db.execute(
        text(
            """
            SELECT * FROM v_user_tracked_catalog_detailed
            WHERE user_id = :uid AND product_id = :pid
            """
        ),
        {"uid": current_user.id, "pid": product.id},
    )
    row = view_res.mappings().first()
    return _row_to_tracked_item(dict(row))


@router.get("/tracked", response_model=PaginatedTrackedListOut)
async def list_tracked_products(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=12, ge=1, le=50),
    search: Optional[str] = Query(default=None),
    only_fake_discounts: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PaginatedTrackedListOut:
    """
    UC-05: Просмотр списка отслеживаемых товаров с пагинацией и фильтрацией
    через представление БД v_user_tracked_catalog_detailed.
    """
    where_clauses = ["user_id = :uid", "tracking_active = TRUE"]
    params: dict = {"uid": current_user.id, "limit": page_size, "offset": (page - 1) * page_size}

    if search and search.strip():
        where_clauses.append("(title ILIKE :q OR article ILIKE :q OR brand ILIKE :q)")
        params["q"] = f"%{search.strip()}%"

    if only_fake_discounts:
        where_clauses.append("is_fake_discount = TRUE")

    where_sql = " AND ".join(where_clauses)

    total_res = await db.execute(
        text(f"SELECT COUNT(*) FROM v_user_tracked_catalog_detailed WHERE {where_sql}"),
        params,
    )
    total = total_res.scalar_one() or 0

    rows_res = await db.execute(
        text(
            f"""
            SELECT * FROM v_user_tracked_catalog_detailed
            WHERE {where_sql}
            ORDER BY tracked_since DESC
            LIMIT :limit OFFSET :offset
            """
        ),
        params,
    )
    items = [_row_to_tracked_item(dict(r)) for r in rows_res.mappings().all()]

    return PaginatedTrackedListOut(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        max_limit=current_user.role.max_tracked_products,
    )


@router.get("/catalog", response_model=list[dict])
async def list_global_catalog(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    """
    Возвращает глобальный каталог доступных товаров в системе (для быстрого добавления в 1 клик или обзора).
    """
    rows = await db.execute(
        text(
            """
            SELECT p.id, p.article, p.title, p.brand, p.url, p.image_url,
                   p.current_price, p.original_price, p.in_stock, p.rating, p.reviews_count,
                   p.is_fake_discount, p.real_discount_pct, p.historical_median_price,
                   p.status, p.last_parsed_at,
                   m.code AS marketplace_code, m.name AS marketplace_name,
                   c.name AS category_name,
                   EXISTS(
                       SELECT 1 FROM user_tracked_products utp
                       WHERE utp.product_id = p.id AND utp.user_id = :uid AND utp.is_active = TRUE
                   ) AS is_tracked_by_me
            FROM products p
            JOIN marketplaces m ON m.id = p.marketplace_id
            LEFT JOIN categories c ON c.id = p.category_id
            ORDER BY p.id ASC
            """
        ),
        {"uid": current_user.id},
    )
    return [dict(r) for r in rows.mappings().all()]


@router.get("/{product_id}/detail")
async def get_product_detail(
    product_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    res = await db.execute(
        text(
            """
            SELECT p.*, m.code AS marketplace_code, m.name AS marketplace_name,
                   c.name AS category_name,
                   utp.id AS tracking_id, utp.target_price, utp.notify_on_restock,
                   utp.custom_note, utp.is_active AS tracking_active
            FROM products p
            JOIN marketplaces m ON m.id = p.marketplace_id
            LEFT JOIN categories c ON c.id = p.category_id
            LEFT JOIN user_tracked_products utp
              ON utp.product_id = p.id AND utp.user_id = :uid AND utp.is_active = TRUE
            WHERE p.id = :pid
            """
        ),
        {"pid": product_id, "uid": current_user.id},
    )
    row = res.mappings().first()
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Товар не найден в системе")
    return dict(row)


@router.patch("/tracked/{product_id}", response_model=TrackedProductItemOut)
async def update_tracking_parameters(
    product_id: int,
    payload: UpdateTrackingRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TrackedProductItemOut:
    """
    UC-06: Изменение параметров отслеживания (целевая цена, уведомление о наличии, заметка).
    Проверяет принадлежность записи пользователю.
    """
    res = await db.execute(
        select(UserTrackedProduct).where(
            UserTrackedProduct.user_id == current_user.id,
            UserTrackedProduct.product_id == product_id,
        )
    )
    link = res.scalar_one_or_none()
    if not link:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Товар не найден в вашем списке отслеживания",
        )

    if payload.target_price is not None:
        link.target_price = Decimal(str(round(payload.target_price, 2)))
    if payload.notify_on_restock is not None:
        link.notify_on_restock = payload.notify_on_restock
    if payload.is_active is not None:
        link.is_active = payload.is_active
    if payload.custom_note is not None:
        link.custom_note = payload.custom_note

    await db.commit()

    view_res = await db.execute(
        text(
            """
            SELECT * FROM v_user_tracked_catalog_detailed
            WHERE user_id = :uid AND product_id = :pid
            """
        ),
        {"uid": current_user.id, "pid": product_id},
    )
    row = view_res.mappings().first()
    return _row_to_tracked_item(dict(row))


@router.delete("/tracked/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_product_from_tracking(
    product_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """
    UC-07: Удаление товара из списка отслеживания.
    При удалении связи автоматически срабатывает триггер БД trg_handle_tracking_lifecycle:
    если товар больше никто не отслеживает, он помечается как 'inactive'.
    """
    res = await db.execute(
        select(UserTrackedProduct).where(
            UserTrackedProduct.user_id == current_user.id,
            UserTrackedProduct.product_id == product_id,
        )
    )
    link = res.scalar_one_or_none()
    if not link:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Товар не найден в вашем списке отслеживания",
        )

    await db.delete(link)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/alerts/my", response_model=list[PriceAlertLogOut])
async def get_my_price_alerts(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[PriceAlertLogOut]:
    """
    Возвращает историю сработавших ценовых и складских алертов пользователя (UC-18, UC-19).
    """
    rows = await db.execute(
        text(
            """
            SELECT pal.id, pal.product_id, p.title AS product_title, p.article,
                   pal.channel_type, pal.alert_type, pal.old_price, pal.new_price,
                   pal.target_price, pal.message_text, pal.delivery_status, pal.sent_at
            FROM price_alerts_log pal
            JOIN products p ON p.id = pal.product_id
            WHERE pal.user_id = :uid
            ORDER BY pal.sent_at DESC
            LIMIT 50
            """
        ),
        {"uid": current_user.id},
    )
    return [
        PriceAlertLogOut(
            id=r["id"],
            product_id=r["product_id"],
            product_title=r["product_title"],
            article=r["article"],
            channel_type=r["channel_type"],
            alert_type=r["alert_type"],
            old_price=float(r["old_price"]) if r["old_price"] is not None else None,
            new_price=float(r["new_price"]),
            target_price=float(r["target_price"]) if r["target_price"] is not None else None,
            message_text=r["message_text"],
            delivery_status=r["delivery_status"],
            sent_at=r["sent_at"],
        )
        for r in rows.mappings().all()
    ]
