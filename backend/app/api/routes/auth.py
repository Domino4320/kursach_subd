from datetime import datetime, timezone
import json
import random
from typing import Optional
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from jose import JWTError, jwt
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.redis_client import get_async_redis
from app.core.security import (
    create_access_token,
    create_refresh_token,
    get_current_user,
    get_password_hash,
    verify_password,
)
from app.db.models import (
    AuditLog,
    Role,
    Subscription,
    User,
    UserNotificationChannel,
    UserSession,
    UserTrackedProduct,
)
from app.db.session import get_db
from app.schemas.auth import (
    AuthTokenResponse,
    ChangeEmailConfirmRequest,
    ChangeEmailRequest,
    ChangePasswordRequest,
    LoginRequest,
    RefreshTokenRequest,
    RegisterRequest,
    RegistrationPendingOut,
    ResendVerificationRequest,
    RoleOut,
    SmtpConfigRequest,
    SmtpStatusOut,
    TelegramBindTokenOut,
    TelegramConfirmRequest,
    TelegramUnlinkRequest,
    UpdatePvzSettingsRequest,
    UserProfileOut,
    VerifyEmailRequest,
    WebhookConfigureRequest,
)
from app.services.email_service import EmailDeliveryService

router = APIRouter(prefix="/auth", tags=["Auth & Users"])


async def build_user_profile(db: AsyncSession, user: User) -> UserProfileOut:
    cnt_res = await db.execute(
        select(func.count(UserTrackedProduct.id)).where(
            UserTrackedProduct.user_id == user.id,
            UserTrackedProduct.is_active.is_(True),
        )
    )
    tracked_count = cnt_res.scalar_one() or 0

    ch_res = await db.execute(
        select(UserNotificationChannel).where(UserNotificationChannel.user_id == user.id)
    )
    channels = ch_res.scalars().all()
    tg_chat: Optional[str] = None
    tg_linked = False
    webhook_url: Optional[str] = None
    for ch in channels:
        if ch.channel_type == "telegram" and ch.is_enabled:
            tg_linked = True
            tg_chat = ch.destination
        elif ch.channel_type == "webhook" and ch.is_enabled:
            webhook_url = ch.destination

    now_utc = datetime.now(timezone.utc)
    sub_res = await db.execute(
        select(Subscription)
        .where(
            Subscription.user_id == user.id,
            Subscription.status == "active",
        )
        .order_by(Subscription.expires_at.desc())
        .limit(1)
    )
    active_sub = sub_res.scalar_one_or_none()

    if active_sub and active_sub.expires_at <= now_utc:
        active_sub.status = "expired"
        if user.role.code == "premium":
            free_role = (await db.execute(select(Role).where(Role.code == "free"))).scalar_one_or_none()
            if free_role:
                user.role_id = free_role.id
        await db.commit()
        await db.refresh(user)
        active_sub = None

    return UserProfileOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=RoleOut(
            id=user.role.id,
            code=user.role.code,
            name=user.role.name,
            max_tracked_products=user.role.max_tracked_products,
            can_use_ai=user.role.can_use_ai,
            can_use_forecast=user.role.can_use_forecast,
            can_find_alternatives=user.role.can_find_alternatives,
            can_export=user.role.can_export,
            monthly_price=float(user.role.monthly_price),
        ),
        is_email_verified=bool(user.is_email_verified),
        is_blocked=user.is_blocked,
        block_reason=user.block_reason,
        tracked_count=tracked_count,
        telegram_linked=tg_linked,
        telegram_chat_id=tg_chat,
        webhook_url=webhook_url,
        subscription_status=active_sub.status if active_sub else None,
        subscription_auto_renew=bool(active_sub.auto_renew) if active_sub else (user.role.code == "premium"),
        subscription_started_at=active_sub.started_at if active_sub else None,
        subscription_expires_at=active_sub.expires_at if active_sub else None,
        pvz_settings=user.pvz_settings or {},
        last_active_at=user.last_active_at,
        created_at=user.created_at,
    )


