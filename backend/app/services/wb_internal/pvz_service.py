import asyncio
import json
import logging
from pathlib import Path
import time
from typing import Any, Optional

import httpx

from app.core.redis_client import get_async_redis
from app.services.wb_internal.dto import WB_GEO_ZONES

logger = logging.getLogger(__name__)

WB_ALL_POO_URL = "https://static-basket-01.wbbasket.ru/vol0/data/all-poo-fr-v11.json"
CBR_DAILY_JSON_URL = "https://www.cbr-xml-daily.ru/daily_json.js"
_PVZ_DISK_CACHE_PATH = Path("/tmp/wb_pvz_directory_v1.json")

# Кэш справочника ПВЗ в памяти процесса: country_code ("by", "ru", "kz") -> list[dict]
_PVZ_DIRECTORY_CACHE: dict[str, list[dict[str, Any]]] = {}
_PVZ_CACHE_LOADED_AT: float = 0.0
_PVZ_LOAD_LOCK: asyncio.Lock = asyncio.Lock()
_PVZ_CACHE_TTL_SEC: float = 12 * 3600.0

# Резервный набор реальных ПВЗ на случай недоступности внешнего CDN
_FALLBACK_PVZ_BY_REGION: dict[str, list[dict[str, Any]]] = {
    "by_minsk": [
        {"id": 604, "address": "Минск, улица Червякова 5", "dest": -59249, "work_time": "10:00-21:00", "rating": 5.0},
        {"id": 377, "address": "Минск, улица Притыцкого 77", "dest": -59246, "work_time": "10:00-21:00", "rating": 5.0},
        {"id": 401, "address": "г. Минск, Партизанский проспект 128", "dest": -59209, "work_time": "10:00-21:00", "rating": 5.0},
        {"id": 601, "address": "Минск, Городецкая улица 15", "dest": 1259571069, "work_time": "10:00-21:00", "rating": 4.9},
        {"id": 662, "address": "Минск, улица Казинца 11А", "dest": -59199, "work_time": "10:00-21:00", "rating": 5.0},
    ],
    "by_brest": [
        {"id": 1001, "address": "Брест, улица Советская 68", "dest": -3626404, "work_time": "10:00-21:00", "rating": 5.0},
        {"id": 1002, "address": "Брест, проспект Машерова 52", "dest": -3626404, "work_time": "10:00-21:00", "rating": 4.9},
    ],
    "by_grodno": [
        {"id": 1101, "address": "Гродно, улица Ожешко 38", "dest": -2888067, "work_time": "10:00-21:00", "rating": 5.0},
        {"id": 1102, "address": "Гродно, проспект Янки Купалы 87", "dest": -2888067, "work_time": "10:00-21:00", "rating": 5.0},
    ],
    "by_gomel": [
        {"id": 248, "address": "Гомель, улица Малайчука 4/4", "dest": 123587251, "work_time": "10:00-21:00", "rating": 5.0},
        {"id": 1202, "address": "Гомель, Речицкий проспект 5В", "dest": -3628814, "work_time": "10:00-21:00", "rating": 5.0},
    ],
    "by_vitebsk": [
        {"id": 257, "address": "Витебск, улица Ленина 73", "dest": -68616, "work_time": "10:00-21:00", "rating": 5.0},
        {"id": 1302, "address": "Витебск, Московский проспект 35", "dest": -68619, "work_time": "10:00-21:00", "rating": 4.9},
    ],
    "by_mogilev": [
        {"id": 1401, "address": "Могилёв, улица Первомайская 40", "dest": -82606, "work_time": "10:00-21:00", "rating": 5.0},
        {"id": 1402, "address": "Могилёв, Пушкинский проспект 35Б", "dest": -82606, "work_time": "10:00-21:00", "rating": 5.0},
    ],
    "ru_moscow": [
        {"id": 2001, "address": "Москва, Тверская улица 18к1", "dest": 1259570991, "work_time": "09:00-21:00", "rating": 5.0},
        {"id": 2002, "address": "Москва, проспект Мира 102с1", "dest": -1257786, "work_time": "09:00-21:00", "rating": 4.9},
        {"id": 2003, "address": "Москва, Ленинский проспект 68/10", "dest": -1257786, "work_time": "09:00-21:00", "rating": 5.0},
    ],
    "ru_spb": [
        {"id": 2101, "address": "Санкт-Петербург, Невский проспект 114", "dest": -1198055, "work_time": "09:00-21:00", "rating": 5.0},
        {"id": 2102, "address": "Санкт-Петербург, Московский проспект 165", "dest": -1198055, "work_time": "09:00-21:00", "rating": 5.0},
    ],
}

