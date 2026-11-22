from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Optional


@dataclass(frozen=True, slots=True)
class WBContextSession:
    """Данные активной антибот-сессии Wildberries (кука x_wbaas_token, заголовки и User-Agent)."""

    token: str | None
    user_agent: str
    cookies: dict[str, str]
    headers: dict[str, str]


@dataclass(frozen=True, slots=True)
class DeliveryGeoZone:
    """Пункт выдачи / гео-зона доставки маркетплейса, от которой зависит конечная цена и логистика."""

    code: str
    country: str
    city: str
    pvz_label: str
    wb_dest: int
    latitude: float
    longitude: float


# Справочник реальных гео-зон и ПВЗ Wildberries (полученных через user-geo-data.wildberries.ru)
WB_GEO_ZONES: dict[str, DeliveryGeoZone] = {
    "by_minsk": DeliveryGeoZone(
        code="by_minsk",
        country="Беларусь",
        city="Минск",
        pvz_label="Минск (Центральный р-н, ПВЗ пр-т Победителей)",
        wb_dest=-59249,
        latitude=53.9045,
        longitude=27.5615,
    ),
    "by_brest": DeliveryGeoZone(
        code="by_brest",
        country="Беларусь",
        city="Брест",
        pvz_label="Брест (Ленинский р-н, ПВЗ ул. Советская)",
        wb_dest=-3626404,
        latitude=52.0976,
        longitude=23.6877,
    ),
    "by_grodno": DeliveryGeoZone(
        code="by_grodno",
        country="Беларусь",
        city="Гродно",
        pvz_label="Гродно (Ленинский р-н, ПВЗ ул. Ожешко)",
        wb_dest=-2888067,
        latitude=53.6884,
        longitude=23.8258,
    ),
    "by_gomel": DeliveryGeoZone(
        code="by_gomel",
        country="Беларусь",
        city="Гомель",
        pvz_label="Гомель (Советский р-н, ПВЗ пр-т Речицкий)",
        wb_dest=-3628814,
        latitude=52.4345,
        longitude=30.9754,
    ),
    "by_vitebsk": DeliveryGeoZone(
        code="by_vitebsk",
        country="Беларусь",
        city="Витебск",
        pvz_label="Витебск (Железнодорожный р-н, ПВЗ ул. Кирова)",
        wb_dest=-68619,
        latitude=55.1904,
        longitude=30.2049,
    ),
    "by_mogilev": DeliveryGeoZone(
        code="by_mogilev",
        country="Беларусь",
        city="Могилёв",
        pvz_label="Могилёв (Ленинский р-н, ПВЗ ул. Первомайская)",
        wb_dest=-82606,
        latitude=53.9007,
        longitude=30.3313,
    ),
    "ru_moscow": DeliveryGeoZone(
        code="ru_moscow",
        country="Россия",
        city="Москва",
        pvz_label="Москва (Тверской р-н, ПВЗ Центр)",
        wb_dest=1259570991,
        latitude=55.7558,
        longitude=37.6176,
    ),
    "ru_spb": DeliveryGeoZone(
        code="ru_spb",
        country="Россия",
        city="Санкт-Петербург",
        pvz_label="Санкт-Петербург (Дворцовый округ, ПВЗ Невский)",
        wb_dest=-1198055,
        latitude=59.9343,
        longitude=30.3351,
    ),
    "ru_kazan": DeliveryGeoZone(
        code="ru_kazan",
        country="Россия",
        city="Казань",
        pvz_label="Казань (Вахитовский р-н, ПВЗ ул. Баумана)",
        wb_dest=-2133462,
        latitude=55.7961,
        longitude=49.1064,
    ),
    "ru_ekb": DeliveryGeoZone(
        code="ru_ekb",
        country="Россия",
        city="Екатеринбург",
        pvz_label="Екатеринбург (Верх-Исетский р-н, ПВЗ пр-т Ленина)",
        wb_dest=123589409,
        latitude=56.8389,
        longitude=60.5974,
    ),
    "ru_novosibirsk": DeliveryGeoZone(
        code="ru_novosibirsk",
        country="Россия",
        city="Новосибирск",
        pvz_label="Новосибирск (Октябрьский р-н, ПВЗ Красный пр-т)",
        wb_dest=-364764,
        latitude=55.0084,
        longitude=82.9357,
    ),
    "ru_krasnodar": DeliveryGeoZone(
        code="ru_krasnodar",
        country="Россия",
        city="Краснодар",
        pvz_label="Краснодар (Центральный округ, ПВЗ ул. Красная)",
        wb_dest=12358062,
        latitude=45.0355,
        longitude=38.9753,
    ),
    "kz_almaty": DeliveryGeoZone(
        code="kz_almaty",
        country="Казахстан",
        city="Алматы",
        pvz_label="Алматы (Алмалинский р-н, ПВЗ пр-т Абая)",
        wb_dest=234,
        latitude=43.2389,
        longitude=76.8897,
    ),
    "kz_astana": DeliveryGeoZone(
        code="kz_astana",
        country="Казахстан",
        city="Астана",
        pvz_label="Астана (Есильский р-н, ПВЗ пр-т Мангилик Ел)",
        wb_dest=82,
        latitude=51.1694,
        longitude=71.4491,
    ),
}

