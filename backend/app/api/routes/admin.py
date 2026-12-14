from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.redis_client import cache_delete_pattern, get_async_redis
from app.core.security import require_admin_user
from app.db.models import (
    AuditLog,
    Marketplace,
    Payment,
    Product,
    Role,
    ScrapingJobsLog,
    Subscription,
    User,
    UserSession,
    UserTrackedProduct,
)
from app.db.session import get_db
from app.services.scraper import AntiBotMarketplaceScraper
from app.worker.celery_app import check_and_send_alerts_task

router = APIRouter(prefix="/admin", tags=["Admin Panel"])


class UserStatusActionRequest(BaseModel):
    action: str = Field(..., pattern="^(block|unblock|revoke_sessions)$")
    reason: Optional[str] = Field(default="Нарушение правил использования сервиса", max_length=500)


class ManualSubscriptionChangeRequest(BaseModel):
    plan_code: str = Field(..., pattern="^(free|premium)$")
    duration_days: int = Field(default=30, ge=1, le=365)
    reason: str = Field(default="Изменение тарифного плана администратором", max_length=500)


class ForceReparseRequest(BaseModel):
    product_id: Optional[int] = None
    category_id: Optional[int] = None
    simulate_price_drop_pct: float = Field(default=0.0, ge=0.0, le=50.0)


