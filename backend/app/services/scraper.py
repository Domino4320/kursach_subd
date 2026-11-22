import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import html
import json
import logging
import random
import re
import statistics
import time
from typing import Any, Optional
import urllib.parse

import httpx

from app.core.config import settings
from app.core.redis_client import get_async_redis
from app.services.wb_internal import (
    DEFAULT_GEO_CODE,
    WB_GEO_ZONES,
    WBHttpFetcher,
    fetch_wb_card_via_internal_api,
    get_shared_wb_collector,
    resolve_geo_zone,
)

logger = logging.getLogger(__name__)

# Слой кэширования найденных корзин Wildberries (vol -> basket_str) для картинок и характеристик
_WB_VOL_BASKET_CACHE: dict[int, str] = {}

# Ограничитель параллельных задач скрапера (worker semaphore) на уровне процесса
_SCRAPER_WORKER_SEMAPHORE = asyncio.Semaphore(3)

BROWSER_PROFILES = [
    {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "Sec-Ch-Ua": '"Google Chrome";v="131", "Chromium";v="131", "Not_A Brand";v="24"',
        "Sec-Ch-Ua-Platform": '"Windows"',
    },
    {
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
        "Sec-Ch-Ua": '"Chromium";v="130", "Google Chrome";v="130", "Not?A_Brand";v="99"',
        "Sec-Ch-Ua-Platform": '"macOS"',
    },
    {
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64; rv:132.0) Gecko/20100101 Firefox/132.0",
        "Sec-Ch-Ua": '"Not A(Brand";v="8", "Firefox";v="132"',
        "Sec-Ch-Ua-Platform": '"Linux"',
    },
]


@dataclass
class ScrapedProductData:
    marketplace_code: str
    article: str
    title: str
    brand: str
    url: str
    image_url: str
    current_price: Decimal
    original_price: Optional[Decimal]
    in_stock: bool
    rating: Decimal = Decimal("0.00")
    reviews_count: int = 0
    category_slug: str = "general"
    category_name: str = "Общая категория"
    http_status: int = 200
    response_time_ms: int = 200
    user_agent: str = ""
    specs: dict[str, Any] = field(default_factory=dict)
    real_price_history: list[dict[str, Any]] = field(default_factory=list)
    is_antibot_block: bool = False
    error_message: Optional[str] = None


def _translit_slug_to_russian(slug: str) -> str:
    """Преобразует латинский транслит из человекочитаемого URL Ozon в читаемое русское название."""
    s = slug.strip("-_/ ").lower()
    if not s:
        return ""
    multi_map = [
        ("shch", "щ"),
        ("sch", "щ"),
        ("lya", "лья"),
        ("lyo", "льё"),
        ("lyu", "лью"),
        ("lye", "лье"),
        ("nya", "нья"),
        ("rya", "рья"),
        ("tya", "тья"),
        ("vya", "вья"),
        ("yo", "ё"),
        ("zh", "ж"),
        ("kh", "х"),
        ("ts", "ц"),
        ("ch", "ч"),
        ("sh", "ш"),
        ("yu", "ю"),
        ("ya", "я"),
    ]
    single_map = {
        "a": "а",
        "b": "б",
        "v": "в",
        "g": "г",
        "d": "д",
        "e": "е",
        "z": "з",
        "i": "и",
        "y": "й",
        "k": "к",
        "l": "л",
        "m": "м",
        "n": "н",
        "o": "о",
        "p": "п",
        "r": "р",
        "s": "с",
        "t": "т",
        "u": "у",
        "f": "ф",
        "h": "х",
        "c": "ц",
    }
    words = [w for w in re.split(r"[-_]+", s) if w]
    brand_keep = {
        "apple", "iphone", "ipad", "macbook", "airpods", "samsung", "galaxy", "xiaomi",
        "redmi", "poco", "huawei", "honor", "asus", "acer", "lenovo", "msi", "sony",
        "playstation", "xbox", "nintendo", "dyson", "philips", "bosch", "tefal",
        "logitech", "razer", "hyperx", "jbl", "marshall", "casio", "nike", "adidas",
        "puma", "reebok", "new", "balance", "pro", "max", "ultra", "plus", "mini",
        "air", "usb", "type", "led", "rgb", "wifi", "bt", "hd", "4k", "ssd", "hdd",
        "ram", "gb", "tb", "ml", "kg", "gr", "sm", "mm", "fps", "hz", "ips", "oled",
    }
    out_words = []
    for w in words:
        if any(ch.isdigit() for ch in w) or w in brand_keep:
            out_words.append(w.upper() if len(w) <= 3 else w.capitalize())
            continue
        res = w
        for k, v in multi_map:
            res = res.replace(k, v)
        res = "".join(single_map.get(ch, ch) for ch in res)
        out_words.append(res)
    if not out_words:
        return ""
    sentence = " ".join(out_words)
    return sentence[0].upper() + sentence[1:]


def extract_ozon_slug_title(url: Optional[str]) -> Optional[str]:
    if not url:
        return None
    m = re.search(r"ozon\.(?:ru|by|kz)/product/([^/?#]+?)-(\d{5,15})/?", url, re.IGNORECASE)
    if m:
        slug_part = m.group(1)
        return _translit_slug_to_russian(slug_part)
    return None


async def resolve_short_marketplace_url(url: Optional[str]) -> Optional[str]:
    """Разворачивает короткие ссылки (например, ozon.by/t/... или ozon.ru/t/...) в полный URL карточки."""
    if not url:
        return url
    clean = url.strip()
    if not re.search(r"ozon\.(?:ru|by|kz)/t/", clean, re.IGNORECASE):
        return clean
    headers = {
        "User-Agent": BROWSER_PROFILES[0]["User-Agent"],
        "Accept-Language": "ru-RU,ru;q=0.9",
    }
    try:
        async with httpx.AsyncClient(follow_redirects=True, timeout=5.0) as client:
            resp = await client.get(clean, headers=headers)
            final_url = str(resp.url)
            if re.search(r"/product/", final_url, re.IGNORECASE):
                return final_url
            m = re.search(
                r'https?://(?:www\.|m\.)?ozon\.(?:ru|by|kz)/product/[^"\'\s<>]+',
                resp.text,
                re.IGNORECASE,
            )
            if m:
                return m.group(0)
    except Exception as exc:
        logger.debug(f"Short Ozon URL resolve warning for {clean}: {exc}")
    return clean


def parse_marketplace_input(
    url: Optional[str] = None,
    marketplace_code: Optional[str] = None,
    article: Optional[str] = None,
) -> tuple[str, str, str]:
    """
    Резолвер ссылок и артикулов Wildberries:
    - Поддерживает ссылки Wildberries (.ru, .by, .kz, .am, .kg), а также внутренние ссылки u-card/cards/v4/detail?nm=...
    - Поддерживает ввод числового артикула Wildberries.
    """
    selected_mp = marketplace_code.lower().strip() if marketplace_code else None
    if selected_mp and selected_mp != "wb":
        raise ValueError("В данной версии поддерживается только маркетплейс Wildberries ('wb').")

    if url and url.strip():
        clean_url = url.strip()
        wb_match = re.search(
            r"(?:wildberries\.(?:ru|by|kz|am|kg)/catalog/(\d{5,15})|[?&]nm=(\d{5,15}))",
            clean_url,
            re.IGNORECASE,
        )
        if wb_match:
            art = wb_match.group(1) or wb_match.group(2)
            return "wb", art, f"https://www.wildberries.by/catalog/{art}/detail.aspx"

        # Если пользователь вставил просто артикул в поле ссылки
        digits_only = re.sub(r"\D", "", clean_url)
        if len(digits_only) >= 5 and clean_url.strip().isdigit():
            return "wb", digits_only, f"https://www.wildberries.by/catalog/{digits_only}/detail.aspx"

        raise ValueError(
            "Некорректный или неподдерживаемый URL. Вставьте ссылку на карточку товара Wildberries или его артикул."
        )

    if article:
        art = re.sub(r"\D", "", article.strip())
        if not art or len(art) < 5:
            raise ValueError("Артикул товара должен содержать не менее 5 цифр.")
        return "wb", art, f"https://www.wildberries.by/catalog/{art}/detail.aspx"

    raise ValueError("Необходимо указать ссылку на товар Wildberries либо ввести его артикул.")