async def _issue_email_verification_code(email: str) -> str:
    code = f"{random.randint(100000, 999999)}"
    redis = get_async_redis()
    await redis.setex(f"email_verify:{email}", 600, code)
    return code


@router.post("/register", response_model=RegistrationPendingOut, status_code=status.HTTP_201_CREATED)
async def register_user(
    payload: RegisterRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> RegistrationPendingOut:
    """
    Регистрация нового пользователя с отправкой 6-значного кода подтверждения почты.
    """
    normalized_email = payload.email.lower().strip()
    existing_res = await db.execute(select(User).where(User.email == normalized_email))
    existing_user = existing_res.scalar_one_or_none()

    if existing_user and existing_user.is_email_verified:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Пользователь с таким Email уже зарегистрирован",
        )

    role_res = await db.execute(select(Role).where(Role.code == "free"))
    free_role = role_res.scalar_one()

    if existing_user and not existing_user.is_email_verified:
        existing_user.full_name = payload.full_name.strip()
        existing_user.password_hash = get_password_hash(payload.password)
        user_obj = existing_user
    else:
        user_obj = User(
            email=normalized_email,
            full_name=payload.full_name.strip(),
            password_hash=get_password_hash(payload.password),
            role_id=free_role.id,
            is_email_verified=False,
        )
        db.add(user_obj)
        await db.flush()

    code = await _issue_email_verification_code(normalized_email)
    email_sent, smtp_error = await EmailDeliveryService.send_verification_email(normalized_email, code)
    smtp_cfg = await EmailDeliveryService.get_smtp_config()
    smtp_configured = bool(smtp_cfg.get("host") and smtp_cfg.get("user") and smtp_cfg.get("password"))

    db.add(
        AuditLog(
            actor_user_id=user_obj.id,
            event_type="USER_REGISTRATION_INITIATED",
            severity="INFO",
            entity_type="user",
            entity_id=str(user_obj.id),
            description=(
                f"Создана заявка на регистрацию {normalized_email}, "
                f"отправка письма по SMTP: {'успешно' if email_sent else smtp_error}"
            ),
            ip_address=request.client.host if request.client else "127.0.0.1",
        )
    )
    await db.commit()

    return RegistrationPendingOut(
        status="verification_required",
        email=normalized_email,
        message=(
            f"На адрес {normalized_email} отправлено реальное письмо с 6-значным кодом подтверждения."
            if email_sent
            else f"Для отправки реального письма на {normalized_email} укажите настройки SMTP-сервера."
        ),
        email_sent=email_sent,
        smtp_configured=smtp_configured,
        smtp_error=smtp_error,
        verification_code_preview=None,
        expires_in_seconds=600,
    )


@router.post("/verify-email", response_model=AuthTokenResponse)
async def verify_email_code(
    payload: VerifyEmailRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> AuthTokenResponse:
    """
    Подтверждение электронной почты по 6-значному коду из Redis и автоматический вход в аккаунт.
    """
    normalized_email = payload.email.lower().strip()
    redis = get_async_redis()
    saved_code = await redis.get(f"email_verify:{normalized_email}")

    if not saved_code or saved_code.strip() != payload.code.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Неверный или истекший код подтверждения почты",
        )

    res = await db.execute(select(User).where(User.email == normalized_email))
    user = res.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Пользователь не найден")

    await redis.delete(f"email_verify:{normalized_email}")

    now = datetime.now(timezone.utc)
    user.is_email_verified = True
    user.email_verified_at = now
    user.last_active_at = now

    refresh_token, jti, expires_at = create_refresh_token(user.id)
    session_record = UserSession(
        user_id=user.id,
        refresh_token_jti=jti,
        user_agent=request.headers.get("user-agent", "unknown"),
        ip_address=request.client.host if request.client else "127.0.0.1",
        expires_at=expires_at,
    )
    db.add(session_record)
    db.add(
        AuditLog(
            actor_user_id=user.id,
            event_type="USER_EMAIL_VERIFIED",
            severity="INFO",
            entity_type="user",
            entity_id=str(user.id),
            description=f"Почта пользователя {user.email} успешно подтверждена",
            ip_address=request.client.host if request.client else "127.0.0.1",
        )
    )
    await db.commit()
    await db.refresh(user)

    access_token = create_access_token(user.id, user.role.code, jti)
    profile = await build_user_profile(db, user)
    return AuthTokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in_minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        user=profile,
    )


