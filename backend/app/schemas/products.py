from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class TrackProductRequest(BaseModel):
    url: Optional[str] = Field(default=None, description="Прямая ссылка на товар Wildberries")
    marketplace_code: Optional[str] = Field(default="wb", description="Код маркетплейса ('wb')")
    article: Optional[str] = Field(default=None, description="Артикул товара Wildberries, если не передан url")
    region_code: Optional[str] = Field(
        default=None,
        description="Код гео-зоны / ПВЗ для точного расчета цены и логистики (например: by_minsk, ru_moscow)",
    )
    custom_dest: Optional[int] = Field(
        default=None,
        description="Конкретный код ПВЗ Wildberries (dest), если выбран конкретный пункт выдачи",
    )
    pvz_address: Optional[str] = Field(
        default=None,
        description="Точный адрес выбранного ПВЗ (например: Минск, улица Притыцкого 77)",
    )
    target_price: Optional[float] = Field(default=None, ge=0, description="Желаемая целевая цена для алерта")
    initial_price: Optional[float] = Field(default=None, ge=1, description="Начальная цена товара (опционально)")
    notify_on_restock: bool = True
    notify_on_any_drop: bool = False
    custom_note: Optional[str] = Field(default=None, max_length=255)


class ChangeRegionRequest(BaseModel):
    region_code: Optional[str] = Field(default="by_minsk")
    custom_dest: Optional[int] = Field(default=None)
    pvz_address: Optional[str] = Field(default=None)


class UpdateTrackingRequest(BaseModel):
    target_price: Optional[float] = Field(default=None, ge=0)
    notify_on_restock: Optional[bool] = None
    notify_on_any_drop: Optional[bool] = None
    is_active: Optional[bool] = None
    custom_note: Optional[str] = Field(default=None, max_length=255)
    region_code: Optional[str] = Field(default=None, description="Новый код ПВЗ/города для пересчета цены")
    custom_dest: Optional[int] = Field(default=None)
    pvz_address: Optional[str] = Field(default=None)


class TrackedProductItemOut(BaseModel):
    tracking_id: int
    product_id: int
    article: str
    marketplace_code: str
    marketplace_name: str
    category_name: Optional[str] = None
    title: str
    brand: Optional[str] = None
    url: str
    image_url: Optional[str] = None
    current_price: float
    original_price: Optional[float] = None
    target_price: float
    diff_to_target_rub: float
    is_target_reached: bool
    in_stock: bool
    rating: float
    reviews_count: int
    is_fake_discount: bool
    real_discount_pct: float
    historical_median_price: Optional[float] = None
    product_status: str
    tracking_active: bool
    notify_on_restock: bool
    notify_on_any_drop: bool = False
    custom_note: Optional[str] = None
    region_code: Optional[str] = "by_minsk"
    pvz_label: Optional[str] = None
    delivery_city: Optional[str] = None
    delivery_country: Optional[str] = None
    wb_dest: Optional[int] = None
    currency_prices: Optional[dict] = None
    last_parsed_at: Optional[datetime] = None
    tracked_since: datetime


class PaginatedTrackedListOut(BaseModel):
    items: list[TrackedProductItemOut]
    total: int
    page: int
    page_size: int
    max_limit: int


class PriceAlertLogOut(BaseModel):
    id: int
    product_id: int
    product_title: str
    article: str
    channel_type: str
    alert_type: str
    old_price: Optional[float] = None
    new_price: float
    target_price: Optional[float] = None
    message_text: str
    delivery_status: str
    sent_at: datetime
