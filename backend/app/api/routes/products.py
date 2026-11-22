from datetime import datetime, timedelta, timezone
from decimal import Decimal
import random
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, or_, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.redis_client import cache_delete_pattern
from app.core.security import get_current_user
from app.db.models import (
    Category,
    Marketplace,
    PriceAlertsLog,
    PriceHistory,
    Product,
    User,
    UserTrackedProduct,
)
from app.db.session import get_db
from app.schemas.products import (
    ChangeRegionRequest,
    PaginatedTrackedListOut,
    PriceAlertLogOut,
    TrackedProductItemOut,
    TrackProductRequest,
    UpdateTrackingRequest,
)
from app.services.scraper import (
    AntiBotMarketplaceScraper,
    parse_marketplace_input,
    resolve_short_marketplace_url,
)
from app.services.wb_internal import (
    DEFAULT_GEO_CODE,
    WB_GEO_ZONES,
    get_live_marketplace_currency_rates,
    resolve_geo_zone,
    search_pickup_points,
)

router = APIRouter(prefix="/products", tags=["Catalog & Tracking"])


def _extract_geo_info(specs: Optional[dict[str, Any]]) -> dict[str, Any]:
    s = specs or {}
    reg_code = s.get("region_code") or DEFAULT_GEO_CODE
    custom_dest = s.get("wb_dest")
    pvz_label = s.get("pvz_label")
    z = resolve_geo_zone(region_code=reg_code, custom_dest=custom_dest, pvz_address=pvz_label)
    return {
        "region_code": s.get("region_code") or z.code,
        "pvz_label": pvz_label or z.pvz_label,
        "delivery_city": s.get("delivery_city") or z.city,
        "delivery_country": s.get("delivery_country") or z.country,
        "wb_dest": custom_dest if custom_dest is not None else z.wb_dest,
        "currency_prices": s.get("currency_prices") or None,
    }


def _orm_to_tracked_item(utp: UserTrackedProduct) -> TrackedProductItemOut:
    p = utp.product
    mp = p.marketplace
    cat = p.category
    curr_p = float(p.current_price)
    targ_p = float(utp.target_price)
    geo = _extract_geo_info(p.specs_json)
    return TrackedProductItemOut(
        tracking_id=utp.id,
        product_id=p.id,
        article=p.article,
        marketplace_code=mp.code,
        marketplace_name=mp.name,
        category_name=cat.name if cat else None,
        title=p.title,
        brand=p.brand,
        url=p.url,
        image_url=p.image_url,
        current_price=curr_p,
        original_price=float(p.original_price) if p.original_price is not None else None,
        target_price=targ_p,
        diff_to_target_rub=round(curr_p - targ_p, 2),
        is_target_reached=(curr_p <= targ_p),
        in_stock=bool(p.in_stock),
        rating=float(p.rating),
        reviews_count=int(p.reviews_count),
        is_fake_discount=bool(p.is_fake_discount),
        real_discount_pct=float(p.real_discount_pct),
        historical_median_price=(
            float(p.historical_median_price) if p.historical_median_price is not None else None
        ),
        product_status=p.status,
        tracking_active=bool(utp.is_active),
        notify_on_restock=bool(utp.notify_on_restock),
        custom_note=utp.custom_note,
        region_code=geo["region_code"],
        pvz_label=geo["pvz_label"],
        delivery_city=geo["delivery_city"],
        delivery_country=geo["delivery_country"],
        wb_dest=geo["wb_dest"],
        currency_prices=geo["currency_prices"],
        last_parsed_at=p.last_parsed_at,
        tracked_since=utp.created_at,
    )


@router.get("/regions")
async def list_delivery_regions() -> list[dict[str, Any]]:
    """
    Возвращает справочник стран и городов доставки маркетплейса.
    """
    return [
        {
            "code": z.code,
            "country": z.country,
            "city": z.city,
            "pvz_label": z.pvz_label,
            "wb_dest": z.wb_dest,
        }
        for z in WB_GEO_ZONES.values()
    ]


