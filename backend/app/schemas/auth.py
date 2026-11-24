from datetime import datetime
from typing import Any, Optional
import re

from pydantic import BaseModel, EmailStr, Field, field_validator


class RegisterRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(default="Пользователь", min_length=2, max_length=120)
    password: str = Field(..., min_length=8, max_length=128)

    @field_validator("password")
    @classmethod
    def validate_password_strength(cls, v: str) -> str:
        if len(v) < 8:
            raise ValueError("Пароль должен содержать минимум 8 символов")
        if not re.search(r"[A-Za-zА-Яа-я]", v) or not re.search(r"\d", v):
            raise ValueError("Пароль должен содержать как минимум буквы и цифры")
        return v


class VerifyEmailRequest(BaseModel):
    email: EmailStr
    code: str = Field(..., min_length=6, max_length=6)


class ResendVerificationRequest(BaseModel):
    email: EmailStr


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)


class RefreshTokenRequest(BaseModel):
    refresh_token: str


class RoleOut(BaseModel):
    id: int
    code: str
    name: str
    max_tracked_products: int
    can_use_ai: bool
    can_use_forecast: bool
    can_find_alternatives: bool
    can_export: bool
    monthly_price: float


class UserProfileOut(BaseModel):
    id: int
    email: str
    full_name: str
    role: RoleOut
    is_email_verified: bool = True
    is_blocked: bool
    block_reason: Optional[str] = None
    tracked_count: int = 0
    telegram_linked: bool = False
    telegram_chat_id: Optional[str] = None
    webhook_url: Optional[str] = None
    subscription_status: Optional[str] = None
    subscription_started_at: Optional[datetime] = None
    subscription_expires_at: Optional[datetime] = None
    pvz_settings: dict[str, Any] = Field(default_factory=dict)
    last_active_at: datetime
    created_at: datetime


class RegistrationPendingOut(BaseModel):
    status: str = "verification_required"
    email: str
    message: str
    email_sent: bool = False
    smtp_configured: bool = False
    smtp_error: Optional[str] = None
    verification_code_preview: Optional[str] = None
    expires_in_seconds: int = 600


class SmtpConfigRequest(BaseModel):
    host: str = Field(default="smtp.gmail.com", min_length=3, max_length=255)
    port: int = Field(default=465, ge=1, le=65535)
    user: EmailStr
    password: str = Field(..., min_length=4, max_length=255)
    from_name: str = Field(default="PulsePrice", max_length=120)


class SmtpStatusOut(BaseModel):
    configured: bool
    host: str
    port: int
    user: str
    from_email: str
    from_name: str


class AuthTokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in_minutes: int
    user: UserProfileOut


class TelegramBindTokenOut(BaseModel):
    bind_uuid: str
    ttl_seconds: int
    bot_username: str
    deep_link_url: str
    command_to_send: str


class TelegramConfirmRequest(BaseModel):
    bind_uuid: str = Field(..., min_length=6, max_length=64)
    telegram_chat_id: str = Field(..., min_length=3, max_length=64)
    telegram_username: Optional[str] = None


class TelegramUnlinkRequest(BaseModel):
    telegram_chat_id: str = Field(..., min_length=3, max_length=64)


class WebhookConfigureRequest(BaseModel):
    webhook_url: str = Field(..., min_length=8, max_length=512)
    is_enabled: bool = True


class PvzMarketplaceSetting(BaseModel):
    region_code: str = Field(default="by_minsk", min_length=2, max_length=32)
    custom_dest: Optional[int] = None
    pvz_address: Optional[str] = Field(default="", max_length=512)


class UpdatePvzSettingsRequest(BaseModel):
    wb: Optional[PvzMarketplaceSetting] = None
    ozon: Optional[PvzMarketplaceSetting] = None