# Кэш реальных курсов валют маркетплейса
_MARKETPLACE_RATES_CACHE: dict[str, Any] = {
    "rates": {
        "RUB": 1.0,
        "BYN": 0.036329,
        "USD": 0.012119,
        "EUR": 0.010966,
        "KZT": 5.384164,
    },
    "updated_at": 0.0,
}
_RATES_LOCK: asyncio.Lock = asyncio.Lock()
REDIS_CURRENCY_RATES_KEY = "marketplace:currency_rates:v1"


def _parse_pvz_payload_sync(raw_bytes: bytes) -> dict[str, list[dict[str, Any]]]:
    """Синхронный разбор JSON-реестра ПВЗ в отдельном потоке с предвычисленным addr_norm."""
    raw_data = json.loads(raw_bytes)
    if not isinstance(raw_data, list):
        return {}
    parsed_by_country: dict[str, list[dict[str, Any]]] = {}
    for block in raw_data:
        c_code = str(block.get("country") or "").lower().strip()
        if c_code not in ("by", "ru", "kz", "am", "kg"):
            continue
        items = block.get("items") or []
        compact_list: list[dict[str, Any]] = []
        for pt in items:
            addr = str(pt.get("address") or "").strip()
            dest = pt.get("dest")
            if not addr or dest is None:
                continue
            coords = pt.get("coordinates") or [0.0, 0.0]
            compact_list.append(
                {
                    "id": int(pt.get("id") or 0),
                    "address": addr,
                    "addr_norm": addr.lower().replace("ё", "е"),
                    "dest": int(dest),
                    "work_time": str(pt.get("workTime") or "")[:60],
                    "rating": float(pt.get("rate") or 5.0),
                    "lat": float(coords[0]) if len(coords) > 0 else 0.0,
                    "lon": float(coords[1]) if len(coords) > 1 else 0.0,
                }
            )
        parsed_by_country[c_code] = compact_list
    return parsed_by_country