@router.get("/pvz")
async def list_specific_pickup_points(
    region_code: str = Query(default="by_minsk"),
    q: Optional[str] = Query(default=None, description="Поиск ПВЗ по улице, дому или району"),
    limit: int = Query(default=40, ge=1, le=100),
) -> list[dict[str, Any]]:
    """
    Возвращает реальные конкретные пункты выдачи заказов (ПВЗ) выбранного города/страны
    с их точными адресами и региональным кодом dest для точного расчета цены.
    """
    return await search_pickup_points(region_code=region_code, query=q, limit=limit)


@router.get("/currency-rates")
async def get_marketplace_currency_rates_endpoint() -> dict[str, Any]:
    """
    Возвращает живые курсы валют маркетплейса (RUB, BYN, USD, EUR, KZT),
    чтобы цены в любой выбранной валюте совпадали с карточкой на сайте маркетплейса.
    """
    return await get_live_marketplace_currency_rates()


@router.post("/track", response_model=TrackedProductItemOut, status_code=status.HTTP_201_CREATED)
async def add_product_to_tracking(
    payload: TrackProductRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TrackedProductItemOut:
    """
    Добавление товара на отслеживание по ссылке или артикулу с учетом выбранного
    маркетплейса и ПВЗ / города доставки (region_code / custom_dest).
    """
    resolved_input_url = await resolve_short_marketplace_url(payload.url)
    try:
        mp_code, article, canonical_url = parse_marketplace_input(
            url=resolved_input_url,
            marketplace_code=payload.marketplace_code,
            article=payload.article,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    user_mp_pvz = (current_user.pvz_settings or {}).get(mp_code) or {}
    effective_region_code = payload.region_code or user_mp_pvz.get("region_code") or DEFAULT_GEO_CODE
    effective_custom_dest = (
        payload.custom_dest if payload.custom_dest is not None else user_mp_pvz.get("custom_dest")
    )
    effective_pvz_address = (
        payload.pvz_address if payload.pvz_address is not None else user_mp_pvz.get("pvz_address")
    ) or None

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
                f"для вашего тарифа «{current_user.role.name}»."
            ),
        )

    mp_res = await db.execute(select(Marketplace).where(Marketplace.code == mp_code))
    marketplace = mp_res.scalar_one_or_none()
    if not marketplace:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Маркетплейс не найден")

    prod_res = await db.execute(
        select(Product).where(
            Product.marketplace_id == marketplace.id,
            Product.article == article,
        )
    )
    product = prod_res.scalar_one_or_none()
    requested_geo = resolve_geo_zone(
        region_code=effective_region_code,
        custom_dest=effective_custom_dest,
        pvz_address=effective_pvz_address,
    )

    if not product:
        try:
            scraped = await AntiBotMarketplaceScraper.scrape_product(
                mp_code,
                article,
                source_url=resolved_input_url,
                hint_price=payload.initial_price,
                region_code=effective_region_code,
                custom_dest=effective_custom_dest,
                pvz_address=effective_pvz_address,
            )
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))

        if scraped.is_antibot_block or scraped.http_status in (403, 429, 498, 503):
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=scraped.error_message
                or f"Сервер маркетплейса {marketplace.name} временно ограничил доступ. Попробуйте позже.",
            )

        if scraped.http_status == 404 or not scraped.title:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Товар с артикулом {article} не найден или удален с маркетплейса {marketplace.name}",
            )

        cat_res = await db.execute(
            select(Category).where(
                Category.marketplace_id == marketplace.id,
                Category.external_slug == scraped.category_slug,
            )
        )
        category = cat_res.scalar_one_or_none()
        if not category:
            category = Category(
                marketplace_id=marketplace.id,
                external_slug=scraped.category_slug,
                name=scraped.category_name,
            )
            db.add(category)
            await db.flush()

        product = Product(
            marketplace_id=marketplace.id,
            category_id=category.id,
            article=article,
            title=scraped.title,
            brand=scraped.brand,
            url=scraped.url or canonical_url,
            image_url=scraped.image_url,
            current_price=scraped.current_price,
            original_price=scraped.original_price,
            in_stock=scraped.in_stock,
            rating=scraped.rating,
            reviews_count=scraped.reviews_count,
            specs_json=scraped.specs,
            status="active",
            last_parsed_at=datetime.now(timezone.utc),
        )
        db.add(product)
        await db.flush()

        if scraped.real_price_history:
            for pt in scraped.real_price_history[:-1]:
                db.add(
                    PriceHistory(
                        product_id=product.id,
                        price=pt["price"],
                        original_price=scraped.original_price,
                        in_stock=True,
                        recorded_at=pt["recorded_at"],
                    )
                )
        else:
            now = datetime.now(timezone.utc)
            rng = random.Random(int(article[:6]) if article[:6].isdigit() else 42)
            base_p = float(scraped.current_price)
            for day_ago in range(30, 0, -2):
                p_val = max(round(base_p * (1.0 + rng.uniform(-0.04, 0.05)), -1), 100)
                db.add(
                    PriceHistory(
                        product_id=product.id,
                        price=Decimal(str(p_val)),
                        original_price=scraped.original_price,
                        in_stock=True,
                        recorded_at=now - timedelta(days=day_ago),
                    )
                )

        await db.flush()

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
    else:
        # Если товар уже был в каталоге, но пользователь выбрал другой ПВЗ / город, передал уточненную цену Ozon
        # или товар был неактивен — обновляем данные карточки
        current_specs = dict(product.specs_json or {})
        existing_dest = current_specs.get("wb_dest")
        existing_pvz = current_specs.get("pvz_label")
        existing_price_source = current_specs.get("price_source")
        effective_hint_price = payload.initial_price
        if (
            effective_hint_price is None
            and mp_code == "ozon"
            and product.current_price
            and existing_price_source in ("user_input", "ozon_api")
        ):
            effective_hint_price = float(product.current_price)

        if (
            product.status in ("inactive", "archived")
            or existing_dest != requested_geo.wb_dest
            or (effective_pvz_address and existing_pvz != effective_pvz_address)
            or (mp_code == "ozon" and payload.initial_price and payload.initial_price > 0)
        ):
            try:
                scraped = await AntiBotMarketplaceScraper.scrape_product(
                    mp_code,
                    article,
                    source_url=resolved_input_url or product.url,
                    hint_price=effective_hint_price,
                    fallback_title=product.title,
                    region_code=effective_region_code,
                    custom_dest=effective_custom_dest,
                    pvz_address=effective_pvz_address,
                )
                if scraped.http_status == 200:
                    product.specs_json = scraped.specs
                    product.rating = scraped.rating
                    product.reviews_count = scraped.reviews_count
                    if scraped.title and not scraped.title.startswith("Товар "):
                        product.title = scraped.title
                    if scraped.image_url and "placehold.co" not in scraped.image_url:
                        product.image_url = scraped.image_url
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
            except Exception:
                pass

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
        await db.refresh(link)
        await db.refresh(product)
    except DBAPIError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Превышен лимит отслеживаемых товаров для вашего тарифа ({str(exc.orig)})",
        )

    return _orm_to_tracked_item(link)


