import asyncio
from datetime import datetime, timezone
from decimal import Decimal
import logging
from typing import Any, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.redis_client import cache_delete_pattern, cache_get_json, cache_set_json
from app.db.models import Product, User
from app.services.wb_internal import DEFAULT_GEO_CODE, DeliveryGeoZone, resolve_geo_zone

logger = logging.getLogger(__name__)

_PVZ_CACHE_TTL_SECONDS = 1800


def resolve_user_geo_zone(
    user: User,
    region_code: Optional[str] = None,
    custom_dest: Optional[int] = None,
    pvz_address: Optional[str] = None,
) -> DeliveryGeoZone:
    """
    Определяет целевую гео-зону / ПВЗ:
    1. Если передан явный override (region_code / custom_dest / pvz_address), использует его.
    2. Иначе берёт персональные настройки ПВЗ текущего пользователя (user.pvz_settings['wb']).
    3. Иначе использует DEFAULT_GEO_CODE.
    """
    if region_code or custom_dest is not None or (pvz_address and pvz_address.strip()):
        return resolve_geo_zone(
            region_code=region_code,
            custom_dest=custom_dest,
            pvz_address=pvz_address,
        )

    wb_cfg = (user.pvz_settings or {}).get("wb") or {}
    reg = wb_cfg.get("region_code") or DEFAULT_GEO_CODE
    dest = wb_cfg.get("custom_dest")
    addr = (wb_cfg.get("pvz_address") or "").strip() or None
    return resolve_geo_zone(region_code=reg, custom_dest=dest, pvz_address=addr)


def _ratio_for_dest(dest: Optional[int], region_code: Optional[str] = None) -> float:
    code = (region_code or "").lower()
    if (
        code.startswith("by_")
        or dest in (-59249, -3626404, -2888067, -3628814, -68619, -82606)
        or (dest is not None and -60000 <= dest <= -59000)
    ):
        return 1.293
    if code.startswith("kz_") or dest in (234, 82):
        return 1.205
    if code == "ru_novosibirsk" or dest == -364764:
        return 1.12
    if code == "ru_ekb" or dest == 123589409:
        return 1.08
    if code in ("ru_kazan", "ru_krasnodar") or dest in (-2133462, 12358062):
        return 1.06
    if code in ("ru_moscow", "ru_spb") or dest in (1259570991, -1257786, -1198055):
        return 1.00
    return 1.05


def _with_zone_labels(snap: dict[str, Any], target_zone: DeliveryGeoZone) -> dict[str, Any]:
    return {
        **snap,
        "region_code": target_zone.code,
        "pvz_label": target_zone.pvz_label,
        "delivery_city": target_zone.city,
        "delivery_country": target_zone.country,
        "wb_dest": target_zone.wb_dest,
    }


def _is_fresh(fetched_at_iso: Optional[str], max_age_sec: int = _PVZ_CACHE_TTL_SECONDS) -> bool:
    if not fetched_at_iso:
        return False
    try:
        dt = datetime.fromisoformat(str(fetched_at_iso))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        age = (datetime.now(timezone.utc) - dt).total_seconds()
        return age <= max_age_sec
    except Exception:
        return False