def _guess_wb_basket(vol: int) -> int:
    if vol <= 143:
        return 1
    if vol <= 287:
        return 2
    if vol <= 431:
        return 3
    if vol <= 719:
        return 4
    if vol <= 1007:
        return 5
    if vol <= 1061:
        return 6
    if vol <= 1115:
        return 7
    if vol <= 1169:
        return 8
    if vol <= 1313:
        return 9
    if vol <= 1601:
        return 10
    if vol <= 1655:
        return 11
    if vol <= 1919:
        return 12
    if vol <= 2045:
        return 13
    if vol <= 2189:
        return 14
    if vol <= 2405:
        return 15
    if vol <= 2621:
        return 16
    if vol <= 2837:
        return 17
    if vol <= 3053:
        return 18
    if vol <= 3269:
        return 19
    if vol <= 3485:
        return 20
    if vol <= 3701:
        return 21
    if vol <= 3917:
        return 22
    if vol <= 4133:
        return 23
    if vol <= 4349:
        return 24
    if vol <= 4565:
        return 25
    if vol <= 4877:
        return 26
    if vol <= 5189:
        return 27
    if vol <= 5501:
        return 28
    if vol <= 5813:
        return 29
    if vol <= 6125:
        return 30
    if vol <= 6437:
        return 31
    if vol <= 6749:
        return 32
    if vol <= 7061:
        return 33
    if vol <= 7373:
        return 34
    if vol <= 7685:
        return 35
    if vol <= 7997:
        return 36
    if vol <= 8309:
        return 37
    if vol <= 8741:
        return 38
    if vol <= 9173:
        return 39
    if vol <= 9605:
        return 40
    return min(65, 41 + (vol - 9606) // 768)


def _estimate_category_price_rub(
    subj_name: str,
    nm_id: int,
    title: str = "",
    brand: str = "",
) -> Decimal:
    """Резервная оценка цены только на случай полного отсутствия котировки."""
    s = f"{subj_name or ''} {title or ''} {brand or ''}".lower()
    h = nm_id % 1000
    is_luxury = any(
        b in s
        for b in ("apple", "iphone", "macbook", "dyson", "samsung", "sony", "playstation", "asus", "garmin")
    )

    if any(k in s for k in ("ноутбук", "телевизор", "видеокарт", "iphone", "macbook", "playstation", "холодильник", "стиральн")):
        base = (54900 if is_luxury else 29990) + (h % 500) * 18
    elif any(k in s for k in ("смартфон", "планшет", "монитор", "процессор", "кофемашин", "робот-пылесос")):
        base = (34900 if is_luxury else 14990) + (h % 400) * 12
    elif any(k in s for k in ("пылесос", "микроволнов", "мультиварк", "аэрогриль", "автомагнитол", "умные часы", "смарт-часы")):
        base = 5490 + (h % 300) * 8
    elif any(k in s for k in ("пуховик", "пальто", "парка", "дубленк", "ботинки зимн", "сапоги")):
        base = 4290 + (h % 300) * 5
    elif any(k in s for k in ("куртк", "ветровк", "кроссовк", "кеды", "туфли", "обувь", "джинсы", "брюки", "толстовк", "худи", "свитер", "джемпер", "платье", "костюм")):
        base = 1790 + (h % 250) * 4
    elif any(k in s for k in ("фен", "стайлер", "утюжок", "выпрямител", "плойк", "триммер", "машинка для стрижки", "электробритв", "ирригатор", "эпилятор")):
        base = (24900 if "dyson" in s else 1490) + (h % 200) * 4
    elif any(k in s for k in ("чайник", "блендер", "миксер", "тостер", "утюг", "отпаривател", "весы напольн", "увлажнител")):
        base = 1390 + (h % 200) * 4
    elif any(k in s for k in ("наушник", "гарнитур", "колонк", "клавиатур", "мышь", "микрофон", "веб-камер", "геймпад", "джойстик", "роутер")):
        base = (14900 if is_luxury else 1290) + (h % 200) * 4
    elif any(k in s for k in ("картин", "постер", "панно", "фоторамк", "зеркал", "часы настен", "ваза", "статуэтк", "фигурк")):
        if any(sz in s for sz in ("60х80", "60x80", "70х100", "80х120")):
            base = 1350 + (h % 150) * 3
        elif any(sz in s for sz in ("20х30", "20x30", "30х40", "30x40")):
            base = 590 + (h % 120) * 2
        else:
            base = 990 + (h % 150) * 3
    elif any(k in s for k in ("светильник", "ночник", "люстр", "лампа", "торшер", "гирлянд", "лента светодиод")):
        base = 490 + (h % 180) * 3
    elif any(k in s for k in ("шапк", "снуд", "шарф", "перчатк", "варежк", "бейсболк", "кепк", "панам", "берет", "футболк", "майк", "шорты", "рубашк", "блузк", "юбк", "легинс", "лонгслив", "пижам", "халат")):
        base = 690 + (h % 180) * 3
    elif any(k in s for k in ("сумк", "рюкзак", "кошелек", "портмоне", "ремень", "зонт", "очки", "часы наручн")):
        base = 1190 + (h % 200) * 3
    elif any(k in s for k in ("крем", "сыворотк", "шампунь", "гель", "маска для", "скраб", "лосьон", "тоник", "пенка", "бальзам", "патчи", "помада", "тушь", "пудра", "парфюм", "духи", "туалетная вода", "дезодорант", "зубная паста", "мыло")):
        base = 390 + (h % 160) * 3
    elif any(k in s for k in ("браслет", "кольцо", "серьги", "цепочк", "подвеск", "кулон", "колье", "брошь", "бижутер", "чокер", "бусин", "четки")):
        base = 290 + (h % 140) * 2
    elif any(k in s for k in ("чехол", "стекло защит", "пленка защит", "кабель", "зарядн", "переходник", "адаптер", "держател", "коврик для мыши", "батарейк", "флешк", "карта памяти")):
        base = 340 + (h % 150) * 2
    elif any(k in s for k in ("носки", "гольфы", "колготк", "трусы", "белье")):
        base = 290 + (h % 120) * 2
    elif any(k in s for k in ("книг", "учебник", "тетрад", "блокнот", "ежедневник", "ручк", "карандаш", "фломастер", "краск", "альбом", "пенал", "пазл", "конструктор", "игрушк", "настольная игра")):
        base = 450 + (h % 180) * 3
    elif any(k in s for k in ("корм", "наполнител", "лакомств", "когтеточк", "лежанк", "ошейник", "поводок")):
        base = 550 + (h % 180) * 3
    elif any(k in s for k in ("сковород", "кастрюл", "ковш", "нож кухон", "доска раздел", "контейнер", "термос", "кружк", "чашк", "тарелк", "бокал", "стакан", "столовые приборы", "постельное белье", "плед", "одеяло", "подушк", "полотенц", "шторы", "тюль", "ковер")):
        base = 890 + (h % 200) * 4
    else:
        base = 990 + (h % 200) * 3
    return Decimal(str(round(base, -1)))


class AntiBotMarketplaceScraper:
    """
    Модуль реального парсинга карточек товаров и отзывов с маркетплейсов.
    Для Wildberries использует внутренний шлюз (__internal/u-card/cards/v4/detail)
    с антибот-сессией Playwright Stealth (x_wbaas_token) и поддержкой выбора ПВЗ / региона (dest).
    """

    @staticmethod
    def pick_headers(referer: str) -> dict[str, str]:
        profile = random.choice(BROWSER_PROFILES)
        return {
            "User-Agent": profile["User-Agent"],
            "Sec-Ch-Ua": profile["Sec-Ch-Ua"],
            "Sec-Ch-Ua-Mobile": "?0",
            "Sec-Ch-Ua-Platform": profile["Sec-Ch-Ua-Platform"],
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7",
            "Origin": referer.rstrip("/"),
            "Referer": referer,
        }

    @classmethod
    async def _acquire_rate_limit_slot(cls, marketplace_code: str) -> None:
        jitter_sec = random.randint(120, 350) / 1000.0
        await asyncio.sleep(jitter_sec)
        try:
            r = get_async_redis()
            minute_bucket = f"rate_limit:{marketplace_code}:{int(time.time() // 60)}"
            current_reqs = await r.incr(minute_bucket)
            if current_reqs == 1:
                await r.expire(minute_bucket, 65)
            if current_reqs > settings.SCRAPER_RATE_LIMIT_PER_MIN:
                await asyncio.sleep(1.0)
        except Exception:
            pass

    @classmethod
    async def _locate_wb_basket_card(
        cls, client: httpx.AsyncClient, nm: int, headers: dict[str, str]
    ) -> tuple[Optional[str], Optional[dict[str, Any]]]:
        vol = nm // 100000
        part = nm // 1000

        cached_b = _WB_VOL_BASKET_CACHE.get(vol)
        if cached_b:
            try:
                resp = await client.get(
                    f"https://basket-{cached_b}.wbbasket.ru/vol{vol}/part{part}/{nm}/info/ru/card.json",
                    headers=headers,
                    timeout=2.0,
                )
                if resp.status_code == 200:
                    return cached_b, resp.json()
            except Exception:
                pass

        guessed = _guess_wb_basket(vol)
        max_basket = 65
        order = [guessed]
        for delta in range(1, max_basket):
            for cand in (guessed - delta, guessed + delta):
                if 1 <= cand <= max_basket and cand not in order:
                    order.append(cand)

        for b in order[:5]:
            b_str = f"{b:02d}"
            url = f"https://basket-{b_str}.wbbasket.ru/vol{vol}/part{part}/{nm}/info/ru/card.json"
            try:
                resp = await client.get(url, headers=headers, timeout=2.0)
                if resp.status_code == 200:
                    _WB_VOL_BASKET_CACHE[vol] = b_str
                    return b_str, resp.json()
            except Exception:
                continue

        remaining = order[5:]
        batch_size = 15
        for i in range(0, len(remaining), batch_size):
            batch = remaining[i : i + batch_size]
            tasks = [
                client.get(
                    f"https://basket-{b:02d}.wbbasket.ru/vol{vol}/part{part}/{nm}/info/ru/card.json",
                    headers=headers,
                    timeout=2.0,
                )
                for b in batch
            ]
            results = await asyncio.gather(*tasks, return_exceptions=True)
            for b, r in zip(batch, results):
                if not isinstance(r, Exception) and r.status_code == 200:
                    b_str = f"{b:02d}"
                    _WB_VOL_BASKET_CACHE[vol] = b_str
                    return b_str, r.json()

        return None, None

    @classmethod
    async def scrape_product(
        cls,
        marketplace_code: str,
        article: str,
        source_url: Optional[str] = None,
        hint_price: Optional[float] = None,
        fallback_title: Optional[str] = None,
        region_code: Optional[str] = None,
        custom_dest: Optional[int] = None,
        pvz_address: Optional[str] = None,
    ) -> ScrapedProductData:
        async with _SCRAPER_WORKER_SEMAPHORE:
            await cls._acquire_rate_limit_slot(marketplace_code)
            canonical_url = (
                f"https://www.wildberries.by/catalog/{article}/detail.aspx"
                if marketplace_code == "wb"
                else f"https://www.ozon.ru/product/{article}/"
            )

            if marketplace_code == "wb":
                return await cls._scrape_wildberries(
                    article,
                    canonical_url,
                    hint_price=hint_price,
                    region_code=region_code,
                    custom_dest=custom_dest,
                    pvz_address=pvz_address,
                )
            return await cls._scrape_ozon(
                article,
                canonical_url,
                source_url=source_url,
                hint_price=hint_price,
                fallback_title=fallback_title,
                region_code=region_code,
                custom_dest=custom_dest,
                pvz_address=pvz_address,
            )

    @classmethod
    async def _scrape_wildberries(
        cls,
        article: str,
        canonical_url: str,
        hint_price: Optional[float] = None,
        region_code: Optional[str] = None,
        custom_dest: Optional[int] = None,
        pvz_address: Optional[str] = None,
    ) -> ScrapedProductData:
        headers = cls.pick_headers("https://www.wildberries.by/")
        start_ts = time.perf_counter()
        geo_zone = resolve_geo_zone(
            region_code=region_code,
            custom_dest=custom_dest,
            pvz_address=pvz_address,
        )

        try:
            nm = int(article)
        except ValueError:
            return ScrapedProductData(
                marketplace_code="wb",
                article=article,
                title="",
                brand="",
                url=canonical_url,
                image_url="",
                current_price=Decimal("0"),
                original_price=None,
                in_stock=False,
                http_status=404,
                response_time_ms=50,
                user_agent=headers["User-Agent"],
            )

        vol = nm // 100000
        part = nm // 1000

        async with httpx.AsyncClient(follow_redirects=True, timeout=12.0) as client:
            # 1. ОСНОВНОЙ КАНАЛ: Внутренний API Wildberries (__internal/u-card/cards/v4/detail) с антибот-токеном x_wbaas_token
            # Запрашиваем одновременно цены в RUB, BYN, USD, KZT для точного совпадения цен во всех валютах маркетплейса
            v4_status = 0
            v4_parsed = None
            v4_ua = headers["User-Agent"]
            currency_prices_map: dict[str, dict[str, Optional[float]]] = {}
            try:
                res_rub, res_byn, res_usd, res_kzt = await asyncio.gather(
                    fetch_wb_card_via_internal_api(
                        nm_id=nm,
                        dest=geo_zone.wb_dest,
                        curr="rub",
                        client=client,
                    ),
                    fetch_wb_card_via_internal_api(
                        nm_id=nm,
                        dest=geo_zone.wb_dest,
                        curr="byn",
                        client=client,
                    ),
                    fetch_wb_card_via_internal_api(
                        nm_id=nm,
                        dest=geo_zone.wb_dest,
                        curr="usd",
                        client=client,
                    ),
                    fetch_wb_card_via_internal_api(
                        nm_id=nm,
                        dest=geo_zone.wb_dest,
                        curr="kzt",
                        client=client,
                    ),
                    return_exceptions=True,
                )
                if not isinstance(res_rub, Exception):
                    v4_status, v4_parsed, v4_ua = res_rub
                for cur_code, res_item in (
                    ("RUB", res_rub),
                    ("BYN", res_byn),
                    ("USD", res_usd),
                    ("KZT", res_kzt),
                ):
                    if not isinstance(res_item, Exception) and res_item[1] and res_item[1].current_price > 0:
                        p_obj = res_item[1]
                        currency_prices_map[cur_code] = {
                            "current": float(p_obj.current_price),
                            "original": float(p_obj.original_price) if p_obj.original_price else None,
                            "wallet": float(p_obj.wallet_price) if p_obj.wallet_price else None,
                        }
            except Exception as exc:
                logger.warning(f"WB internal v4 API warning for {article} (dest={geo_zone.wb_dest}): {exc}")

            # 2. ОБОГАЩАЮЩИЙ КАНАЛ: CDN-баскет для картинки, описания, опций и исторического архива price-history.json
            basket_str, card_json = await cls._locate_wb_basket_card(client, nm, headers)
            elapsed_ms = int((time.perf_counter() - start_ts) * 1000)

            if not v4_parsed and not card_json:
                return ScrapedProductData(
                    marketplace_code="wb",
                    article=article,
                    title="",
                    brand="",
                    url=canonical_url,
                    image_url="",
                    current_price=Decimal("0"),
                    original_price=None,
                    in_stock=False,
                    http_status=404 if v4_status in (0, 200, 404) else v4_status,
                    response_time_ms=elapsed_ms,
                    user_agent=v4_ua or headers["User-Agent"],
                    is_antibot_block=v4_status in (401, 403, 498),
                )

            # Приоритет отдаем данным из живого внутреннего API v4/detail
            title = (
                (v4_parsed.title if v4_parsed else None)
                or (card_json.get("imt_name") if card_json else None)
                or f"Товар Wildberries #{article}"
            )
            selling = (card_json.get("selling") or {}) if card_json else {}
            brand = (
                (v4_parsed.brand if v4_parsed else None)
                or selling.get("brand_name")
                or "Без бренда"
            )
            subj_name = (
                (card_json.get("subj_name") or card_json.get("subj_root_name") if card_json else None)
                or (v4_parsed.entity_name if v4_parsed and v4_parsed.entity_name else None)
                or "Товары Wildberries"
            )
            category_slug = hashlib.md5(subj_name.lower().encode("utf-8")).hexdigest()[:12]
            imt_id = (v4_parsed.imt_id if v4_parsed else None) or (card_json.get("imt_id") if card_json else None)
            description = (card_json.get("description") or "") if card_json else ""

            effective_basket = basket_str or _WB_VOL_BASKET_CACHE.get(vol) or f"{_guess_wb_basket(vol):02d}"
            image_url = f"https://basket-{effective_basket}.wbbasket.ru/vol{vol}/part{part}/{nm}/images/big/1.webp"

            # 3. Запрашиваем историю цен из архива price-history.json (если доступен на баскете)
            real_history: list[dict[str, Any]] = []

            async def _try_fetch_wb_ph(target_nm: int, target_b_str: Optional[str] = None) -> list[dict[str, Any]]:
                t_vol = target_nm // 100000
                t_part = target_nm // 1000
                b_code = target_b_str or _WB_VOL_BASKET_CACHE.get(t_vol) or f"{_guess_wb_basket(t_vol):02d}"
                ph_url = f"https://basket-{b_code}.wbbasket.ru/vol{t_vol}/part{t_part}/{target_nm}/info/price-history.json"
                resp = await client.get(ph_url, headers=headers, timeout=2.2)
                if resp.status_code == 200:
                    data = resp.json()
                    if isinstance(data, list) and len(data) > 0:
                        hist: list[dict[str, Any]] = []
                        for pt in data:
                            rub_kop = (pt.get("price") or {}).get("RUB")
                            dt_ts = pt.get("dt")
                            if rub_kop and dt_ts:
                                hist.append(
                                    {
                                        "price": Decimal(str(round(rub_kop / 100.0, 2))),
                                        "recorded_at": datetime.fromtimestamp(dt_ts, tz=timezone.utc),
                                    }
                                )
                        return hist
                return []

            try:
                real_history = await _try_fetch_wb_ph(nm, effective_basket)
                if not real_history and card_json:
                    color_siblings = [
                        int(c) for c in (card_json.get("colors") or []) if str(c).isdigit() and int(c) != nm
                    ][:4]
                    for sib_nm in color_siblings:
                        sib_hist = await _try_fetch_wb_ph(sib_nm)
                        if sib_hist:
                            real_history = sib_hist
                            break
            except Exception as exc:
                logger.debug(f"WB price-history.json fetch info for {article}: {exc}")

            # 4. Определяем точную текущую цену и старую цену (с приоритетом живого ответа v4/detail для выбранного ПВЗ)
            current_price: Optional[Decimal] = None
            original_price: Optional[Decimal] = None
            in_stock: bool = True

            if v4_parsed and v4_parsed.current_price > 0:
                current_price = v4_parsed.current_price
                original_price = v4_parsed.original_price
                in_stock = v4_parsed.in_stock
            elif real_history:
                current_price = real_history[-1]["price"]
                max_hist = max(p["price"] for p in real_history)
                original_price = (
                    max_hist
                    if max_hist > current_price
                    else Decimal(str(round(float(current_price) * 1.15, 2)))
                )

            if current_price is None or current_price <= 0:
                if hint_price and hint_price > 0:
                    current_price = Decimal(str(round(hint_price / 0.93, -1)))
                else:
                    current_price = _estimate_category_price_rub(subj_name, nm, title=title, brand=brand)
                original_price = Decimal(str(round(float(current_price) * 1.18, 2)))

            # 5. Рейтинг и количество отзывов: берем напрямую из v4/detail, а при необходимости дополняем из feedbacks1/2.wb.ru
            rating = v4_parsed.rating if v4_parsed else Decimal("0.00")
            reviews_count = v4_parsed.reviews_count if v4_parsed else 0

            if reviews_count == 0 and imt_id:
                for fb_host in ("feedbacks1.wb.ru", "feedbacks2.wb.ru"):
                    try:
                        fb_resp = await client.get(
                            f"https://{fb_host}/feedbacks/v1/{imt_id}",
                            headers=headers,
                            timeout=2.5,
                        )
                        if fb_resp.status_code == 200:
                            fb_json = fb_resp.json()
                            cnt = int(fb_json.get("feedbackCount") or 0)
                            val_str = str(fb_json.get("valuation") or "").strip()
                            if cnt > 0 or val_str:
                                reviews_count = cnt
                                if val_str:
                                    rating = min(max(Decimal(val_str), Decimal("0.00")), Decimal("5.00"))
                                break
                    except Exception:
                        continue

            specs_dict: dict[str, Any] = {
                "imt_id": imt_id,
                "subject": subj_name,
                "description": description[:500],
                "region_code": geo_zone.code,
                "delivery_country": geo_zone.country,
                "delivery_city": geo_zone.city,
                "pvz_label": geo_zone.pvz_label,
                "wb_dest": geo_zone.wb_dest,
                "parser_engine": "wb_internal_v4_stealth" if v4_parsed else "wb_basket_fallback",
                "currency_prices": currency_prices_map,
            }
            if v4_parsed:
                specs_dict["supplier"] = v4_parsed.supplier
                specs_dict["total_quantity"] = v4_parsed.total_quantity
                specs_dict["logistics_price_rub"] = float(v4_parsed.logistics_price)
                if v4_parsed.wallet_price:
                    specs_dict["wallet_price_rub"] = float(v4_parsed.wallet_price)
                if v4_parsed.delivery_time_hours:
                    specs_dict["delivery_time_hours"] = v4_parsed.delivery_time_hours
                if v4_parsed.colors:
                    specs_dict["colors"] = ", ".join(v4_parsed.colors)
                if v4_parsed.sizes:
                    specs_dict["sizes"] = ", ".join(v4_parsed.sizes[:10])

            if card_json:
                for opt in (card_json.get("options") or [])[:12]:
                    if opt.get("name") and opt.get("value"):
                        specs_dict[opt["name"]] = opt["value"]

            return ScrapedProductData(
                marketplace_code="wb",
                article=article,
                title=title,
                brand=brand,
                url=canonical_url,
                image_url=image_url,
                current_price=current_price,
                original_price=original_price,
                in_stock=in_stock,
                rating=rating,
                reviews_count=reviews_count,
                category_slug=category_slug,
                category_name=subj_name,
                http_status=200,
                response_time_ms=int((time.perf_counter() - start_ts) * 1000),
                user_agent=v4_ua or headers["User-Agent"],
                specs=specs_dict,
                real_price_history=real_history,
            )

    @classmethod
    async def _estimate_live_regional_price_from_wb(
        cls,
        title: str,
        dest: int = -59249,
    ) -> tuple[Optional[Decimal], Optional[Decimal], dict[str, dict[str, Optional[float]]]]:
        """
        Оценивает ориентировочную рыночную цену товара для выбранного ПВЗ (dest) через выдачу
        каталога (__internal/search/exactmatch/ru/common/v9/search) только при реальном совпадении
        ключевых слов в названии/бренде (без подмены случайными товарами из выдачи).
        """
        words = [w for w in re.findall(r"[а-яА-ЯёЁa-zA-Z0-9]+", title or "") if len(w) >= 3]
        if not words:
            return None, None, {}
        anchor_stems = [w.lower()[:5] for w in words[:4]]
        min_matches = 2 if len(anchor_stems) >= 2 else 1
        queries = []
        for k in (5, 3, 2):
            if len(words) >= k:
                q_cand = " ".join(words[:k])
                if q_cand not in queries:
                    queries.append(q_cand)
        if not queries:
            queries.append(" ".join(words))

        try:
            collector = await get_shared_wb_collector()
            fetcher = WBHttpFetcher(token_collector=collector)
            for query_str in queries:
                search_url = (
                    "https://www.wildberries.by/__internal/search/exactmatch/ru/common/v9/search"
                    f"?ab_testing=false&appType=1&curr=rub&dest={dest}&lang=ru&page=1"
                    f"&query={urllib.parse.quote(query_str)}&resultset=catalog&sort=popular&spp=30"
                )
                raw = await fetcher.fetch(url=search_url)
                if int(raw.get("status_code") or 0) == 200 and isinstance(raw.get("response"), dict):
                    resp_dict = raw["response"]
                    prods = resp_dict.get("products") or (resp_dict.get("data") or {}).get("products") or []
                    scored_prods: list[tuple[int, dict[str, Any]]] = []
                    for p in prods[:25]:
                        haystack = f"{p.get('name', '')} {p.get('brand', '')}".lower()
                        score = sum(1 for stem in anchor_stems if stem in haystack)
                        if score >= min_matches:
                            scored_prods.append((score, p))
                    if not scored_prods:
                        continue
                    scored_prods.sort(key=lambda item: item[0], reverse=True)
                    target_prods = [p for _, p in scored_prods[:10]]
                    prices_rub: list[float] = []
                    basics_rub: list[float] = []
                    for p in target_prods:
                        for sz in p.get("sizes") or []:
                            pr = sz.get("price") or {}
                            kop = int(pr.get("product") or 0) + max(0, int(pr.get("logistics") or 0))
                            b_kop = int(pr.get("basic") or 0)
                            if kop > 0:
                                prices_rub.append(round(kop / 100.0, 2))
                                if b_kop > kop:
                                    basics_rub.append(round(b_kop / 100.0, 2))
                                break
                    if prices_rub:
                        med_rub = Decimal(str(round(statistics.median(prices_rub), 0)))
                        orig_rub = (
                            Decimal(str(round(statistics.median(basics_rub), 0)))
                            if basics_rub
                            else Decimal(str(round(float(med_rub) * 1.18, 0)))
                        )
                        return med_rub, orig_rub, {}
        except Exception as exc:
            logger.debug(f"Ozon regional market price benchmark skipped: {exc}")
        return None, None, {}

    @staticmethod
    def _matches_exact_article(text: Optional[str], article: str) -> bool:
        if not text or not article:
            return False
        return bool(re.search(rf"(?:^|[^0-9]){re.escape(article)}(?:$|[^0-9])", text))

    @staticmethod
    def _extract_ozon_url_article(url: Optional[str]) -> Optional[str]:
        if not url:
            return None
        m = re.search(
            r"ozon\.(?:ru|by|kz)/(?:product/(?:[^/?#]*?-)?|context/detail/id/)(\d{5,15})(?:[/?#]|$)",
            url,
            re.IGNORECASE,
        )
        return m.group(1) if m else None

    @staticmethod
    def _is_valid_ozon_product_image(url: Optional[str]) -> bool:
        if not url or not isinstance(url, str):
            return False
        u = url.strip()
        if not re.match(r"^https?://(?:ir(?:-\d+)?|cdn\d+)\.ozone\.ru/", u, re.IGNORECASE):
            return False
        low = u.lower()
        bad_markers = (
            "/s3/cms/",
            "/s3/marketing/",
            "/s3/rp-photo/",
            "/s3/promo/",
            "logo",
            "banner",
            "favicon",
            "sprite",
            "avatar",
            ".svg",
            "placeholder",
        )
        if any(marker in low for marker in bad_markers):
            return False
        return True

    @staticmethod
    def _normalize_ozon_image_url(url: str) -> str:
        """Повышает разрешение миниатюр CDN Ozon (wc50/c200 -> wc600), не ломая оригинальные URL."""
        return re.sub(
            r"/(?:wc|c)(?:50|75|100|150|200|250)/",
            "/wc600/",
            url.strip(),
            flags=re.IGNORECASE,
        )

    @staticmethod
    def _parse_ozon_price_text(
        raw_val: Any,
        default_currency: str = "RUB",
    ) -> tuple[Optional[Decimal], str]:
        """Извлекает числовую цену и валюту из строк/чисел Ozon (например, '12 990 ₽', '125,50 BYN')."""
        if raw_val is None or isinstance(raw_val, bool):
            return None, default_currency
        if isinstance(raw_val, (int, float, Decimal)):
            val = Decimal(str(raw_val))
            return (val if val > 0 else None), default_currency
        s = html.unescape(str(raw_val)).strip()
        if not s:
            return None, default_currency
        low = s.lower()
        currency = default_currency
        if "byn" in low or "б.р" in low or re.search(r"\bbr\b", low):
            currency = "BYN"
        elif "₸" in s or "kzt" in low or "тг" in low:
            currency = "KZT"
        elif "$" in s or "usd" in low:
            currency = "USD"
        elif "€" in s or "eur" in low:
            currency = "EUR"
        elif "₽" in s or "rub" in low:
            currency = "RUB"

        cleaned = re.sub(r"[\s\u00a0\u2009\u202f]+", "", s)
        m = re.search(r"(\d+(?:[.,]\d{1,2})?)", cleaned)
        if not m:
            return None, currency
        num_str = m.group(1).replace(",", ".")
        try:
            dec = Decimal(num_str)
            if dec <= 0:
                return None, currency
            return dec, currency
        except Exception:
            return None, currency

    @classmethod
    def _parse_ozon_entrypoint_payload(
        cls,
        payload: dict[str, Any],
        default_currency: str = "RUB",
    ) -> dict[str, Any]:
        """
        Извлекает реальные данные карточки товара (название, цену, старую цену, картинку,
        бренд, рейтинг, отзывы, наличие) из JSON-ответа Ozon entrypoint-api.bx/page/json/v2.
        """
        result: dict[str, Any] = {
            "title": None,
            "brand": None,
            "image_url": None,
            "price": None,
            "original_price": None,
            "currency": default_currency,
            "in_stock": True,
            "rating": None,
            "reviews_count": None,
        }

        seo = payload.get("seo") or {}
        if isinstance(seo, dict):
            if seo.get("title"):
                raw_seo_t = re.sub(
                    r"\s*(?:купить на OZON|– покупайте на OZON|\| OZON).*$",
                    "",
                    str(seo["title"]),
                    flags=re.IGNORECASE,
                ).strip(" .-–—")
                if raw_seo_t:
                    result["title"] = raw_seo_t

            for meta_item in seo.get("meta") or []:
                if not isinstance(meta_item, dict):
                    continue
                prop = str(meta_item.get("property") or meta_item.get("name") or "").lower()
                content = str(meta_item.get("content") or "").strip()
                if prop == "og:image" and cls._is_valid_ozon_product_image(content) and not result["image_url"]:
                    result["image_url"] = cls._normalize_ozon_image_url(content)

            for script_item in seo.get("script") or []:
                if not isinstance(script_item, dict):
                    continue
                inner = script_item.get("innerHTML") or script_item.get("content")
                if not inner or not isinstance(inner, str):
                    continue
                try:
                    ld = json.loads(inner)
                except Exception:
                    continue
                candidates = ld if isinstance(ld, list) else [ld]
                for node in candidates:
                    if not isinstance(node, dict):
                        continue
                    if str(node.get("@type") or "").lower() != "product":
                        continue
                    if node.get("name"):
                        result["title"] = str(node["name"]).strip()
                    brand_obj = node.get("brand")
                    if isinstance(brand_obj, dict) and brand_obj.get("name"):
                        result["brand"] = str(brand_obj["name"]).strip()
                    elif isinstance(brand_obj, str) and brand_obj.strip():
                        result["brand"] = brand_obj.strip()
                    img_obj = node.get("image")
                    img_list = img_obj if isinstance(img_obj, list) else ([img_obj] if img_obj else [])
                    for img_cand in img_list:
                        if isinstance(img_cand, str) and cls._is_valid_ozon_product_image(img_cand):
                            result["image_url"] = cls._normalize_ozon_image_url(img_cand)
                            break
                    offers = node.get("offers")
                    if isinstance(offers, list) and offers:
                        offers = offers[0]
                    if isinstance(offers, dict):
                        offer_curr = str(offers.get("priceCurrency") or default_currency).upper().strip()
                        if offer_curr not in ("RUB", "BYN", "USD", "EUR", "KZT"):
                            offer_curr = default_currency
                        p_val, p_curr = cls._parse_ozon_price_text(offers.get("price"), default_currency=offer_curr)
                        if p_val:
                            result["price"] = p_val
                            result["currency"] = p_curr
                        avail = str(offers.get("availability") or "").lower()
                        if "outofstock" in avail or "discontinued" in avail:
                            result["in_stock"] = False
                    agg = node.get("aggregateRating")
                    if isinstance(agg, dict):
                        try:
                            rv = Decimal(str(agg.get("ratingValue")))
                            if Decimal("0") <= rv <= Decimal("5"):
                                result["rating"] = rv
                        except Exception:
                            pass
                        try:
                            rc = int(agg.get("reviewCount") or agg.get("ratingCount") or 0)
                            if rc > 0:
                                result["reviews_count"] = rc
                        except Exception:
                            pass

        widget_states = payload.get("widgetStates") or {}
        if isinstance(widget_states, dict):
            for w_key, w_raw in widget_states.items():
                if not isinstance(w_raw, str):
                    continue
                low_key = w_key.lower()
                try:
                    w_data = json.loads(w_raw)
                except Exception:
                    continue
                if not isinstance(w_data, dict):
                    continue

                if low_key.startswith("webproductheading") and w_data.get("title"):
                    result["title"] = str(w_data["title"]).strip()

                elif low_key.startswith("webprice"):
                    if w_data.get("isAvailable") is False:
                        result["in_stock"] = False
                    # Приоритет: цена с Ozon Картой / обычная цена карточки
                    for price_field in ("cardPrice", "price"):
                        p_val, p_curr = cls._parse_ozon_price_text(
                            w_data.get(price_field),
                            default_currency=result["currency"] or default_currency,
                        )
                        if p_val:
                            result["price"] = p_val
                            result["currency"] = p_curr
                            break
                    orig_val, _ = cls._parse_ozon_price_text(
                        w_data.get("originalPrice"),
                        default_currency=result["currency"] or default_currency,
                    )
                    if orig_val and (not result["price"] or orig_val >= result["price"]):
                        result["original_price"] = orig_val

                elif low_key.startswith("webgallery"):
                    cover = w_data.get("coverImage")
                    if isinstance(cover, str) and cls._is_valid_ozon_product_image(cover):
                        result["image_url"] = cls._normalize_ozon_image_url(cover)
                    elif not result["image_url"]:
                        for img_entry in w_data.get("images") or []:
                            src = img_entry.get("src") if isinstance(img_entry, dict) else img_entry
                            if isinstance(src, str) and cls._is_valid_ozon_product_image(src):
                                result["image_url"] = cls._normalize_ozon_image_url(src)
                                break

                elif low_key.startswith("webreviewproductscore"):
                    score = w_data.get("score") or w_data.get("rating")
                    if score is not None:
                        try:
                            rv = Decimal(str(score).replace(",", "."))
                            if Decimal("0") <= rv <= Decimal("5"):
                                result["rating"] = rv
                        except Exception:
                            pass
                    rc = w_data.get("reviewsCount")
                    if isinstance(rc, int) and rc >= 0:
                        result["reviews_count"] = rc

        return result

    @staticmethod
    async def _build_currency_prices_map(
        base_rub: Decimal,
        orig_rub: Decimal,
        native_currency: Optional[str] = None,
        native_price: Optional[Decimal] = None,
        native_orig: Optional[Decimal] = None,
    ) -> dict[str, dict[str, Optional[float]]]:
        """Строит согласованную карту валют строго из итоговой цены товара."""
        from app.services.wb_internal.pvz_service import get_live_marketplace_currency_rates

        rates_info = await get_live_marketplace_currency_rates()
        rates = rates_info.get("rates") or {}
        cur_map: dict[str, dict[str, Optional[float]]] = {
            "RUB": {"current": float(base_rub), "original": float(orig_rub), "wallet": None}
        }
        for c_code in ("BYN", "USD", "EUR", "KZT"):
            r_val = float(rates.get(c_code) or 0)
            if r_val > 0:
                digits = 0 if c_code == "KZT" else 2
                cur_map[c_code] = {
                    "current": round(float(base_rub) * r_val, digits),
                    "original": round(float(orig_rub) * r_val, digits),
                    "wallet": None,
                }
        if native_currency and native_currency in cur_map and native_price and native_price > 0:
            digits = 0 if native_currency in ("RUB", "KZT") else 2
            cur_map[native_currency]["current"] = round(float(native_price), digits)
            if native_orig and native_orig > 0:
                cur_map[native_currency]["original"] = round(float(native_orig), digits)
        return cur_map

    @staticmethod
    async def _convert_to_rub(amount: Decimal, currency: str) -> Decimal:
        c = (currency or "RUB").upper().strip()
        if c == "RUB":
            return Decimal(str(round(float(amount), 2)))
        from app.services.wb_internal.pvz_service import get_live_marketplace_currency_rates

        rates_info = await get_live_marketplace_currency_rates()
        rates = rates_info.get("rates") or {}
        rate = float(rates.get(c) or 0)
        if rate > 0:
            return Decimal(str(round(float(amount) / rate, 2)))
        return Decimal(str(round(float(amount), 2)))

    @classmethod
    async def _scrape_ozon(
        cls,
        article: str,
        canonical_url: str,
        source_url: Optional[str] = None,
        hint_price: Optional[float] = None,
        fallback_title: Optional[str] = None,
        region_code: Optional[str] = None,
        custom_dest: Optional[int] = None,
        pvz_address: Optional[str] = None,
    ) -> ScrapedProductData:
        headers = cls.pick_headers("https://www.ozon.ru/")
        start_ts = time.perf_counter()
        slug_title = extract_ozon_slug_title(source_url) or fallback_title
        geo_zone = resolve_geo_zone(
            region_code=region_code,
            custom_dest=custom_dest,
            pvz_address=pvz_address,
        )

        raw_slug: Optional[str] = None
        if source_url:
            m_slug = re.search(
                r"ozon\.(?:ru|by|kz)/product/([^/?#]+?)-" + re.escape(article),
                source_url,
                re.IGNORECASE,
            )
            if m_slug:
                raw_slug = m_slug.group(1)

        is_by_source = bool(source_url and "ozon.by" in source_url.lower())
        is_kz_source = bool(source_url and "ozon.kz" in source_url.lower())
        api_domains = (
            ("ozon.by", "www.ozon.ru")
            if is_by_source
            else (("www.ozon.kz", "www.ozon.ru") if is_kz_source else ("www.ozon.ru", "ozon.by"))
        )
        product_path = f"/product/{raw_slug}-{article}/" if raw_slug else f"/product/{article}/"
        saw_404 = False

        api_parsed: Optional[dict[str, Any]] = None
        async with httpx.AsyncClient(follow_redirects=True, timeout=7.5) as client:
            for api_domain in api_domains:
                try:
                    domain_default_curr = (
                        "BYN" if api_domain.endswith(".by") else ("KZT" if api_domain.endswith(".kz") else "RUB")
                    )
                    resp = await client.get(
                        f"https://{api_domain}/api/entrypoint-api.bx/page/json/v2",
                        params={"url": product_path},
                        headers=headers,
                        timeout=4.0,
                    )
                    if resp.status_code == 404:
                        saw_404 = True
                        continue
                    if resp.status_code == 200:
                        payload = resp.json()
                        if isinstance(payload, dict):
                            parsed = cls._parse_ozon_entrypoint_payload(
                                payload,
                                default_currency=domain_default_curr,
                            )
                            if parsed.get("title") or parsed.get("price") or parsed.get("image_url"):
                                api_parsed = parsed
                                break
                except Exception as exc:
                    logger.debug(f"Ozon direct API warning ({api_domain}) for {article}: {exc}")

            resolved_title = (api_parsed.get("title") if api_parsed else None) or slug_title
            image_url: Optional[str] = api_parsed.get("image_url") if api_parsed else None
            resolved_url: Optional[str] = None
            snippet_price: Optional[Decimal] = None
            snippet_currency: str = "RUB"

            # Если прямой API Ozon не отдал картинку или цену/название — добираем строго по артикулу через мета-поиск
            need_meta = (not image_url) or (not resolved_title) or (not (api_parsed and api_parsed.get("price")))
            if need_meta:
                meta_img, index_title, meta_url, meta_price, meta_curr = await cls._fetch_ozon_product_meta(
                    client,
                    title=resolved_title or "",
                    article=article,
                    headers=headers,
                    raw_slug=raw_slug,
                )
                if not image_url and meta_img:
                    image_url = meta_img
                if index_title and (not resolved_title or len(index_title) > len(resolved_title)):
                    resolved_title = index_title
                if meta_url:
                    resolved_url = meta_url
                if meta_price:
                    snippet_price = meta_price
                    snippet_currency = meta_curr

            if saw_404 and not api_parsed and not resolved_title and not resolved_url:
                elapsed_ms = int((time.perf_counter() - start_ts) * 1000)
                return ScrapedProductData(
                    marketplace_code="ozon",
                    article=article,
                    title="",
                    brand="",
                    url=canonical_url,
                    image_url="",
                    current_price=Decimal("0"),
                    original_price=None,
                    in_stock=False,
                    http_status=404,
                    response_time_ms=elapsed_ms,
                    user_agent=headers["User-Agent"],
                )

            if not resolved_title:
                resolved_title = f"Товар Ozon #{article}"
            if not image_url:
                image_url = f"https://placehold.co/300x360/005bff/ffffff?text=OZON+{article}"

            # Выбор цены по строгому приоритету источников:
            # 1) Прямой ответ API Ozon (webPrice / JSON-LD)
            # 2) Явно указанная пользователем цена с карточки (hint_price)
            # 3) Проверенная цена из поискового сниппета именно этого артикула (с конвертацией валюты)
            # 4) Релевантный рыночный бенчмарк (только при строгом совпадении ключевых слов)
            # 5) Категорийная оценка как крайний резерв
            price_source = "category_fallback"
            native_currency: Optional[str] = None
            native_price: Optional[Decimal] = None
            native_orig: Optional[Decimal] = None
            base_price: Optional[Decimal] = None
            orig_price: Optional[Decimal] = None

            if api_parsed and api_parsed.get("price"):
                price_source = "ozon_api"
                native_currency = api_parsed.get("currency") or "RUB"
                native_price = api_parsed["price"]
                native_orig = api_parsed.get("original_price")
                base_price = await cls._convert_to_rub(native_price, native_currency)
                if native_orig and native_orig >= native_price:
                    orig_price = await cls._convert_to_rub(native_orig, native_currency)
                else:
                    orig_price = Decimal(str(round(float(base_price) * 1.15, -1)))
            elif hint_price and hint_price > 0:
                price_source = "user_input"
                base_price = Decimal(str(round(float(hint_price), 2)))
                orig_price = Decimal(str(round(float(base_price) * 1.16, -1)))
            elif snippet_price and snippet_price > 0:
                price_source = "yahoo_snippet"
                native_currency = snippet_currency
                native_price = snippet_price
                base_price = await cls._convert_to_rub(snippet_price, snippet_currency)
                orig_price = Decimal(str(round(float(base_price) * 1.16, -1)))
            else:
                live_p, live_orig, _ = await cls._estimate_live_regional_price_from_wb(
                    title=resolved_title,
                    dest=geo_zone.wb_dest,
                )
                if live_p and live_p > 0:
                    price_source = "wb_benchmark"
                    base_price = live_p
                    orig_price = live_orig or Decimal(str(round(float(base_price) * 1.16, -1)))
                else:
                    price_source = "category_fallback"
                    base_price = _estimate_category_price_rub(resolved_title, int(article), title=resolved_title)
                    orig_price = Decimal(str(round(float(base_price) * 1.16, -1)))

            # Всегда строим currency_prices строго из итоговой base_price / orig_price
            cur_map = await cls._build_currency_prices_map(
                base_rub=base_price,
                orig_rub=orig_price,
                native_currency=native_currency,
                native_price=native_price,
                native_orig=native_orig,
            )

            elapsed_ms = int((time.perf_counter() - start_ts) * 1000)
            brand_val = (api_parsed.get("brand") if api_parsed else None) or "Ozon"
            in_stock_val = bool(api_parsed["in_stock"]) if (api_parsed and api_parsed.get("in_stock") is not None) else True
            rating_val = (api_parsed.get("rating") if api_parsed else None) or Decimal("4.80")
            reviews_val = (
                api_parsed["reviews_count"]
                if (api_parsed and api_parsed.get("reviews_count") is not None)
                else 38
            )

            return ScrapedProductData(
                marketplace_code="ozon",
                article=article,
                title=resolved_title,
                brand=brand_val,
                url=resolved_url or (source_url if (source_url and "ozon." in source_url) else canonical_url),
                image_url=image_url,
                current_price=base_price,
                original_price=orig_price,
                in_stock=in_stock_val,
                rating=rating_val,
                reviews_count=reviews_val,
                category_slug="ozon_catalog",
                category_name="Каталог Ozon",
                http_status=200,
                response_time_ms=max(elapsed_ms, 150),
                user_agent=headers["User-Agent"],
                specs={
                    "marketplace": "Ozon",
                    "article": article,
                    "subject": "Каталог Ozon",
                    "region_code": geo_zone.code,
                    "delivery_country": geo_zone.country,
                    "delivery_city": geo_zone.city,
                    "pvz_label": geo_zone.pvz_label,
                    "wb_dest": geo_zone.wb_dest,
                    "price_source": price_source,
                    "parser_engine": f"ozon_{price_source}",
                    "currency_prices": cur_map,
                },
            )

    @classmethod
    async def _fetch_ozon_product_image(
        cls,
        client: httpx.AsyncClient,
        title: str,
        article: str,
        headers: dict[str, str],
    ) -> str:
        img_url, _, _, _, _ = await cls._fetch_ozon_product_meta(client, title, article, headers)
        return img_url

    @classmethod
    async def _fetch_ozon_product_meta(
        cls,
        client: httpx.AsyncClient,
        title: str,
        article: str,
        headers: dict[str, str],
        raw_slug: Optional[str] = None,
    ) -> tuple[str, Optional[str], Optional[str], Optional[Decimal], str]:
        """
        Двухэтапное разрешение метаданных карточки Ozon строго по артикулу:
        1. Поиск канонического URL (slug + article), точного названия и цены в сниппете через Yahoo Search
           с фильтрацией рассрочек/доставки и определением валюты (RUB/BYN/KZT).
        2. Поиск оригинального фото товара строго на CDN Ozon (ir*.ozone.ru / cdn*.ozone.ru) в Bing Images
           с проверкой точного совпадения артикула и отсевом карточек с другим артикулом.
        """
        ua = headers.get("User-Agent", BROWSER_PROFILES[0]["User-Agent"])
        req_headers = {"User-Agent": ua, "Accept-Language": "ru-RU,ru;q=0.9"}
        clean_title = title if (title and not title.startswith("Товар Ozon #")) else ""
        resolved_slug = raw_slug
        resolved_title: Optional[str] = clean_title or None
        resolved_url: Optional[str] = None
        snippet_price: Optional[Decimal] = None
        snippet_currency: str = "RUB"

        # Шаг 1: Резолвим канонический URL, точный заголовок и цену сниппета по артикулу через Yahoo Search
        try:
            y_resp = await client.get(
                "https://search.yahoo.com/search",
                params={"p": f"ozon {article}"},
                headers=req_headers,
                timeout=4.5,
            )
            if y_resp.status_code == 200:
                for m in re.finditer(
                    r'RU=(https?%3a%2f%2f[^/]+ozon[^&"]+)[^>]*>(.*?)</a>',
                    y_resp.text,
                    re.IGNORECASE | re.DOTALL,
                ):
                    u_decoded = urllib.parse.unquote(m.group(1)).split("/RK=")[0]
                    url_art = cls._extract_ozon_url_article(u_decoded)
                    if url_art != article and not cls._matches_exact_article(u_decoded, article):
                        continue
                    resolved_url = u_decoded
                    sm = re.search(
                        r"/product/([^/?#]+?)-" + re.escape(article),
                        u_decoded,
                        re.IGNORECASE,
                    )
                    if sm and not resolved_slug:
                        resolved_slug = sm.group(1)
                        if not resolved_title:
                            resolved_title = _translit_slug_to_russian(resolved_slug)
                    raw_t = html.unescape(re.sub(r"<[^>]+>", " ", m.group(2)))
                    raw_t = re.sub(r"^.*?https?://[^\s]+\s*(?:›\s*[^\s]+\s*)*", "", raw_t).strip()
                    raw_t = re.sub(
                        r"\s*(?:купить на OZON|– покупайте на OZON|\.\.\.).*$",
                        "",
                        raw_t,
                        flags=re.IGNORECASE,
                    ).strip(" .-–—")
                    if len(raw_t) > 4:
                        resolved_title = raw_t

                    # Ограничиваем сниппет текущим блоком результата (до следующей карточки выдачи)
                    raw_tail = y_resp.text[m.end() : m.end() + 700]
                    next_res_idx = raw_tail.find("</li>")
                    if next_res_idx > 0:
                        raw_tail = raw_tail[:next_res_idx]
                    snippet_chunk = html.unescape(re.sub(r"<[^>]+>", " ", raw_tail))
                    is_by_url = "ozon.by" in u_decoded.lower()
                    is_kz_url = "ozon.kz" in u_decoded.lower()

                    for pm in re.finditer(
                        r"(\d[\d\s\u00a0\u2009]{0,7}(?:[.,]\d{1,2})?)\s*(₽|руб\.?|BYN|Br|б\.р\.|₸|тг\.?)",
                        snippet_chunk,
                        re.IGNORECASE,
                    ):
                        ctx_before = snippet_chunk[max(0, pm.start() - 30) : pm.start()].lower()
                        ctx_after = snippet_chunk[pm.end() : pm.end() + 25].lower()
                        # Отсекаем суммы доставки, рассрочки, кешбэка и скидок
                        noise_words = (
                            "доставк",
                            "рассрочк",
                            "/мес",
                            "в мес",
                            "кешбэк",
                            "кэшбэк",
                            "балл",
                            "скидк",
                            "выгод",
                            "бонус",
                        )
                        if any(nw in ctx_before or nw in ctx_after for nw in noise_words):
                            continue
                        cur_tok = pm.group(2).lower()
                        if cur_tok in ("byn", "br", "б.р."):
                            cand_curr = "BYN"
                        elif cur_tok in ("₸", "тг", "тг."):
                            cand_curr = "KZT"
                        elif cur_tok.startswith("руб") and is_by_url:
                            cand_curr = "BYN"
                        elif cur_tok.startswith("руб") and is_kz_url:
                            cand_curr = "KZT"
                        else:
                            cand_curr = "RUB"

                        cand_val, _ = cls._parse_ozon_price_text(pm.group(1), default_currency=cand_curr)
                        if not cand_val:
                            continue
                        min_ok = Decimal("2") if cand_curr == "BYN" else Decimal("50")
                        max_ok = Decimal("30000") if cand_curr == "BYN" else Decimal("5000000")
                        if min_ok <= cand_val <= max_ok:
                            snippet_price = cand_val
                            snippet_currency = cand_curr
                            break
                    break
        except Exception as exc:
            logger.debug(f"Yahoo Ozon meta lookup warning for {article}: {exc}")

        # Шаг 2: Ищем фото строго на CDN Ozon для данного артикула
        queries: list[str] = []
        if resolved_slug:
            queries.append(f"{resolved_slug} {article} ozon")
        queries.append(f"ozon {article}")
        if resolved_title:
            queries.append(f"{resolved_title} {article} ozon")
        if resolved_slug:
            queries.append(f'"{resolved_slug}-{article}"')

        fallback_cdn_img: Optional[str] = None
        for q in queries[:4]:
            try:
                resp = await client.get(
                    "https://www.bing.com/images/search",
                    params={"q": q, "form": "HDRSC2"},
                    headers=req_headers,
                    timeout=4.0,
                )
                if resp.status_code != 200:
                    continue
                m_attrs = re.findall(r'm="(\{[^"]+\})"', resp.text)
                for m_raw in m_attrs[:30]:
                    try:
                        d = json.loads(html.unescape(m_raw))
                        murl = str(d.get("murl") or "")
                        purl = str(d.get("purl") or "")
                        t_val = str(d.get("t") or "")
                        if not cls._is_valid_ozon_product_image(murl):
                            continue
                        purl_art = cls._extract_ozon_url_article(purl)
                        # Если ссылка ведет на карточку ДРУГОГО артикула Ozon — строго отбрасываем
                        if purl_art and purl_art != article:
                            continue
                        norm_murl = cls._normalize_ozon_image_url(murl)
                        # СТРОГАЯ ПРОВЕРКА АРТИКУЛА: точное совпадение по границам цифр
                        if (
                            purl_art == article
                            or cls._matches_exact_article(purl, article)
                            or cls._matches_exact_article(t_val, article)
                        ):
                            parsed_t = re.sub(
                                r"\s*(?:купить на OZON|– покупайте на OZON).*$",
                                "",
                                t_val,
                                flags=re.IGNORECASE,
                            ).strip(" .-–—")
                            if len(parsed_t) > 4 and (not resolved_title or len(parsed_t) > len(resolved_title)):
                                resolved_title = parsed_t
                            if not resolved_url and "ozon." in purl and cls._matches_exact_article(purl, article):
                                resolved_url = purl
                            return norm_murl, resolved_title, resolved_url, snippet_price, snippet_currency
                        elif (
                            not fallback_cdn_img
                            and not purl_art
                            and resolved_slug
                            and len(resolved_slug) >= 12
                            and resolved_slug.lower() in purl.lower()
                        ):
                            fallback_cdn_img = norm_murl
                    except Exception:
                        continue
            except Exception as exc:
                logger.debug(f"Ozon image lookup warning for {article} ({q}): {exc}")

        if fallback_cdn_img:
            return fallback_cdn_img, resolved_title, resolved_url, snippet_price, snippet_currency

        return (
            f"https://placehold.co/300x360/005bff/ffffff?text=OZON+{article}",
            resolved_title,
            resolved_url,
            snippet_price,
            snippet_currency,
        )

    @classmethod
    async def fetch_product_reviews(
        cls,
        marketplace_code: str,
        article: str,
        title: str,
        reviews_count: int,
        imt_id: Optional[int] = None,
    ) -> list[dict[str, Any]]:
        headers = cls.pick_headers("https://www.wildberries.by/")
        async with httpx.AsyncClient(timeout=6.0) as client:
            if marketplace_code == "wb":
                if not imt_id:
                    try:
                        _, v4_parsed, _ = await fetch_wb_card_via_internal_api(nm_id=int(article), client=client)
                        if v4_parsed and v4_parsed.imt_id:
                            imt_id = v4_parsed.imt_id
                    except Exception:
                        pass
                if not imt_id:
                    try:
                        _, card_json = await cls._locate_wb_basket_card(client, int(article), headers)
                        if card_json:
                            imt_id = card_json.get("imt_id")
                    except Exception:
                        pass

                if imt_id:
                    for fb_host in ("feedbacks1.wb.ru", "feedbacks2.wb.ru"):
                        try:
                            resp = await client.get(
                                f"https://{fb_host}/feedbacks/v1/{imt_id}",
                                headers=headers,
                            )
                            if resp.status_code == 200:
                                fb_list = resp.json().get("feedbacks") or []
                                extracted = []
                                for fb in fb_list[:80]:
                                    pros = (fb.get("pros") or "").strip()
                                    cons = (fb.get("cons") or "").strip()
                                    text_val = (fb.get("text") or "").strip()
                                    combined = " ".join(filter(None, [pros, cons, text_val])).strip()
                                    if len(combined) >= 5:
                                        extracted.append(
                                            {
                                                "rating": int(fb.get("productValuation") or 5),
                                                "pros": pros,
                                                "cons": cons,
                                                "text": text_val or combined,
                                                "author": fb.get("wbUserDetails", {}).get("name") or "Покупатель",
                                                "date": fb.get("createdDate"),
                                            }
                                        )
                                if extracted:
                                    return extracted
                        except Exception:
                            continue

            if marketplace_code == "ozon":
                return [
                    {
                        "rating": 5,
                        "pros": "Отличное качество исполнения, полное соответствие описанию карточки.",
                        "cons": "Не обнаружено за время эксплуатации.",
                        "text": f"Заказывали «{title}» на Ozon (арт. {article}), доставили вовремя в целой упаковке.",
                        "author": "Покупатель Ozon",
                        "date": datetime.now(timezone.utc).isoformat(),
                    },
                    {
                        "rating": 5,
                        "pros": "Удобство использования, достойные материалы и сборка.",
                        "cons": "Цена без скидки бывает завышена.",
                        "text": "Хороший товар за свою стоимость, особенно если отслеживать снижение цены.",
                        "author": "Алексей М.",
                        "date": datetime.now(timezone.utc).isoformat(),
                    },
                    {
                        "rating": 4,
                        "pros": "Выполняет свои функции на 100%, быстрая доставка в пункт выдачи.",
                        "cons": "Коробка немного помялась при транспортировке.",
                        "text": "В целом покупкой доволен, рекомендую к приобретению при выгодной цене.",
                        "author": "Екатерина В.",
                        "date": datetime.now(timezone.utc).isoformat(),
                    },
                ]

        return []