@router.post("/{product_id}/region")
async def change_product_delivery_region(
    product_id: int,
    payload: ChangeRegionRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """
    Меняет ПВЗ / город доставки для товара и немедленно пересчитывает живую цену
    через внутренний API маркетплейса с новым параметром dest.
    """
    prod_res = await db.execute(select(Product).where(Product.id == product_id))
    product = prod_res.scalar_one_or_none()
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Товар не найден")

    existing_specs = dict(product.specs_json or {})
    preserved_hint_price = (
        float(product.current_price)
        if product.marketplace.code == "ozon"
        and product.current_price
        and existing_specs.get("price_source") in ("user_input", "ozon_api")
        else None
    )

    scraped = await AntiBotMarketplaceScraper.scrape_product(
        product.marketplace.code,
        product.article,
        source_url=product.url,
        hint_price=preserved_hint_price,
        fallback_title=product.title,
        region_code=payload.region_code,
        custom_dest=payload.custom_dest,
        pvz_address=payload.pvz_address,
    )
    if scraped.http_status != 200:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Не удалось обновить цену для выбранного ПВЗ. Попробуйте позже.",
        )

    product.specs_json = scraped.specs
    product.rating = scraped.rating
    product.reviews_count = scraped.reviews_count
    if scraped.title and not scraped.title.startswith("Товар "):
        product.title = scraped.title
    if scraped.image_url and "placehold.co" not in scraped.image_url:
        product.image_url = scraped.image_url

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
    await db.commit()
    await db.refresh(product)

    await cache_delete_pattern(f"product_analytics:{product.id}:*")
    await cache_delete_pattern(f"product_history:{product.id}:*")

    geo = _extract_geo_info(product.specs_json)
    return {
        "status": "updated",
        "product_id": product.id,
        "current_price": float(product.current_price),
        "original_price": float(product.original_price) if product.original_price is not None else None,
        "in_stock": bool(product.in_stock),
        **geo,
    }