@router.post("/resend-verification", response_model=RegistrationPendingOut)
async def resend_verification_code(
    payload: ResendVerificationRequest,
    db: AsyncSession = Depends(get_db),
) -> RegistrationPendingOut:
    normalized_email = payload.email.lower().strip()
    res = await db.execute(select(User).where(User.email == normalized_email))
    user = res.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Пользователь с таким Email не найден")
    if user.is_email_verified:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Почта уже подтверждена")

    code = await _issue_email_verification_code(normalized_email)
    email_sent, smtp_error = await EmailDeliveryService.send_verification_email(normalized_email, code)
    smtp_cfg = await EmailDeliveryService.get_smtp_config()
    smtp_configured = bool(smtp_cfg.get("host") and smtp_cfg.get("user") and smtp_cfg.get("password"))

    return RegistrationPendingOut(
        status="verification_required",
        email=normalized_email,
        message=(
            f"Новый код подтверждения отправлен на {normalized_email}."
            if email_sent
            else f"Не удалось отправить письмо на {normalized_email}. Проверьте настройки SMTP."
        ),
        email_sent=email_sent,
        smtp_configured=smtp_configured,
        smtp_error=smtp_error,
        verification_code_preview=None,
        expires_in_seconds=600,
    )


@router.get("/smtp-status", response_model=SmtpStatusOut)
async def get_smtp_status() -> SmtpStatusOut:
    cfg = await EmailDeliveryService.get_smtp_config()
    configured = bool(cfg.get("host") and cfg.get("user") and cfg.get("password"))
    return SmtpStatusOut(
        configured=configured,
        host=cfg.get("host") or "smtp.gmail.com",
        port=int(cfg.get("port") or 465),
        user=cfg.get("user") or "",
        from_email=cfg.get("from_email") or "",
        from_name=cfg.get("from_name") or "PulsePrice",
    )


@router.post("/smtp-config", response_model=SmtpStatusOut)
async def update_smtp_config(payload: SmtpConfigRequest) -> SmtpStatusOut:
    cfg = await EmailDeliveryService.save_smtp_config(
        host=payload.host,
        port=payload.port,
        user=payload.user,
        password=payload.password,
        from_email=payload.user,
        from_name=payload.from_name,
    )
    configured = bool(cfg.get("host") and cfg.get("user") and cfg.get("password"))
    return SmtpStatusOut(
        configured=configured,
        host=cfg.get("host") or "smtp.gmail.com",
        port=int(cfg.get("port") or 465),
        user=cfg.get("user") or "",
        from_email=cfg.get("from_email") or "",
        from_name=cfg.get("from_name") or "PulsePrice",
    )


@router.post("/login", response_model=AuthTokenResponse)
async def login_user(
    payload: LoginRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> AuthTokenResponse:
    """
    Аутентификация существующего пользователя через модели SQLAlchemy.
    """
    normalized_email = payload.email.lower().strip()
    res = await db.execute(select(User).where(User.email == normalized_email))
    user = res.scalar_one_or_none()

    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Неверный email или пароль",
        )

    if not user.is_email_verified:
        code = await _issue_email_verification_code(normalized_email)
        email_sent, smtp_error = await EmailDeliveryService.send_verification_email(normalized_email, code)
        status_flag = "SENT" if email_sent else "SMTP_ERROR"
        msg = (
            "На вашу почту отправлен код подтверждения. Введите его для входа."
            if email_sent
            else (smtp_error or "Пожалуйста, настройте SMTP и подтвердите ваш Email перед входом")
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"EMAIL_NOT_VERIFIED:{status_flag}:{msg}",
        )

    if user.is_blocked:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Ваш аккаунт заблокирован. Причина: {user.block_reason or 'Нарушение правил'}",
        )

    refresh_token, jti, expires_at = create_refresh_token(user.id)
    session_record = UserSession(
        user_id=user.id,
        refresh_token_jti=jti,
        user_agent=request.headers.get("user-agent", "unknown"),
        ip_address=request.client.host if request.client else "127.0.0.1",
        expires_at=expires_at,
    )
    db.add(session_record)
    user.last_active_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(user)

    access_token = create_access_token(user.id, user.role.code, jti)
    profile = await build_user_profile(db, user)
    return AuthTokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in_minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        user=profile,
    )