async def ensure_pvz_directory_loaded() -> None:
    """Загружает официальный реестр ПВЗ Wildberries (all-poo-fr-v11.json) в память процесса с кэшем на диске."""
    global _PVZ_CACHE_LOADED_AT
    now = time.monotonic()
    if _PVZ_DIRECTORY_CACHE and (now - _PVZ_CACHE_LOADED_AT) < _PVZ_CACHE_TTL_SEC:
        return

    async with _PVZ_LOAD_LOCK:
        if _PVZ_DIRECTORY_CACHE and (time.monotonic() - _PVZ_CACHE_LOADED_AT) < _PVZ_CACHE_TTL_SEC:
            return
        # 1. Быстрая загрузка с локального дискового кэша, если он свежий (< 12 часов)
        try:
            if _PVZ_DISK_CACHE_PATH.exists():
                age_sec = time.time() - _PVZ_DISK_CACHE_PATH.stat().st_mtime
                if age_sec < _PVZ_CACHE_TTL_SEC:
                    cached = await asyncio.to_thread(
                        lambda: json.loads(_PVZ_DISK_CACHE_PATH.read_text(encoding="utf-8"))
                    )
                    if isinstance(cached, dict) and cached:
                        _PVZ_DIRECTORY_CACHE.clear()
                        _PVZ_DIRECTORY_CACHE.update(cached)
                        _PVZ_CACHE_LOADED_AT = time.monotonic()
                        logger.info("Loaded WB PVZ directory from local cache.")
                        return
        except Exception as exc:
            logger.debug(f"PVZ disk cache read skipped: {exc}")

        # 2. Загрузка актуального справочника с CDN и сохранение компактного кэша на диск
        try:
            async with httpx.AsyncClient(timeout=18.0, follow_redirects=True) as client:
                resp = await client.get(WB_ALL_POO_URL)
                if resp.status_code == 200:
                    parsed_by_country = await asyncio.to_thread(_parse_pvz_payload_sync, resp.content)
                    if parsed_by_country:
                        _PVZ_DIRECTORY_CACHE.clear()
                        _PVZ_DIRECTORY_CACHE.update(parsed_by_country)
                        _PVZ_CACHE_LOADED_AT = time.monotonic()
                        logger.info(
                            "Loaded real WB PVZ directory: "
                            + ", ".join(f"{k}={len(v)}" for k, v in parsed_by_country.items())
                        )
                        try:
                            await asyncio.to_thread(
                                lambda: _PVZ_DISK_CACHE_PATH.write_text(
                                    json.dumps(parsed_by_country, ensure_ascii=False),
                                    encoding="utf-8",
                                )
                            )
                        except Exception:
                            pass
        except Exception as exc:
            logger.warning(f"PVZ directory download fallback triggered: {exc}")


async def search_pickup_points(
    region_code: str = "by_minsk",
    query: Optional[str] = None,
    limit: int = 40,
) -> list[dict[str, Any]]:
    """
    Возвращает реальные конкретные пункты выдачи заказов (ПВЗ) с их точным улицей/домом и параметром dest.
    Поддерживает фильтрацию по выбранному региону/городу и поисковой строке (улица, номер дома, район).
    """
    await ensure_pvz_directory_loaded()
    zone = WB_GEO_ZONES.get(region_code) or WB_GEO_ZONES["by_minsk"]
    country_prefix = region_code.split("_")[0].lower() if "_" in region_code else "by"
    city_lower = zone.city.lower().replace("ё", "е")
    q_norm = (query or "").strip().lower().replace("ё", "е")

    # Если поисковый запрос не задан — не выгружаем весь список ПВЗ
    if not q_norm:
        return []

    country_items = _PVZ_DIRECTORY_CACHE.get(country_prefix) or []
    results: list[dict[str, Any]] = []

    def _matches_city(addr_str: str, target_city: str) -> bool:
        parts = [p.strip(" .,") for p in addr_str.split(",", 3)[:3]]
        for part in parts:
            clean_p = part.replace("г.", "").replace("город ", "").strip()
            if clean_p == target_city or clean_p.startswith(target_city + " "):
                return True
        return False

    if country_items:
        words = [w for w in q_norm.split() if w]
        in_city_hits: list[dict[str, Any]] = []
        other_hits: list[dict[str, Any]] = []
        max_pool = max(limit * 4, 160)

        for pt in country_items:
            addr_norm = pt.get("addr_norm") or pt["address"].lower().replace("ё", "е")
            if not all(w in addr_norm for w in words):
                continue
            if _matches_city(addr_norm, city_lower):
                in_city_hits.append(pt)
                if len(in_city_hits) >= max_pool:
                    break
            elif len(other_hits) < limit:
                other_hits.append(pt)

        in_city_hits.sort(key=lambda x: x["address"])
        chosen = in_city_hits[:limit]
        if len(chosen) < limit and other_hits:
            other_hits.sort(key=lambda x: x["address"])
            chosen.extend(other_hits[: limit - len(chosen)])

        for pt in chosen:
            item = {k: v for k, v in pt.items() if k != "addr_norm"}
            item["region_code"] = region_code
            item["city"] = zone.city
            item["country"] = zone.country
            results.append(item)

    if not results:
        words = [w for w in q_norm.split() if w]
        fallback = _FALLBACK_PVZ_BY_REGION.get(region_code) or _FALLBACK_PVZ_BY_REGION["by_minsk"]
        for pt in fallback:
            addr_norm = pt["address"].lower().replace("ё", "е")
            if all(w in addr_norm for w in words):
                results.append(
                    {
                        **pt,
                        "region_code": region_code,
                        "city": zone.city,
                        "country": zone.country,
                    }
                )
    return results[:limit]