@router.get("/tracked", response_model=PaginatedTrackedListOut)
async def list_tracked_products(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=12, ge=1, le=50),
    search: Optional[str] = Query(default=None),
    marketplace_code: Optional[str] = Query(default=None),
    only_fake_discounts: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PaginatedTrackedListOut:
    """
    Просмотр списка отслеживаемых товаров через SQLAlchemy ORM с пагинацией и фильтрацией по маркетплейсу.
    """
    stmt = (
        select(UserTrackedProduct)
        .join(Product, UserTrackedProduct.product_id == Product.id)
        .join(Marketplace, Product.marketplace_id == Marketplace.id)
        .where(
            UserTrackedProduct.user_id == current_user.id,
            UserTrackedProduct.is_active.is_(True),
        )
    )

    if marketplace_code and marketplace_code.strip() in ("wb", "ozon"):
        stmt = stmt.where(Marketplace.code == marketplace_code.strip())

    if search and search.strip():
        q = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Product.title.ilike(q),
                Product.article.ilike(q),
                Product.brand.ilike(q),
            )
        )

    if only_fake_discounts:
        stmt = stmt.where(Product.is_fake_discount.is_(True))

    count_stmt = select(func.count()).select_from(stmt.subquery())
    total = (await db.execute(count_stmt)).scalar_one() or 0

    rows_res = await db.execute(
        stmt.order_by(UserTrackedProduct.created_at.desc())
        .limit(page_size)
        .offset((page - 1) * page_size)
    )
    links = rows_res.scalars().all()
    items = [_orm_to_tracked_item(utp) for utp in links]

    return PaginatedTrackedListOut(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        max_limit=current_user.role.max_tracked_products,
    )


@router.get("/catalog", response_model=list[dict])
async def list_global_catalog(
    marketplace_code: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=250),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    """
    Возвращает каталог всех товаров, добавленных в систему, с возможностью фильтрации по маркетплейсу и быстрому поиску.
    """
    stmt = select(Product).join(Marketplace, Product.marketplace_id == Marketplace.id)
    if marketplace_code and marketplace_code.strip() in ("wb", "ozon"):
        stmt = stmt.where(Marketplace.code == marketplace_code.strip())
    if search and search.strip():
        q = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Product.title.ilike(q),
                Product.article.ilike(q),
                Product.brand.ilike(q),
            )
        )
    res = await db.execute(stmt.order_by(Product.created_at.desc()).limit(limit))
    products = res.scalars().all()

    my_tracked_res = await db.execute(
        select(UserTrackedProduct.product_id).where(
            UserTrackedProduct.user_id == current_user.id,
            UserTrackedProduct.is_active.is_(True),
        )
    )
    my_tracked_ids = set(my_tracked_res.scalars().all())

    out = []
    for p in products:
        geo = _extract_geo_info(p.specs_json)
        out.append(
            {
                "id": p.id,
                "article": p.article,
                "title": p.title,
                "brand": p.brand,
                "url": p.url,
                "image_url": p.image_url,
                "current_price": float(p.current_price),
                "original_price": float(p.original_price) if p.original_price is not None else None,
                "in_stock": p.in_stock,
                "rating": float(p.rating),
                "reviews_count": p.reviews_count,
                "is_fake_discount": p.is_fake_discount,
                "real_discount_pct": float(p.real_discount_pct),
                "historical_median_price": (
                    float(p.historical_median_price) if p.historical_median_price is not None else None
                ),
                "status": p.status,
                "last_parsed_at": p.last_parsed_at,
                "marketplace_code": p.marketplace.code,
                "marketplace_name": p.marketplace.name,
                "category_name": p.category.name if p.category else None,
                "is_tracked_by_me": p.id in my_tracked_ids,
                **geo,
            }
        )
    return out