@router.post("/refresh", response_model=AuthTokenResponse)
async def refresh_tokens(
    payload: RefreshTokenRequest,
    db: AsyncSession = Depends(get_db),
) -> AuthTokenResponse:
    try:
        decoded = jwt.decode(payload.refresh_token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        if decoded.get("type") != "refresh":
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Ожидался refresh-токен")
        user_id = int(decoded["sub"])
        jti = decoded["jti"]
    except (JWTError, KeyError, ValueError):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Невалидный или истекший refresh-токен")

    sess_res = await db.execute(select(UserSession).where(UserSession.refresh_token_jti == jti))
    sess = sess_res.scalar_one_or_none()
    if not sess or sess.is_revoked:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Сессия отозвана или не найдена")

    user_res = await db.execute(select(User).where(User.id == user_id))
    user = user_res.scalar_one_or_none()
    if not user or user.is_blocked:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Пользователь недоступен или заблокирован")

    access_token = create_access_token(user.id, user.role.code, jti)
    profile = await build_user_profile(db, user)
    return AuthTokenResponse(
        access_token=access_token,
        refresh_token=payload.refresh_token,
        expires_in_minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        user=profile,
    )


@router.get("/me", response_model=UserProfileOut)
async def get_my_profile(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserProfileOut:
    return await build_user_profile(db, current_user)


@router.post("/change-password")
async def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    if not verify_password(payload.current_password, current_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Неверный текущий пароль",
        )
    if payload.new_password == payload.current_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Новый пароль не должен совпадать с текущим",
        )

    current_user.password_hash = get_password_hash(payload.new_password)
    current_user.updated_at = datetime.now(timezone.utc)
    db.add(
        AuditLog(
            actor_user_id=current_user.id,
            event_type="USER_PASSWORD_CHANGED",
            severity="INFO",
            entity_type="user",
            entity_id=str(current_user.id),
            description=f"Пользователь {current_user.email} изменил пароль",
            ip_address=request.client.host if request.client else "127.0.0.1",
        )
    )
    await db.commit()
    return {"status": "ok", "message": "Пароль успешно изменён"}


@router.post("/change-email/request")
async def request_email_change(
    payload: ChangeEmailRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    if not verify_password(payload.current_password, current_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Неверный текущий пароль",
        )

    new_email = payload.new_email.lower().strip()
    old_email = current_user.email.lower().strip()
    if new_email == old_email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Новая почта совпадает с текущей",
        )

    existing_res = await db.execute(
        select(User).where(User.email == new_email, User.id != current_user.id)
    )
    if existing_res.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Пользователь с таким Email уже зарегистрирован",
        )

    code = f"{random.randint(100000, 999999)}"
    email_sent, smtp_error = await EmailDeliveryService.send_email_change_code(
        current_user.email, new_email, code
    )
    if not email_sent:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=smtp_error or "Не удалось отправить письмо с кодом подтверждения на текущую почту. Проверьте настройки SMTP.",
        )

    redis = get_async_redis()
    await redis.setex(
        f"email_change:{current_user.id}",
        600,
        json.dumps(
            {
                "stage": "verify_old",
                "old_code": code,
                "new_email": new_email,
                "old_email": current_user.email,
            }
        ),
    )

    db.add(
        AuditLog(
            actor_user_id=current_user.id,
            event_type="USER_EMAIL_CHANGE_REQUESTED",
            severity="INFO",
            entity_type="user",
            entity_id=str(current_user.id),
            description=f"Запрос смены почты с {current_user.email} на {new_email}",
            ip_address=request.client.host if request.client else "127.0.0.1",
        )
    )
    await db.commit()

    return {
        "status": "old_code_sent",
        "stage": "verify_old",
        "old_email": current_user.email,
        "new_email": new_email,
        "expires_in_seconds": 600,
        "message": f"Шаг 1 из 2: код подтверждения отправлен на текущую почту {current_user.email}.",
    }


