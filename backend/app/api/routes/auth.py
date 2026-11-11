from typing import Optional
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from jose import JWTError, jwt
from sqlalchemy import func, select, text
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
    User,
    UserNotificationChannel,
    UserSession,
    UserTrackedProduct,
)
from app.db.session import get_db
from app.schemas.auth import (
    AuthTokenResponse,
    LoginRequest,
    RefreshTokenRequest,
    RegisterRequest,
    RoleOut,
    TelegramBindTokenOut,
    TelegramConfirmRequest,
    UserProfileOut,
    WebhookConfigureRequest,
)

router = APIRouter(prefix="/auth", tags=["Auth & Users (UC-01, UC-02, UC-03)"])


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
        is_blocked=user.is_blocked,
        block_reason=user.block_reason,
        tracked_count=tracked_count,
        telegram_linked=tg_linked,
        telegram_chat_id=tg_chat,
        webhook_url=webhook_url,
        last_active_at=user.last_active_at,
        created_at=user.created_at,
    )


@router.post("/register", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
async def register_user(
    payload: RegisterRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> AuthTokenResponse:
    """
    UC-01: Регистрация нового пользователя.
    Проверяет уникальность email, хэширует пароль, присваивает роль 'free' по умолчанию и создает сессию.
    """
    normalized_email = payload.email.lower().strip()
    existing = await db.execute(select(User).where(User.email == normalized_email))
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Пользователь с таким Email уже зарегистрирован в системе",
        )

    role_res = await db.execute(select(Role).where(Role.code == "free"))
    free_role = role_res.scalar_one()

    new_user = User(
        email=normalized_email,
        full_name=payload.full_name.strip(),
        password_hash=get_password_hash(payload.password),
        role_id=free_role.id,
    )
    db.add(new_user)
    await db.flush()

    refresh_token, jti, expires_at = create_refresh_token(new_user.id)
    session_record = UserSession(
        user_id=new_user.id,
        refresh_token_jti=jti,
        user_agent=request.headers.get("user-agent", "unknown"),
        ip_address=request.client.host if request.client else "127.0.0.1",
        expires_at=expires_at,
    )
    db.add(session_record)
    db.add(
        AuditLog(
            actor_user_id=new_user.id,
            event_type="USER_REGISTERED",
            severity="INFO",
            entity_type="user",
            entity_id=str(new_user.id),
            description=f"Зарегистрирован новый пользователь {new_user.email}",
            ip_address=request.client.host if request.client else "127.0.0.1",
        )
    )
    await db.commit()
    await db.refresh(new_user)

    access_token = create_access_token(new_user.id, free_role.code, jti)
    profile = await build_user_profile(db, new_user)
    return AuthTokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in_minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        user=profile,
    )


@router.post("/login", response_model=AuthTokenResponse)
async def login_user(
    payload: LoginRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> AuthTokenResponse:
    """
    UC-02: Аутентификация существующего пользователя.
    Проверяет email, сверяет bcrypt-хэш, проверяет отсутствие блокировки и выдает пару JWT (access + refresh).
    """
    normalized_email = payload.email.lower().strip()
    res = await db.execute(select(User).where(User.email == normalized_email))
    user = res.scalar_one_or_none()

    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Неверный логин (email) или пароль",
        )

    if user.is_blocked:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Ваш аккаунт заблокирован администратором. Причина: {user.block_reason or 'Нарушение правил'}",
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
    await db.execute(text("UPDATE users SET last_active_at = NOW() WHERE id = :uid"), {"uid": user.id})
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
    request: Request,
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


@router.post("/telegram/bind-token", response_model=TelegramBindTokenOut)
async def generate_telegram_bind_token(
    current_user: User = Depends(get_current_user),
) -> TelegramBindTokenOut:
    """
    UC-03 (Шаги 1-2): Генерация временного UUID-токена для привязки Telegram-аккаунта с сохранением в Redis и TTL.
    """
    bind_uuid = str(uuid.uuid4())[:12]
    ttl_seconds = 600  # 10 минут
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
    """
    UC-03 (Шаги 3-5): Валидация UUID через Redis, извлечение user_id и запись telegram_chat_id в БД.
    Этот эндпоинт вызывается как самим Telegram-ботом, так и веб-симулятором бота для тестирования без внешнего телефона.
    """
    redis = get_async_redis()
    redis_key = f"tg_bind:{payload.bind_uuid.strip()}"
    user_id_str = await redis.get(redis_key)
    if not user_id_str:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Неверный или истекший UUID привязки Telegram (TTL истек)",
        )

    user_id = int(user_id_str)
    await redis.delete(redis_key)

    existing_res = await db.execute(
        select(UserNotificationChannel).where(
            UserNotificationChannel.user_id == user_id,
            UserNotificationChannel.channel_type == "telegram",
        )
    )
    channel = existing_res.scalar_one_or_none()
    if channel:
        channel.destination = payload.telegram_chat_id.strip()
        channel.is_enabled = True
        channel.is_verified = True
        channel.channel_metadata = {"username": payload.telegram_username or "telegram_user"}
    else:
        channel = UserNotificationChannel(
            user_id=user_id,
            channel_type="telegram",
            destination=payload.telegram_chat_id.strip(),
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
            entity_id=payload.telegram_chat_id.strip(),
            description=f"Привязан Telegram-аккаунт (chat_id={payload.telegram_chat_id})",
        )
    )
    await db.commit()

    return {
        "status": "linked",
        "user_id": user_id,
        "telegram_chat_id": payload.telegram_chat_id.strip(),
        "message": "Telegram-аккаунт успешно привязан! Теперь вы будете получать мгновенные уведомления о снижении цен.",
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