@router.get("/users")
async def admin_list_users(
    role_code: Optional[str] = Query(default=None),
    is_blocked: Optional[bool] = Query(default=None),
    search: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    admin_user: User = Depends(require_admin_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    stmt = select(User).join(Role, User.role_id == Role.id)

    if role_code:
        stmt = stmt.where(Role.code == role_code)
    if is_blocked is not None:
        stmt = stmt.where(User.is_blocked == is_blocked)
    if search and search.strip():
        q = f"%{search.strip()}%"
        stmt = stmt.where(or_(User.email.ilike(q), User.full_name.ilike(q)))

    count_stmt = select(func.count()).select_from(stmt.subquery())
    total = (await db.execute(count_stmt)).scalar_one() or 0

    users = (
        await db.execute(
            stmt.order_by(User.id.asc()).limit(page_size).offset((page - 1) * page_size)
        )
    ).scalars().all()

    items = []
    for u in users:
        tracked_cnt = (
            await db.execute(
                select(func.count(UserTrackedProduct.id)).where(
                    UserTrackedProduct.user_id == u.id,
                    UserTrackedProduct.is_active.is_(True),
                )
            )
        ).scalar_one() or 0

        sess_cnt = (
            await db.execute(
                select(func.count(UserSession.id)).where(
                    UserSession.user_id == u.id,
                    UserSession.is_revoked.is_(False),
                )
            )
        ).scalar_one() or 0

        items.append(
            {
                "id": u.id,
                "email": u.email,
                "full_name": u.full_name,
                "is_email_verified": u.is_email_verified,
                "is_blocked": u.is_blocked,
                "block_reason": u.block_reason,
                "blocked_at": u.blocked_at,
                "last_active_at": u.last_active_at,
                "created_at": u.created_at,
                "role_code": u.role.code,
                "role_name": u.role.name,
                "max_tracked_products": u.role.max_tracked_products,
                "active_tracked_count": tracked_cnt,
                "active_sessions_count": sess_cnt,
            }
        )

    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.post("/users/{target_user_id}/status")
async def admin_change_user_status(
    target_user_id: int,
    payload: UserStatusActionRequest,
    admin_user: User = Depends(require_admin_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    target_res = await db.execute(select(User).where(User.id == target_user_id))
    target = target_res.scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Пользователь не найден")

    if target.id == admin_user.id or target.role.code == "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Нельзя заблокировать самого себя или другого администратора",
        )

    if payload.action == "block":
        target.is_blocked = True
        target.block_reason = payload.reason or "Заблокирован администратором"
        await db.commit()
        return {
            "status": "blocked",
            "user_id": target.id,
            "message": f"Пользователь {target.email} заблокирован, активные сессии отозваны.",
        }

    if payload.action == "unblock":
        target.is_blocked = False
        target.block_reason = None
        target.blocked_at = None
        db.add(
            AuditLog(
                actor_user_id=admin_user.id,
                event_type="USER_UNBLOCKED",
                severity="INFO",
                entity_type="user",
                entity_id=str(target.id),
                description=f"Администратор разблокировал пользователя {target.email}",
            )
        )
        await db.commit()
        return {"status": "unblocked", "user_id": target.id, "message": "Пользователь разблокирован."}

    await db.execute(
        update(UserSession)
        .where(UserSession.user_id == target.id, UserSession.is_revoked.is_(False))
        .values(is_revoked=True)
    )
    db.add(
        AuditLog(
            actor_user_id=admin_user.id,
            event_type="USER_SESSIONS_REVOKED",
            severity="WARNING",
            entity_type="user",
            entity_id=str(target.id),
            description=f"Принудительно завершены все сессии пользователя {target.email}",
        )
    )
    await db.commit()
    return {"status": "sessions_revoked", "user_id": target.id, "message": "Активные сессии пользователя завершены."}


@router.get("/finance")
async def admin_get_financial_analytics(
    period: str = Query(default="month", pattern="^(day|month|year|all)$"),
    admin_user: User = Depends(require_admin_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    view_res = await db.execute(text("SELECT * FROM v_admin_financial_metrics"))
    summary = dict(view_res.mappings().first())

    days_map = {"day": 1, "month": 30, "year": 365, "all": 3650}
    cutoff = datetime.now(timezone.utc) - timedelta(days=days_map[period])

    pay_stmt = (
        select(Payment, User.email)
        .join(User, Payment.user_id == User.id)
        .where(Payment.created_at >= cutoff)
        .order_by(Payment.created_at.desc())
        .limit(50)
    )
    pay_rows = (await db.execute(pay_stmt)).all()

    sub_stmt = (
        select(Subscription, User.email)
        .join(User, Subscription.user_id == User.id)
        .order_by(Subscription.created_at.desc())
        .limit(30)
    )
    sub_rows = (await db.execute(sub_stmt)).all()

    return {
        "period": period,
        "summary": {
            "total_revenue_rub": float(summary["total_revenue_rub"]),
            "revenue_30d_rub": float(summary["revenue_30d_rub"]),
            "succeeded_payments_count": int(summary["succeeded_payments_count"]),
            "failed_payments_count": int(summary["failed_payments_count"]),
            "total_users_count": int(summary["total_users_count"]),
            "active_premium_users": int(summary["active_premium_users"]),
            "free_users_count": int(summary["free_users_count"]),
            "premium_conversion_pct": float(summary["premium_conversion_pct"] or 0.0),
        },
        "payments": [
            {
                "id": pay.id,
                "external_payment_id": pay.external_payment_id,
                "user_id": pay.user_id,
                "user_email": email,
                "plan_code": pay.plan_code,
                "duration_days": pay.duration_days,
                "amount": float(pay.amount),
                "currency": pay.currency,
                "status": pay.status,
                "webhook_signature_valid": pay.webhook_signature_valid,
                "failure_reason": pay.failure_reason,
                "created_at": pay.created_at,
                "paid_at": pay.paid_at,
            }
            for pay, email in pay_rows
        ],
        "subscriptions": [
            {
                "id": sub.id,
                "user_id": sub.user_id,
                "user_email": email,
                "plan_code": sub.plan_code,
                "status": sub.status,
                "started_at": sub.started_at,
                "expires_at": sub.expires_at,
                "granted_by_admin_id": sub.granted_by_admin_id,
                "admin_comment": sub.admin_comment,
            }
            for sub, email in sub_rows
        ],
    }


@router.post("/users/{target_user_id}/subscription")
async def admin_manual_change_subscription(
    target_user_id: int,
    payload: ManualSubscriptionChangeRequest,
    admin_user: User = Depends(require_admin_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    await db.execute(
        text("CALL sp_admin_grant_subscription(:admin_id, :target_id, :plan_code, :days, :reason)"),
        {
            "admin_id": admin_user.id,
            "target_id": target_user_id,
            "plan_code": payload.plan_code,
            "days": payload.duration_days,
            "reason": payload.reason,
        },
    )
    await db.commit()
    return {
        "status": "updated",
        "target_user_id": target_user_id,
        "new_plan": payload.plan_code,
        "duration_days": payload.duration_days,
        "message": f"Тариф пользователя успешно изменен на «{payload.plan_code.upper()}».",
    }


@router.get("/health-dashboard")
async def admin_scraper_health_dashboard(
    admin_user: User = Depends(require_admin_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    mp_health_res = await db.execute(text("SELECT * FROM v_scraper_health_dashboard ORDER BY marketplace_id ASC"))
    mp_metrics = [dict(r) for r in mp_health_res.mappings().all()]

    due_res = await db.execute(
        text(
            """
            SELECT
                COUNT(*) AS total_active_tracked_products,
                COUNT(*) FILTER (WHERE is_due_for_scrape = TRUE) AS due_for_scrape_count
            FROM v_active_products_to_scrape
            """
        )
    )
    due_row = due_res.mappings().first()

    jobs_stmt = (
        select(ScrapingJobsLog, Marketplace.code, Product.article, Product.title)
        .join(Marketplace, ScrapingJobsLog.marketplace_id == Marketplace.id)
        .outerjoin(Product, ScrapingJobsLog.product_id == Product.id)
        .order_by(ScrapingJobsLog.created_at.desc())
        .limit(30)
    )
    jobs_rows = (await db.execute(jobs_stmt)).all()

    default_q_len = 0
    high_q_len = 0
    try:
        r = get_async_redis()
        default_q_len = await r.llen("default")
        high_q_len = await r.llen("high_priority")
    except Exception:
        pass

    total_24h = sum(int(m["total_requests_24h"]) for m in mp_metrics)
    failed_24h = sum(int(m["failed_requests_24h"]) for m in mp_metrics)
    antibot_24h = sum(int(m["antibot_blocks_24h"]) for m in mp_metrics)

    return {
        "queues": {
            "default_queue_pending": default_q_len,
            "high_priority_queue_pending": high_q_len,
            "products_due_for_update": int(due_row["due_for_scrape_count"] or 0),
            "total_active_tracked_products": int(due_row["total_active_tracked_products"] or 0),
        },
        "totals_24h": {
            "total_requests": total_24h,
            "failed_jobs": failed_24h,
            "antibot_blocks": antibot_24h,
        },
        "marketplaces_health": mp_metrics,
        "recent_scraping_jobs": [
            {
                "id": sjl.id,
                "product_id": sjl.product_id,
                "article": article,
                "product_title": title,
                "marketplace_code": mp_code,
                "queue_name": sjl.queue_name,
                "http_status": sjl.http_status,
                "response_time_ms": sjl.response_time_ms,
                "is_antibot_block": sjl.is_antibot_block,
                "user_agent": sjl.user_agent,
                "error_message": sjl.error_message,
                "created_at": sjl.created_at,
            }
            for sjl, mp_code, article, title in jobs_rows
        ],
    }


@router.get("/audit-logs")
async def admin_get_audit_logs(
    severity: Optional[str] = Query(default=None, pattern="^(INFO|WARNING|ERROR|CRITICAL)$"),
    event_type: Optional[str] = Query(default=None),
    entity_id: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    admin_user: User = Depends(require_admin_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    stmt = select(AuditLog, User.email).outerjoin(User, AuditLog.actor_user_id == User.id)

    if severity:
        stmt = stmt.where(AuditLog.severity == severity)
    if event_type and event_type.strip():
        stmt = stmt.where(AuditLog.event_type.ilike(f"%{event_type.strip()}%"))
    if entity_id and entity_id.strip():
        stmt = stmt.where(AuditLog.entity_id == entity_id.strip())

    count_stmt = select(func.count()).select_from(stmt.subquery())
    total = (await db.execute(count_stmt)).scalar_one() or 0
    total_pages = max(1, (total + page_size - 1) // page_size)
    safe_page = min(page, total_pages)

    rows = (
        await db.execute(
            stmt.order_by(AuditLog.created_at.desc())
            .limit(page_size)
            .offset((safe_page - 1) * page_size)
        )
    ).all()
    return {
        "items": [
            {
                "id": al.id,
                "actor_user_id": al.actor_user_id,
                "actor_email": email,
                "event_type": al.event_type,
                "severity": al.severity,
                "entity_type": al.entity_type,
                "entity_id": al.entity_id,
                "description": al.description,
                "details_json": al.details_json,
                "ip_address": al.ip_address,
                "created_at": al.created_at,
            }
            for al, email in rows
        ],
        "total": total,
        "page": safe_page,
        "page_size": page_size,
        "total_pages": total_pages,
    }


@router.post("/force-reparse")
async def admin_force_reparse_and_flush_cache(
    payload: ForceReparseRequest,
    admin_user: User = Depends(require_admin_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    query = select(Product)
    if payload.product_id:
        query = query.where(Product.id == payload.product_id)
    elif payload.category_id:
        query = query.where(Product.category_id == payload.category_id)
    else:
        query = query.where(Product.status == "active").limit(10)

    res = await db.execute(query)
    products = res.scalars().all()
    if not products:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Товары для обновления не найдены")

    reparsed_items = []
    flushed_keys = 0
    alert_events: list[tuple[int, float, float, bool, bool]] = []

    for prod in products:
        flushed_keys += await cache_delete_pattern(f"product_analytics:{prod.id}:*")
        flushed_keys += await cache_delete_pattern(f"product_history:{prod.id}:*")
        flushed_keys += await cache_delete_pattern(f"pvz_price:{prod.id}:*")
        flushed_keys += await cache_delete_pattern(f"product_alternatives:{prod.id}:*")

        old_price = prod.current_price
        old_in_stock = bool(prod.in_stock)
        saved_specs = prod.specs_json if isinstance(prod.specs_json, dict) else {}
        saved_region = saved_specs.get("region_code")
        saved_dest = saved_specs.get("wb_dest")
        saved_pvz = saved_specs.get("pvz_label")

        scraped = await AntiBotMarketplaceScraper.scrape_product(
            prod.marketplace.code,
            prod.article,
            source_url=prod.url,
            fallback_title=prod.title,
            region_code=saved_region,
            custom_dest=saved_dest,
            pvz_address=saved_pvz,
        )
        now_dt = datetime.now(timezone.utc)
        now_iso = now_dt.isoformat()

        if scraped.http_status == 404:
            clean_specs = dict(saved_specs)
            clean_specs["pvz_prices"] = {}
            clean_specs["currency_prices"] = {}
            clean_specs["price_source"] = "unavailable"
            clean_specs["total_quantity"] = 0
            prod.specs_json = clean_specs
            prod.status = "unavailable"
            prod.in_stock = False
            prod.current_price = Decimal("0")
            prod.original_price = None
            prod.is_fake_discount = False
            prod.real_discount_pct = Decimal("0")
            prod.last_parsed_at = now_dt

            await db.execute(
                text(
                    """
                    CALL sp_record_scraped_snapshot(
                        :p_product_id, :p_new_price, :p_original_price, FALSE,
                        404, :p_response_time_ms, :p_user_agent, 'high_priority', :p_err
                    )
                    """
                ),
                {
                    "p_product_id": prod.id,
                    "p_new_price": Decimal("0"),
                    "p_original_price": None,
                    "p_response_time_ms": scraped.response_time_ms,
                    "p_user_agent": scraped.user_agent,
                    "p_err": scraped.error_message or "Товар удалён с Wildberries (404)",
                },
            )
            reparsed_items.append(
                {
                    "product_id": prod.id,
                    "article": prod.article,
                    "title": prod.title,
                    "new_price": 0.0,
                    "in_stock": False,
                    "status": "unavailable",
                    "currency_prices": None,
                    "response_time_ms": scraped.response_time_ms,
                }
            )
            continue

        if scraped.http_status != 200:
            await db.execute(
                text(
                    """
                    CALL sp_record_scraped_snapshot(
                        :p_product_id, :p_new_price, :p_original_price, :p_in_stock,
                        :p_http_status, :p_response_time_ms, :p_user_agent, 'high_priority', :p_err
                    )
                    """
                ),
                {
                    "p_product_id": prod.id,
                    "p_new_price": old_price,
                    "p_original_price": prod.original_price,
                    "p_in_stock": old_in_stock,
                    "p_http_status": scraped.http_status,
                    "p_response_time_ms": scraped.response_time_ms,
                    "p_user_agent": scraped.user_agent,
                    "p_err": scraped.error_message or f"HTTP {scraped.http_status}",
                },
            )
            reparsed_items.append(
                {
                    "product_id": prod.id,
                    "article": prod.article,
                    "title": prod.title,
                    "new_price": float(old_price),
                    "in_stock": old_in_stock,
                    "status": prod.status,
                    "error": scraped.error_message or f"HTTP {scraped.http_status}",
                    "response_time_ms": scraped.response_time_ms,
                }
            )
            continue

        fresh_specs = dict(scraped.specs or {})
        prod.rating = scraped.rating
        prod.reviews_count = scraped.reviews_count
        if scraped.title and not scraped.title.startswith("Товар "):
            prod.title = scraped.title
        if scraped.image_url and "placehold.co" not in scraped.image_url:
            prod.image_url = scraped.image_url

        if not scraped.in_stock or scraped.current_price <= 0:
            fresh_specs["currency_prices"] = {}
            if saved_dest is not None:
                fresh_specs["pvz_prices"] = {
                    str(saved_dest): {
                        "current_price": 0.0,
                        "original_price": None,
                        "in_stock": False,
                        "currency_prices": None,
                        "region_code": saved_region,
                        "pvz_label": saved_pvz,
                        "wb_dest": saved_dest,
                        "fetched_at": now_iso,
                    }
                }
            else:
                fresh_specs["pvz_prices"] = {}
            prod.specs_json = fresh_specs
            prod.in_stock = False
            prod.current_price = Decimal("0")
            prod.original_price = None
            prod.is_fake_discount = False
            prod.real_discount_pct = Decimal("0")
            if prod.status == "unavailable":
                prod.status = "active"
            prod.last_parsed_at = now_dt

            await db.execute(
                text(
                    """
                    CALL sp_record_scraped_snapshot(
                        :p_product_id, :p_new_price, :p_original_price, FALSE,
                        200, :p_response_time_ms, :p_user_agent, 'high_priority', NULL
                    )
                    """
                ),
                {
                    "p_product_id": prod.id,
                    "p_new_price": Decimal("0"),
                    "p_original_price": None,
                    "p_response_time_ms": scraped.response_time_ms,
                    "p_user_agent": scraped.user_agent,
                },
            )
            reparsed_items.append(
                {
                    "product_id": prod.id,
                    "article": prod.article,
                    "title": prod.title,
                    "new_price": 0.0,
                    "in_stock": False,
                    "status": prod.status,
                    "currency_prices": None,
                    "response_time_ms": scraped.response_time_ms,
                }
            )
            continue

        if saved_dest is not None and scraped.current_price > 0:
            fresh_specs["pvz_prices"] = {
                str(saved_dest): {
                    "current_price": float(scraped.current_price),
                    "original_price": float(scraped.original_price) if scraped.original_price is not None else None,
                    "in_stock": True,
                    "currency_prices": fresh_specs.get("currency_prices"),
                    "region_code": saved_region,
                    "pvz_label": saved_pvz,
                    "wb_dest": saved_dest,
                    "fetched_at": now_iso,
                }
            }
        prod.specs_json = fresh_specs
        if prod.status == "unavailable":
            prod.status = "active"

        new_price = scraped.current_price
        if payload.simulate_price_drop_pct > 0:
            base_for_drop = old_price if old_price > 0 else scraped.current_price
            new_price = Decimal(
                str(round(float(base_for_drop) * (1.0 - payload.simulate_price_drop_pct / 100.0), -1))
            )

        await db.execute(
            text(
                """
                CALL sp_record_scraped_snapshot(
                    :p_product_id, :p_new_price, :p_original_price, :p_in_stock,
                    :p_http_status, :p_response_time_ms, :p_user_agent, 'high_priority', NULL
                )
                """
            ),
            {
                "p_product_id": prod.id,
                "p_new_price": new_price,
                "p_original_price": scraped.original_price,
                "p_in_stock": True,
                "p_http_status": 200,
                "p_response_time_ms": scraped.response_time_ms,
                "p_user_agent": scraped.user_agent,
            },
        )
        if new_price > 0 and (new_price != old_price or not old_in_stock):
            alert_events.append((prod.id, float(old_price), float(new_price), old_in_stock, True))
        reparsed_items.append(
            {
                "product_id": prod.id,
                "article": prod.article,
                "title": prod.title,
                "new_price": float(new_price),
                "in_stock": True,
                "status": "active",
                "currency_prices": fresh_specs.get("currency_prices") if payload.simulate_price_drop_pct <= 0 else None,
                "response_time_ms": scraped.response_time_ms,
            }
        )

    db.add(
        AuditLog(
            actor_user_id=admin_user.id,
            event_type="ADMIN_FORCE_REPARSE_AND_CACHE_FLUSH",
            severity="INFO",
            entity_type="catalog",
            entity_id=str(payload.product_id or payload.category_id or "batch"),
            description=f"Принудительное обновление данных ({len(reparsed_items)} шт.) и очистка кэша",
            details_json={"reparsed_count": len(reparsed_items), "flushed_redis_keys": flushed_keys},
        )
    )
    await db.commit()

    for pid, op_val, np_val, o_stk, n_stk in alert_events:
        try:
            check_and_send_alerts_task.apply_async(
                args=[pid, op_val, np_val, o_stk, n_stk],
                queue="high_priority",
            )
        except Exception:
            pass

    return {
        "status": "completed",
        "queue": "high_priority",
        "flushed_redis_keys": flushed_keys,
        "reparsed_products": reparsed_items,
    }


@router.post("/optimize-catalog")
async def admin_run_catalog_optimization(
    inactive_days: int = Query(default=30, ge=1, le=365),
    admin_user: User = Depends(require_admin_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    res = await db.execute(
        text("CALL sp_cleanup_inactive_catalog(:days, 0, 0)"),
        {"days": inactive_days},
    )
    row = res.fetchone()
    await db.commit()
    return {
        "status": "optimized",
        "inactive_days_threshold": inactive_days,
        "paused_users_count": row[0] if row else 0,
        "archived_products_count": row[1] if row else 0,
    }