@router.post("/change-email/verify-old")
async def verify_old_email_for_change(
    payload: ChangeEmailConfirmRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    redis = get_async_redis()
    redis_key = f"email_change:{current_user.id}"
    raw = await redis.get(redis_key)
    if not raw:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Сессия смены почты не найдена или истекла. Запросите код заново.",
        )

    try:
        data = json.loads(raw)
    except Exception:
        await redis.delete(redis_key)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Некорректные данные подтверждения. Запросите код заново.",
        )

    if data.get("stage") != "verify_old":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Старая почта уже подтверждена. Введите код с новой почты.",
        )

    saved_code = str(data.get("old_code") or "").strip()
    new_email = str(data.get("new_email") or "").lower().strip()
    if saved_code != payload.code.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Неверный код со старой почты",
        )

    existing_res = await db.execute(
        select(User).where(User.email == new_email, User.id != current_user.id)
    )
    if existing_res.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Пользователь с таким Email уже зарегистрирован",
        )

    new_code = f"{random.randint(100000, 999999)}"
    email_sent, smtp_error = await EmailDeliveryService.send_new_email_verification_code(
        new_email, current_user.email, new_code
    )
    if not email_sent:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=smtp_error or f"Не удалось отправить код на новую почту {new_email}. Проверьте настройки SMTP.",
        )

    await redis.setex(
        redis_key,
        600,
        json.dumps(
            {
                "stage": "verify_new",
                "new_code": new_code,
                "new_email": new_email,
                "old_email": current_user.email,
            }
        ),
    )

    db.add(
        AuditLog(
            actor_user_id=current_user.id,
            event_type="USER_EMAIL_CHANGE_OLD_VERIFIED",
            severity="INFO",
            entity_type="user",
            entity_id=str(current_user.id),
            description=f"Подтверждена старая почта {current_user.email}, отправлен код на {new_email}",
            ip_address=request.client.host if request.client else "127.0.0.1",
        )
    )
    await db.commit()

    return {
        "status": "new_code_sent",
        "stage": "verify_new",
        "old_email": current_user.email,
        "new_email": new_email,
        "expires_in_seconds": 600,
        "message": f"Старая почта подтверждена! Теперь введите 6-значный код, отправленный на новую почту {new_email}.",
    }


@router.post("/change-email/resend-new")
async def resend_new_email_change_code(
    current_user: User = Depends(get_current_user),
) -> dict:
    redis = get_async_redis()
    redis_key = f"email_change:{current_user.id}"
    raw = await redis.get(redis_key)
    if not raw:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Сессия смены почты истекла. Начните процесс заново.",
        )
    try:
        data = json.loads(raw)
    except Exception:
        await redis.delete(redis_key)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Некорректные данные подтверждения. Начните процесс заново.",
        )

    if data.get("stage") != "verify_new":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Сначала подтвердите код со старой почты.",
        )

    new_email = str(data.get("new_email") or "").lower().strip()
    new_code = f"{random.randint(100000, 999999)}"
    email_sent, smtp_error = await EmailDeliveryService.send_new_email_verification_code(
        new_email, current_user.email, new_code
    )
    if not email_sent:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=smtp_error or f"Не удалось отправить код на новую почту {new_email}.",
        )

    await redis.setex(
        redis_key,
        600,
        json.dumps(
            {
                "stage": "verify_new",
                "new_code": new_code,
                "new_email": new_email,
                "old_email": current_user.email,
            }
        ),
    )
    return {
        "status": "new_code_sent",
        "new_email": new_email,
        "message": f"Новый код подтверждения отправлен на {new_email}.",
    }