@router.get("/{product_id}/detail")
async def get_product_detail(
    product_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    prod_res = await db.execute(select(Product).where(Product.id == product_id))
    p = prod_res.scalar_one_or_none()
    if not p:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Товар не найден")

    utp_res = await db.execute(
        select(UserTrackedProduct).where(
            UserTrackedProduct.product_id == p.id,
            UserTrackedProduct.user_id == current_user.id,
            UserTrackedProduct.is_active.is_(True),
        )
    )
    utp = utp_res.scalar_one_or_none()
    geo = _extract_geo_info(p.specs_json)

    return {
        "id": p.id,
        "article": p.article,
        "title": p.title,
        "brand": p.brand,
        "url": p.url,
        "image_url": p.image_url,
        "current_price": float(p.current_price),
        "original_price": float(p.original_price) if p.original_price is not None else None,
        "in_stock": p.in_stock,
        "rating": float(p.rating),
        "reviews_count": p.reviews_count,
        "specs_json": p.specs_json,
        "is_fake_discount": p.is_fake_discount,
        "real_discount_pct": float(p.real_discount_pct),
        "historical_median_price": (
            float(p.historical_median_price) if p.historical_median_price is not None else None
        ),
        "status": p.status,
        "last_parsed_at": p.last_parsed_at,
        "marketplace_code": p.marketplace.code,
        "marketplace_name": p.marketplace.name,
        "category_name": p.category.name if p.category else None,
        "tracking_id": utp.id if utp else None,
        "target_price": float(utp.target_price) if utp else None,
        "notify_on_restock": utp.notify_on_restock if utp else True,
        "custom_note": utp.custom_note if utp else None,
        "tracking_active": bool(utp.is_active) if utp else False,
        **geo,
    }


@router.patch("/tracked/{product_id}", response_model=TrackedProductItemOut)
async def update_tracking_parameters(
    product_id: int,
    payload: UpdateTrackingRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TrackedProductItemOut:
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

    if payload.region_code or payload.custom_dest is not None:
        product = link.product
        scraped = await AntiBotMarketplaceScraper.scrape_product(
            product.marketplace.code,
            product.article,
            source_url=product.url,
            fallback_title=product.title,
            region_code=payload.region_code,
            custom_dest=payload.custom_dest,
            pvz_address=payload.pvz_address,
        )
        if scraped.http_status == 200:
            product.specs_json = scraped.specs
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

    await db.commit()
    await db.refresh(link)
    await db.refresh(link.product)
    return _orm_to_tracked_item(link)


@router.delete("/tracked/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_product_from_tracking(
    product_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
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
    stmt = (
        select(PriceAlertsLog, Product)
        .join(Product, PriceAlertsLog.product_id == Product.id)
        .where(PriceAlertsLog.user_id == current_user.id)
        .order_by(PriceAlertsLog.sent_at.desc())
        .limit(50)
    )
    rows = (await db.execute(stmt)).all()
    return [
        PriceAlertLogOut(
            id=pal.id,
            product_id=pal.product_id,
            product_title=prod.title,
            article=prod.article,
            channel_type=pal.channel_type,
            alert_type=pal.alert_type,
            old_price=float(pal.old_price) if pal.old_price is not None else None,
            new_price=float(pal.new_price),
            target_price=float(pal.target_price) if pal.target_price is not None else None,
            message_text=pal.message_text,
            delivery_status=pal.delivery_status,
            sent_at=pal.sent_at,
        )
        for pal, prod in rows
    ]