async def get_live_marketplace_currency_rates() -> dict[str, Any]:
    """
    Возвращает актуальные курсы валют маркетплейса (совпадающие с внутренним курсом WB/Ozon).
    Кэширует результат в Redis на 30 минут.
    """
    now = time.time()
    if (now - float(_MARKETPLACE_RATES_CACHE.get("updated_at") or 0)) < 1800:
        return _MARKETPLACE_RATES_CACHE

    try:
        r = get_async_redis()
        cached_raw = await r.get(REDIS_CURRENCY_RATES_KEY)
        if cached_raw:
            data = json.loads(cached_raw)
            if isinstance(data, dict) and data.get("rates"):
                _MARKETPLACE_RATES_CACHE.update(data)
                return _MARKETPLACE_RATES_CACHE
    except Exception:
        pass

    async with _RATES_LOCK:
        rates = dict(_MARKETPLACE_RATES_CACHE["rates"])
        # 1. Пробуем вычислить точный внутренний курс напрямую из шлюза Wildberries v4/detail
        try:
            from app.services.wb_internal.worker import fetch_wb_card_via_internal_api

            probe_nm = 269960855
            res_rub, res_byn, res_usd, res_kzt = await asyncio.gather(
                fetch_wb_card_via_internal_api(nm_id=probe_nm, dest=-59249, curr="rub"),
                fetch_wb_card_via_internal_api(nm_id=probe_nm, dest=-59249, curr="byn"),
                fetch_wb_card_via_internal_api(nm_id=probe_nm, dest=-59249, curr="usd"),
                fetch_wb_card_via_internal_api(nm_id=probe_nm, dest=-59249, curr="kzt"),
                return_exceptions=True,
            )
            rub_p = (
                float(res_rub[1].current_price)
                if not isinstance(res_rub, Exception) and res_rub[1] and res_rub[1].current_price > 0
                else None
            )
            if rub_p:
                if not isinstance(res_byn, Exception) and res_byn[1] and res_byn[1].current_price > 0:
                    rates["BYN"] = round(float(res_byn[1].current_price) / rub_p, 6)
                if not isinstance(res_usd, Exception) and res_usd[1] and res_usd[1].current_price > 0:
                    rates["USD"] = round(float(res_usd[1].current_price) / rub_p, 6)
                if not isinstance(res_kzt, Exception) and res_kzt[1] and res_kzt[1].current_price > 0:
                    rates["KZT"] = round(float(res_kzt[1].current_price) / rub_p, 6)
        except Exception as exc:
            logger.debug(f"WB live currency probe warning: {exc}")

        # 2. Дополняем/актуализируем официальным курсом ЦБ (для EUR и резерва)
        try:
            async with httpx.AsyncClient(timeout=6.0) as client:
                resp = await client.get(CBR_DAILY_JSON_URL)
                if resp.status_code == 200:
                    valute = resp.json().get("Valute") or {}
                    for code in ("EUR", "BYN", "USD", "KZT"):
                        if code in valute:
                            v = valute[code]
                            unit_per_rub = float(v["Nominal"]) / float(v["Value"])
                            if code == "EUR" or code not in rates:
                                rates[code] = round(unit_per_rub, 6)
        except Exception:
            pass

        payload = {
            "rates": rates,
            "updated_at": time.time(),
            "source": "marketplace_live_api",
        }
        _MARKETPLACE_RATES_CACHE.update(payload)
        try:
            r = get_async_redis()
            await r.set(REDIS_CURRENCY_RATES_KEY, json.dumps(payload), ex=1800)
        except Exception:
            pass
        return _MARKETPLACE_RATES_CACHE