DEFAULT_GEO_CODE = "by_minsk"


def resolve_geo_zone(
    region_code: Optional[str] = None,
    custom_dest: Optional[int] = None,
    pvz_address: Optional[str] = None,
) -> DeliveryGeoZone:
    """Возвращает объект гео-зоны/ПВЗ по коду региона, конкретному адресу ПВЗ или кастомному dest."""
    base_zone = WB_GEO_ZONES.get(region_code or "") if region_code else None
    if custom_dest is not None:
        if pvz_address and pvz_address.strip():
            clean_addr = pvz_address.strip()
            country = base_zone.country if base_zone else "ПВЗ маркетплейса"
            city = base_zone.city if base_zone else clean_addr.split(",")[0].replace("г.", "").strip()
            return DeliveryGeoZone(
                code=base_zone.code if base_zone else "custom",
                country=country,
                city=city,
                pvz_label=clean_addr,
                wb_dest=custom_dest,
                latitude=base_zone.latitude if base_zone else 53.9045,
                longitude=base_zone.longitude if base_zone else 27.5615,
            )
        for z in WB_GEO_ZONES.values():
            if z.wb_dest == custom_dest:
                return z
        return DeliveryGeoZone(
            code=base_zone.code if base_zone else "custom",
            country=base_zone.country if base_zone else "Пользовательский ПВЗ",
            city=base_zone.city if base_zone else f"dest={custom_dest}",
            pvz_label=f"ПВЗ Wildberries (dest={custom_dest})",
            wb_dest=custom_dest,
            latitude=base_zone.latitude if base_zone else 53.9045,
            longitude=base_zone.longitude if base_zone else 27.5615,
        )
    if base_zone:
        if pvz_address and pvz_address.strip():
            return DeliveryGeoZone(
                code=base_zone.code,
                country=base_zone.country,
                city=base_zone.city,
                pvz_label=pvz_address.strip(),
                wb_dest=base_zone.wb_dest,
                latitude=base_zone.latitude,
                longitude=base_zone.longitude,
            )
        return base_zone
    return WB_GEO_ZONES[DEFAULT_GEO_CODE]


@dataclass(slots=True)
class WBParsedCardResult:
    """Структурированный результат парсинга ответа внутреннего API u-card/cards/v4/detail."""

    article: str
    imt_id: Optional[int]
    title: str
    brand: str
    supplier: str
    current_price: Decimal
    original_price: Optional[Decimal]
    wallet_price: Optional[Decimal]
    logistics_price: Decimal
    total_quantity: int
    in_stock: bool
    rating: Decimal
    reviews_count: int
    pics_count: int
    subject_id: Optional[int]
    entity_name: str
    colors: list[str] = field(default_factory=list)
    sizes: list[str] = field(default_factory=list)
    delivery_time_hours: Optional[int] = None
    raw_product: dict[str, Any] = field(default_factory=dict)