@router.post("/change-email/confirm")
async def confirm_email_change(
    payload: ChangeEmailConfirmRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    redis = get_async_redis()
    redis_key = f"email_change:{current_user.id}"
    raw = await redis.get(redis_key)
    if not raw:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Код подтверждения не найден или истёк. Запросите код заново.",
        )

    try:
        data = json.loads(raw)
    except Exception:
        await redis.delete(redis_key)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Некорректные данные подтверждения. Запросите код заново.",
        )

    if data.get("stage") != "verify_new":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Сначала подтвердите код, отправленный на старую почту.",
        )

    saved_code = str(data.get("new_code") or "").strip()
    new_email = str(data.get("new_email") or "").lower().strip()
    old_email = current_user.email

    if saved_code != payload.code.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Неверный код с новой почты",
        )

    existing_res = await db.execute(
        select(User).where(User.email == new_email, User.id != current_user.id)
    )
    if existing_res.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Пользователь с таким Email уже зарегистрирован",
        )

    await redis.delete(redis_key)
    now = datetime.now(timezone.utc)
    current_user.email = new_email
    current_user.is_email_verified = True
    current_user.email_verified_at = now
    current_user.updated_at = now

    db.add(
        AuditLog(
            actor_user_id=current_user.id,
            event_type="USER_EMAIL_CHANGED",
            severity="INFO",
            entity_type="user",
            entity_id=str(current_user.id),
            description=f"Почта изменена с {old_email} на {new_email} (подтверждены оба адреса)",
            ip_address=request.client.host if request.client else "127.0.0.1",
        )
    )
    await db.commit()
    await db.refresh(current_user)
    profile = await build_user_profile(db, current_user)
    return {
        "status": "ok",
        "message": f"Новая почта {new_email} подтверждена и сохранена!",
        "user": profile,
    }


@router.post("/telegram/bind-token", response_model=TelegramBindTokenOut)
async def generate_telegram_bind_token(
    current_user: User = Depends(get_current_user),
) -> TelegramBindTokenOut:
    bind_uuid = str(uuid.uuid4())[:12]
    ttl_seconds = 600
    redis = get_async_redis()
    await redis.setex(f"tg_bind:{bind_uuid}", ttl_seconds, str(current_user.id))

    bot_username = settings.TELEGRAM_BOT_USERNAME
    return TelegramBindTokenOut(
        bind_uuid=bind_uuid,
        ttl_seconds=ttl_seconds,
        bot_username=bot_username,
        deep_link_url=f"https://t.me/{bot_username}?start={bind_uuid}",
        command_to_send=f"/start {bind_uuid}",
    )


@router.post("/telegram/confirm")
async def confirm_telegram_binding(
    payload: TelegramConfirmRequest,
    db: AsyncSession = Depends(get_db),
) -> dict:
    redis = get_async_redis()
    redis_key = f"tg_bind:{payload.bind_uuid.strip()}"
    user_id_str = await redis.get(redis_key)
    if not user_id_str:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Неверный или истекший код привязки Telegram",
        )

    user_id = int(user_id_str)
    await redis.delete(redis_key)
    clean_chat_id = payload.telegram_chat_id.strip()

    await db.execute(
        delete(UserNotificationChannel).where(
            UserNotificationChannel.channel_type == "telegram",
            UserNotificationChannel.destination == clean_chat_id,
            UserNotificationChannel.user_id != user_id,
        )
    )

    existing_res = await db.execute(
        select(UserNotificationChannel).where(
            UserNotificationChannel.user_id == user_id,
            UserNotificationChannel.channel_type == "telegram",
        )
    )
    channel = existing_res.scalar_one_or_none()
    if channel:
        channel.destination = clean_chat_id
        channel.is_enabled = True
        channel.is_verified = True
        channel.channel_metadata = {"username": payload.telegram_username or "telegram_user"}
    else:
        channel = UserNotificationChannel(
            user_id=user_id,
            channel_type="telegram",
            destination=clean_chat_id,
            channel_metadata={"username": payload.telegram_username or "telegram_user"},
            is_verified=True,
            is_enabled=True,
        )
        db.add(channel)

    db.add(
        AuditLog(
            actor_user_id=user_id,
            event_type="TELEGRAM_ACCOUNT_LINKED",
            severity="INFO",
            entity_type="notification_channel",
            entity_id=clean_chat_id,
            description=f"Привязан Telegram-аккаунт (chat_id={clean_chat_id})",
        )
    )
    await db.commit()

    return {
        "status": "linked",
        "user_id": user_id,
        "telegram_chat_id": clean_chat_id,
        "message": "Telegram-аккаунт успешно подключен для получения уведомлений.",
    }


