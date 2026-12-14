from datetime import datetime
from typing import Any, Optional
import re

from pydantic import BaseModel, EmailStr, Field, field_validator


def _validate_password_rules(v: str) -> str:
    if not re.fullmatch(r"[\x21-\x7E]+", v):
        raise ValueError(
            "Пароль может содержать только латинские буквы, цифры и спецсимволы (без кириллицы и пробелов)"
        )
    if len(v) < 8:
        raise ValueError("Пароль должен содержать минимум 8 символов")
    if len(v) > 64:
        raise ValueError("Пароль не должен превышать 64 символа")
    if not re.search(r"[A-Za-z]", v) or not re.search(r"\d", v):
        raise ValueError("Пароль должен содержать как минимум латинские буквы и цифры")
    return v


class RegisterRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(default="Пользователь", min_length=2, max_length=100)
    password: str = Field(..., min_length=8, max_length=64)

    @field_validator("email")
    @classmethod
    def validate_email_length(cls, v: EmailStr) -> EmailStr:
        if len(str(v)) > 255:
            raise ValueError("Электронная почта не должна превышать 255 символов")
        return v

    @field_validator("full_name")
    @classmethod
    def validate_full_name_clean(cls, v: str) -> str:
        clean = v.strip()
        if len(clean) < 2:
            raise ValueError("Имя должно содержать минимум 2 символа")
        if len(clean) > 100:
            raise ValueError("Имя не должно превышать 100 символов")
        return clean

    @field_validator("password")
    @classmethod
    def validate_password_strength(cls, v: str) -> str:
        return _validate_password_rules(v)


class VerifyEmailRequest(BaseModel):
    email: EmailStr
    code: str = Field(..., min_length=6, max_length=6)

    @field_validator("code")
    @classmethod
    def validate_code_digits(cls, v: str) -> str:
        clean = v.strip()
        if not re.fullmatch(r"\d{6}", clean):
            raise ValueError("Код подтверждения должен состоять из 6 цифр")
        return clean


class ResendVerificationRequest(BaseModel):
    email: EmailStr


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1, max_length=64)

    @field_validator("email")
    @classmethod
    def validate_login_email_length(cls, v: EmailStr) -> EmailStr:
        if len(str(v)) > 255:
            raise ValueError("Электронная почта не должна превышать 255 символов")
        return v


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=64)
    new_password: str = Field(..., min_length=8, max_length=64)

    @field_validator("new_password")
    @classmethod
    def validate_new_password_strength(cls, v: str) -> str:
        return _validate_password_rules(v)


class ChangeEmailRequest(BaseModel):
    new_email: EmailStr
    current_password: str = Field(..., min_length=1, max_length=64)

    @field_validator("new_email")
    @classmethod
    def validate_new_email_length(cls, v: EmailStr) -> EmailStr:
        if len(str(v)) > 255:
            raise ValueError("Электронная почта не должна превышать 255 символов")
        return v


class ChangeEmailConfirmRequest(BaseModel):
    code: str = Field(..., min_length=6, max_length=6)

    @field_validator("code")
    @classmethod
    def validate_email_change_code(cls, v: str) -> str:
        clean = v.strip()
        if not re.fullmatch(r"\d{6}", clean):
            raise ValueError("Код подтверждения должен состоять из 6 цифр")
        return clean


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
    subscription_auto_renew: bool = True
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
