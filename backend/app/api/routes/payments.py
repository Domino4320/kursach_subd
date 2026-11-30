from decimal import Decimal
import hashlib
import hmac
from typing import Optional
import uuid

from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import get_current_user
from app.db.models import AuditLog, Payment, Role, Subscription, User
from app.db.session import get_db

router = APIRouter(prefix="/payments", tags=["Payments & Subscriptions (UC-10)"])


class CreatePaymentSessionRequest(BaseModel):
    plan_code: str = Field(default="premium", pattern="^premium$")
    duration_days: int = Field(default=30, ge=30, le=365)


class PaymentSessionOut(BaseModel):
    payment_id: int
    external_payment_id: str
    amount: float
    currency: str
    status: str
    checkout_url: str
    emulator_signature: str


class PaymentWebhookPayload(BaseModel):
    external_payment_id: str
    event_status: str = Field(..., pattern="^(succeeded|failed|cancelled)$")
    card_pan_masked: str = Field(default="4276 **** **** 9012")
    failure_reason: Optional[str] = None


def compute_webhook_signature(external_payment_id: str, event_status: str) -> str:
    msg = f"{external_payment_id}:{event_status}".encode("utf-8")
    return hmac.new(
        settings.PAYMENT_WEBHOOK_SECRET.encode("utf-8"),
        msg,
        hashlib.sha256,
    ).hexdigest()