@router.get("/telegram/status")
async def get_telegram_status(
    chat_id: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
) -> dict:
    if not chat_id:
        return {"linked": False, "detail": "chat_id не указан"}
    
    clean_chat_id = chat_id.strip()
    res = await db.execute(
        select(UserNotificationChannel, User)
        .join(User, User.id == UserNotificationChannel.user_id)
        .where(
            UserNotificationChannel.channel_type == "telegram",
            UserNotificationChannel.destination == clean_chat_id,
            UserNotificationChannel.is_enabled == True,
        )
    )
    row = res.first()
    if not row:
        return {"linked": False}
    channel, user = row
    return {
        "linked": True,
        "user_id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "username": (channel.channel_metadata or {}).get("username"),
    }


@router.post("/telegram/unlink")
async def unlink_telegram_binding(
    payload: TelegramUnlinkRequest,
    db: AsyncSession = Depends(get_db),
) -> dict:
    clean_chat_id = payload.telegram_chat_id.strip()
    res = await db.execute(
        delete(UserNotificationChannel).where(
            UserNotificationChannel.channel_type == "telegram",
            UserNotificationChannel.destination == clean_chat_id,
        )
    )
    await db.commit()
    return {
        "status": "unlinked",
        "telegram_chat_id": clean_chat_id,
        "message": "Telegram-аккаунт успешно отвязан от получения уведомлений.",
    }


@router.post("/telegram/unlink-me")
async def unlink_my_telegram_binding(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    await db.execute(
        delete(UserNotificationChannel).where(
            UserNotificationChannel.user_id == current_user.id,
            UserNotificationChannel.channel_type == "telegram",
        )
    )
    db.add(
        AuditLog(
            actor_user_id=current_user.id,
            event_type="TELEGRAM_ACCOUNT_UNLINKED",
            severity="INFO",
            entity_type="notification_channel",
            entity_id=str(current_user.id),
            description=f"Пользователь {current_user.email} отвязал Telegram-аккаунт",
        )
    )
    await db.commit()
    return {
        "status": "unlinked",
        "message": "Telegram-аккаунт успешно отвязан от получения уведомлений.",
    }


@router.post("/webhook/configure")
async def configure_user_webhook(
    payload: WebhookConfigureRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    existing_res = await db.execute(
        select(UserNotificationChannel).where(
            UserNotificationChannel.user_id == current_user.id,
            UserNotificationChannel.channel_type == "webhook",
        )
    )
    channel = existing_res.scalar_one_or_none()
    if channel:
        channel.destination = payload.webhook_url.strip()
        channel.is_enabled = payload.is_enabled
    else:
        channel = UserNotificationChannel(
            user_id=current_user.id,
            channel_type="webhook",
            destination=payload.webhook_url.strip(),
            is_verified=True,
            is_enabled=payload.is_enabled,
        )
        db.add(channel)
    await db.commit()
    return {"status": "ok", "webhook_url": payload.webhook_url, "is_enabled": payload.is_enabled}


@router.put("/pvz-settings", response_model=UserProfileOut)
async def update_user_pvz_settings(
    payload: UpdatePvzSettingsRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserProfileOut:
    """
    Сохраняет настройки региона и ПВЗ пользователя для Wildberries.
    """
    current_settings = {"wb": dict((current_user.pvz_settings or {}).get("wb") or {})}
    if payload.wb is not None:
        current_settings["wb"] = {
            "region_code": payload.wb.region_code,
            "custom_dest": payload.wb.custom_dest,
            "pvz_address": (payload.wb.pvz_address or "").strip(),
        }
    current_user.pvz_settings = current_settings
    current_user.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(current_user)
    return await build_user_profile(db, current_user)