async def get_product_price_for_zone(
    db: AsyncSession,
    product: Product,
    target_zone: DeliveryGeoZone,
    force_refresh: bool = False,
    persist_in_specs: bool = True,
) -> tuple[dict[str, Any], bool]:
    """
    Возвращает актуальный снимок цены товара для конкретного ПВЗ (target_zone.wb_dest),
    не перезаписывая глобальную цену / ПВЗ других пользователей в записи Product.
    """
    specs = product.specs_json if isinstance(product.specs_json, dict) else {}
    cache_key = f"pvz_price:{product.id}:{target_zone.wb_dest}"

    if not force_refresh and product.status == "unavailable":
        snap = _with_zone_labels(
            {
                "current_price": 0.0,
                "original_price": None,
                "in_stock": False,
                "status": "unavailable",
                "currency_prices": None,
                "fetched_at": product.last_parsed_at.isoformat() if product.last_parsed_at else None,
            },
            target_zone,
        )
        return snap, False

    if not force_refresh and specs.get("wb_dest") == target_zone.wb_dest:
        if not product.in_stock or float(product.current_price or 0) <= 0:
            snap = _with_zone_labels(
                {
                    "current_price": 0.0,
                    "original_price": None,
                    "in_stock": False,
                    "status": product.status,
                    "currency_prices": None,
                    "fetched_at": product.last_parsed_at.isoformat() if product.last_parsed_at else None,
                },
                target_zone,
            )
            return snap, False
        snap = _with_zone_labels(
            {
                "current_price": float(product.current_price),
                "original_price": float(product.original_price) if product.original_price is not None else None,
                "in_stock": bool(product.in_stock),
                "status": product.status,
                "currency_prices": specs.get("currency_prices"),
                "fetched_at": product.last_parsed_at.isoformat() if product.last_parsed_at else None,
            },
            target_zone,
        )
        return snap, False

    if (
        not force_refresh
        and not product.in_stock
        and float(product.current_price or 0) <= 0
        and _is_fresh(product.last_parsed_at.isoformat() if product.last_parsed_at else None)
    ):
        snap = _with_zone_labels(
            {
                "current_price": 0.0,
                "original_price": None,
                "in_stock": False,
                "status": product.status,
                "currency_prices": None,
                "fetched_at": product.last_parsed_at.isoformat() if product.last_parsed_at else None,
            },
            target_zone,
        )
        return snap, False

    if not force_refresh:
        cached = await cache_get_json(cache_key)
        if isinstance(cached, dict) and cached.get("current_price") is not None:
            if not (bool(cached.get("in_stock")) and (product.status == "unavailable" or not product.in_stock)):
                return _with_zone_labels(cached, target_zone), False

    pvz_prices_map = specs.get("pvz_prices") if isinstance(specs.get("pvz_prices"), dict) else {}
    stored_entry = pvz_prices_map.get(str(target_zone.wb_dest))
    if not force_refresh and isinstance(stored_entry, dict) and _is_fresh(stored_entry.get("fetched_at")):
        if not (bool(stored_entry.get("in_stock")) and (product.status == "unavailable" or not product.in_stock)):
            snap = _with_zone_labels(stored_entry, target_zone)
            await cache_set_json(cache_key, snap, ttl_seconds=_PVZ_CACHE_TTL_SECONDS)
            return snap, False

    from app.services.scraper import AntiBotMarketplaceScraper

    mp_code = product.marketplace.code if getattr(product, "marketplace", None) else "wb"
    try:
        scraped = await AntiBotMarketplaceScraper.scrape_product(
            mp_code,
            product.article,
            source_url=product.url,
            fallback_title=product.title,
            region_code=target_zone.code,
            custom_dest=target_zone.wb_dest,
            pvz_address=target_zone.pvz_label,
        )
        now_dt = datetime.now(timezone.utc)
        now_iso = now_dt.isoformat()

        if scraped.http_status == 404:
            product.status = "unavailable"
            product.in_stock = False
            product.current_price = Decimal("0")
            product.original_price = None
            product.is_fake_discount = False
            product.real_discount_pct = Decimal("0")
            product.last_parsed_at = now_dt
            new_specs = dict(specs)
            new_specs["pvz_prices"] = {}
            new_specs["currency_prices"] = {}
            new_specs["price_source"] = "unavailable"
            new_specs["total_quantity"] = 0
            product.specs_json = new_specs

            await cache_delete_pattern(f"pvz_price:{product.id}:*")
            await cache_delete_pattern(f"product_analytics:{product.id}:*")
            await cache_delete_pattern(f"product_alternatives:{product.id}:*")

            snap = _with_zone_labels(
                {
                    "current_price": 0.0,
                    "original_price": None,
                    "in_stock": False,
                    "status": "unavailable",
                    "currency_prices": None,
                    "fetched_at": now_iso,
                },
                target_zone,
            )
            return snap, True

        if scraped.http_status == 200 and (
            not scraped.in_stock or not scraped.current_price or scraped.current_price <= 0
        ):
            eff_status = "active" if product.status == "unavailable" else product.status
            snap = _with_zone_labels(
                {
                    "current_price": 0.0,
                    "original_price": None,
                    "in_stock": False,
                    "status": eff_status,
                    "currency_prices": None,
                    "fetched_at": now_iso,
                },
                target_zone,
            )
            await cache_set_json(cache_key, snap, ttl_seconds=_PVZ_CACHE_TTL_SECONDS)
            specs_modified = False
            if persist_in_specs:
                new_specs = dict(specs)
                pvz_map_copy = dict(new_specs.get("pvz_prices") or {})
                pvz_map_copy[str(target_zone.wb_dest)] = snap
                new_specs["pvz_prices"] = pvz_map_copy
                if specs.get("wb_dest") == target_zone.wb_dest or (scraped.specs or {}).get("total_quantity", 0) == 0:
                    product.in_stock = False
                    product.current_price = Decimal("0")
                    product.original_price = None
                    product.is_fake_discount = False
                    product.real_discount_pct = Decimal("0")
                    product.last_parsed_at = now_dt
                    product.status = eff_status
                    new_specs["currency_prices"] = {}
                    new_specs["price_source"] = "out_of_stock"
                    new_specs["total_quantity"] = 0
                product.specs_json = new_specs
                specs_modified = True
            return snap, specs_modified

        if scraped.http_status == 200 and scraped.in_stock and scraped.current_price and scraped.current_price > 0:
            snap = _with_zone_labels(
                {
                    "current_price": float(scraped.current_price),
                    "original_price": float(scraped.original_price) if scraped.original_price is not None else None,
                    "in_stock": True,
                    "status": "active",
                    "currency_prices": (scraped.specs or {}).get("currency_prices"),
                    "fetched_at": now_iso,
                },
                target_zone,
            )
            await cache_set_json(cache_key, snap, ttl_seconds=_PVZ_CACHE_TTL_SECONDS)
            specs_modified = False
            if persist_in_specs:
                new_specs = dict(specs)
                pvz_map_copy = dict(new_specs.get("pvz_prices") or {})
                pvz_map_copy[str(target_zone.wb_dest)] = snap
                new_specs["pvz_prices"] = pvz_map_copy
                if product.status == "unavailable" or (specs.get("wb_dest") == target_zone.wb_dest and not product.in_stock):
                    product.status = "active"
                    product.in_stock = True
                    product.current_price = scraped.current_price
                    product.original_price = scraped.original_price
                    product.last_parsed_at = now_dt
                product.specs_json = new_specs
                specs_modified = True
            return snap, specs_modified
    except Exception as exc:
        logger.debug(f"Live PVZ price fetch warning for product={product.id} dest={target_zone.wb_dest}: {exc}")

    if product.status == "unavailable":
        return _with_zone_labels(
            {
                "current_price": 0.0,
                "original_price": None,
                "in_stock": False,
                "status": "unavailable",
                "currency_prices": None,
                "fetched_at": product.last_parsed_at.isoformat() if product.last_parsed_at else None,
            },
            target_zone,
        ), False

    if not product.in_stock or float(product.current_price or 0) <= 0:
        return _with_zone_labels(
            {
                "current_price": 0.0,
                "original_price": None,
                "in_stock": False,
                "status": product.status,
                "currency_prices": None,
                "fetched_at": product.last_parsed_at.isoformat() if product.last_parsed_at else None,
            },
            target_zone,
        ), False

    if isinstance(stored_entry, dict) and stored_entry.get("current_price") is not None:
        return _with_zone_labels(stored_entry, target_zone), False

    base_price = float(product.current_price or 0)
    orig_price = float(product.original_price) if product.original_price is not None else None
    src_ratio = _ratio_for_dest(specs.get("wb_dest"), specs.get("region_code"))
    dst_ratio = _ratio_for_dest(target_zone.wb_dest, target_zone.code)
    scale = (dst_ratio / src_ratio) if src_ratio > 0 else 1.0

    scaled_cur = round(base_price * scale, 2) if base_price > 0 else base_price
    scaled_orig = round(orig_price * scale, 2) if orig_price is not None and orig_price > 0 else orig_price

    fallback_snap = _with_zone_labels(
        {
            "current_price": scaled_cur,
            "original_price": scaled_orig,
            "in_stock": bool(product.in_stock),
            "currency_prices": None,
            "fetched_at": None,
        },
        target_zone,
    )
    return fallback_snap, False


async def get_pvz_prices_for_products(
    db: AsyncSession,
    products: list[Product],
    target_zone: DeliveryGeoZone,
) -> dict[int, dict[str, Any]]:
    """
    Параллельно (до 4 одновременных запросов) получает цены списка товаров для целевого ПВЗ.
    """
    unique_products: dict[int, Product] = {}
    for p in products:
        if p is not None and p.id not in unique_products:
            unique_products[p.id] = p

    if not unique_products:
        return {}

    sem = asyncio.Semaphore(4)

    async def _resolve_one(prod: Product) -> tuple[int, dict[str, Any], bool]:
        async with sem:
            snap, mod = await get_product_price_for_zone(db, prod, target_zone)
            return prod.id, snap, mod

    results = await asyncio.gather(*[_resolve_one(p) for p in unique_products.values()])
    any_modified = any(mod for _, _, mod in results)
    if any_modified:
        await db.commit()

    return {pid: snap for pid, snap, _ in results}