@router.post("/checkout", response_model=PaymentSessionOut, status_code=status.HTTP_201_CREATED)
async def create_payment_session(
    payload: CreatePaymentSessionRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PaymentSessionOut:
    """
    UC-10 (Шаги 1-3): Создает платежную сессию в тестовом платежном шлюзе и возвращает
    одноразовую ссылку для проведения оплаты.
    """
    role_res = await db.execute(select(Role).where(Role.code == "premium"))
    pro_role = role_res.scalar_one()

    months = max(payload.duration_days // 30, 1)
    amount = Decimal(str(round(float(pro_role.monthly_price) * months, 2)))
    ext_id = f"pay_{uuid.uuid4().hex[:16]}"
    checkout_url = f"{settings.FRONTEND_BASE_URL}/checkout/{ext_id}"

    payment = Payment(
        user_id=current_user.id,
        external_payment_id=ext_id,
        plan_code="premium",
        duration_days=payload.duration_days,
        amount=amount,
        currency="RUB",
        status="pending",
        checkout_url=checkout_url,
    )
    db.add(payment)
    await db.commit()
    await db.refresh(payment)

    valid_sig = compute_webhook_signature(ext_id, "succeeded")
    return PaymentSessionOut(
        payment_id=payment.id,
        external_payment_id=ext_id,
        amount=float(amount),
        currency="RUB",
        status=payment.status,
        checkout_url=checkout_url,
        emulator_signature=valid_sig,
    )


@router.get("/session/{external_payment_id}")
async def get_payment_session_info(
    external_payment_id: str,
    db: AsyncSession = Depends(get_db),
) -> dict:
    res = await db.execute(select(Payment).where(Payment.external_payment_id == external_payment_id))
    payment = res.scalar_one_or_none()
    if not payment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Платежная сессия не найдена")

    return {
        "external_payment_id": payment.external_payment_id,
        "amount": float(payment.amount),
        "currency": payment.currency,
        "plan_code": payment.plan_code,
        "duration_days": payment.duration_days,
        "status": payment.status,
        "valid_signature_succeeded": compute_webhook_signature(payment.external_payment_id, "succeeded"),
        "valid_signature_failed": compute_webhook_signature(payment.external_payment_id, "failed"),
    }


@router.post("/webhook")
async def handle_payment_gateway_webhook(
    payload: PaymentWebhookPayload,
    x_webhook_signature: Optional[str] = Header(default=None),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """
    UC-10 (Шаги 5-6 и Исключения 1-2):
    Обрабатывает цифровое подтверждение (Webhook) от платежной системы:
    - Проверяет подпись HMAC-SHA256 (при несовпадении возвращает 403 Security Error и пишет в аудит).
    - При статусе 'succeeded' обновляет запись в таблице payments, а триггер БД trg_upgrade_role_on_payment
      автоматически активирует подписку, меняет роль на 'premium' и увеличивает лимиты!
    """
    res = await db.execute(select(Payment).where(Payment.external_payment_id == payload.external_payment_id))
    payment = res.scalar_one_or_none()
    if not payment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Транзакция не найдена")

    expected_sig = compute_webhook_signature(payload.external_payment_id, payload.event_status)
    if not x_webhook_signature or not hmac.compare_digest(x_webhook_signature, expected_sig):
        payment.webhook_signature_valid = False
        db.add(
            AuditLog(
                actor_user_id=payment.user_id,
                event_type="PAYMENT_WEBHOOK_SIGNATURE_INVALID",
                severity="ERROR",
                entity_type="payment",
                entity_id=payload.external_payment_id,
                description="Отклонен Webhook платежного шлюза: неверная криптографическая подпись HMAC-SHA256",
                details_json={"provided_signature": x_webhook_signature},
            )
        )
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Ошибка безопасности: цифровая подпись Webhook платежного шлюза не прошла проверку (HMAC mismatch)",
        )

    payment.webhook_signature_valid = True

    if payload.event_status == "succeeded":
        payment.status = "succeeded"
        await db.commit()
        return {
            "status": "succeeded",
            "message": "Оплата подтверждена! Триггер БД trg_upgrade_role_on_payment активировал тариф PRO (Premium).",
        }

    payment.status = payload.event_status
    payment.failure_reason = payload.failure_reason or "Отклонено банком-эмитентом (недостаточно средств) или отменено пользователем"
    await db.commit()
    return {
        "status": payload.event_status,
        "message": f"Платеж не выполнен ({payment.failure_reason}). Ваш тариф остался без изменений.",
    }


@router.get("/my-history")
async def get_my_payments(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    stmt = (
        select(Payment)
        .where(Payment.user_id == current_user.id)
        .order_by(Payment.created_at.desc())
    )
    rows = (await db.execute(stmt)).scalars().all()
    return [
        {
            "id": p.id,
            "external_payment_id": p.external_payment_id,
            "plan_code": p.plan_code,
            "duration_days": p.duration_days,
            "amount": float(p.amount),
            "currency": p.currency,
            "status": p.status,
            "failure_reason": p.failure_reason,
            "created_at": p.created_at,
            "paid_at": p.paid_at,
        }
        for p in rows
    ]


@router.post("/cancel-subscription")
async def cancel_my_subscription(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    from datetime import datetime, timedelta, timezone

    now = datetime.now(timezone.utc)
    sub_res = await db.execute(
        select(Subscription)
        .where(
            Subscription.user_id == current_user.id,
            Subscription.status == "active",
        )
        .order_by(Subscription.expires_at.desc())
    )
    active_subs = sub_res.scalars().all()

    if not active_subs and current_user.role.code == "premium":
        demo_sub = Subscription(
            user_id=current_user.id,
            plan_code="premium",
            status="active",
            auto_renew=False,
            started_at=now,
            expires_at=now + timedelta(days=30),
        )
        db.add(demo_sub)
        await db.flush()
        active_subs = [demo_sub]
    else:
        for sub in active_subs:
            sub.auto_renew = False

    expires_until = active_subs[0].expires_at if active_subs else None
    expires_fmt = expires_until.strftime("%d.%m.%Y") if expires_until else "конца оплаченного периода"

    db.add(
        AuditLog(
            actor_user_id=current_user.id,
            event_type="SUBSCRIPTION_AUTORENEW_CANCELLED",
            severity="INFO",
            entity_type="subscription",
            entity_id=str(current_user.id),
            description=f"Пользователь {current_user.email} отключил автопродление подписки PRO (доступ сохраняется до {expires_fmt})",
            details_json={"updated_subscriptions": len(active_subs), "expires_at": expires_until.isoformat() if expires_until else None},
        )
    )
    await db.commit()
    return {
        "status": "auto_renew_disabled",
        "auto_renew": False,
        "expires_at": expires_until,
        "message": (
            f"Автопродление отключено — списаний за следующий месяц не будет. "
            f"Все возможности подписки PRO сохраняются у вас до {expires_fmt}."
        ),
    }
