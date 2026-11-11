from decimal import Decimal
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.redis_client import cache_delete_pattern, get_async_redis
from app.core.security import require_admin_user
from app.db.models import AuditLog, Product, User
from app.db.session import get_db
from app.services.scraper import AntiBotMarketplaceScraper
from app.worker.celery_app import scrape_single_product_task

router = APIRouter(prefix="/admin", tags=["Admin Panel (UC-23..UC-27)"])


class UserStatusActionRequest(BaseModel):
    action: str = Field(..., pattern="^(block|unblock|revoke_sessions)$")
    reason: Optional[str] = Field(default="Нарушение правил использования сервиса", max_length=500)


class ManualSubscriptionChangeRequest(BaseModel):
    plan_code: str = Field(..., pattern="^(free|premium)$")
    duration_days: int = Field(default=30, ge=1, le=365)
    reason: str = Field(default="Ручное изменение тарифа администратором (компенсация / бонус)", max_length=500)


class ForceReparseRequest(BaseModel):
    product_id: Optional[int] = None
    category_id: Optional[int] = None
    simulate_price_drop_pct: float = Field(
        default=0.0,
        ge=0.0,
        le=50.0,
        description="Опционально: симулировать снижение цены на X% при перепарсинге для демонстрации алертов UC-18",
    )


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
    """
    UC-23 (Шаги 1-2): Запрос списка пользователей с фильтрацией по роли, статусу активности и поиском по email/имени.
    """
    clauses = ["1=1"]
    params: dict[str, Any] = {"limit": page_size, "offset": (page - 1) * page_size}

    if role_code:
        clauses.append("r.code = :role_code")
        params["role_code"] = role_code
    if is_blocked is not None:
        clauses.append("u.is_blocked = :is_blocked")
        params["is_blocked"] = is_blocked
    if search and search.strip():
        clauses.append("(u.email ILIKE :q OR u.full_name ILIKE :q)")
        params["q"] = f"%{search.strip()}%"

    where_sql = " AND ".join(clauses)

    total_res = await db.execute(
        text(
            f"""
            SELECT COUNT(*) FROM users u
            JOIN roles r ON r.id = u.role_id
            WHERE {where_sql}
            """
        ),
        params,
    )
    total = total_res.scalar_one() or 0

    rows = await db.execute(
        text(
            f"""
            SELECT u.id, u.email, u.full_name, u.is_blocked, u.block_reason, u.blocked_at,
                   u.last_active_at, u.created_at,
                   r.code AS role_code, r.name AS role_name, r.max_tracked_products,
                   (SELECT COUNT(*) FROM user_tracked_products utp WHERE utp.user_id = u.id AND utp.is_active = TRUE) AS active_tracked_count,
                   (SELECT COUNT(*) FROM user_sessions us WHERE us.user_id = u.id AND us.is_revoked = FALSE) AS active_sessions_count
            FROM users u
            JOIN roles r ON r.id = u.role_id
            WHERE {where_sql}
            ORDER BY u.id ASC
            LIMIT :limit OFFSET :offset
            """
        ),
        params,
    )
    return {
        "items": [dict(r) for r in rows.mappings().all()],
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
    """
    UC-23 (Шаги 3-5 и Исключение):
    Блокировка / разблокировка / принудительный сброс сессии пользователя.
    При блокировке автоматически срабатывает триггер БД trg_enforce_user_block, который
    отзывает все JWT-сессии пользователя и останавливает активный парсинг товаров,
    которые отслеживал только этот пользователь!
    """
    target_res = await db.execute(select(User).where(User.id == target_user_id))
    target = target_res.scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Пользователь не найден")

    # Исключение UC-23: Администратор пытается заблокировать самого себя или другого администратора
    if target.id == admin_user.id or target.role.code == "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Операция отклонена: нельзя заблокировать самого себя или другого администратора с равными правами",
        )

    if payload.action == "block":
        target.is_blocked = True
        target.block_reason = payload.reason or "Заблокирован администратором"
        await db.commit()
        return {
            "status": "blocked",
            "user_id": target.id,
            "message": "Пользователь заблокирован. Триггер БД trg_enforce_user_block отозвал его JWT-сессии и остановил парсинг эксклюзивных товаров.",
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

    # revoke_sessions
    await db.execute(
        text("UPDATE user_sessions SET is_revoked = TRUE WHERE user_id = :uid AND is_revoked = FALSE"),
        {"uid": target.id},
    )
    db.add(
        AuditLog(
            actor_user_id=admin_user.id,
            event_type="USER_SESSIONS_REVOKED",
            severity="WARNING",
            entity_type="user",
            entity_id=str(target.id),
            description=f"Принудительно сброшены все активные сессии пользователя {target.email}",
        )
    )
    await db.commit()
    return {"status": "sessions_revoked", "user_id": target.id, "message": "Все активные сессии пользователя сброшены."}


@router.get("/finance")
async def admin_get_financial_analytics(
    period: str = Query(default="month", pattern="^(day|month|year|all)$"),
    admin_user: User = Depends(require_admin_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """
    UC-24 (Шаги 1-2): Просмотр финансовой аналитики и управления подписками.
    Использует представление БД v_admin_financial_metrics.
    """
    view_res = await db.execute(text("SELECT * FROM v_admin_financial_metrics"))
    summary = dict(view_res.mappings().first())

    interval_map = {
        "day": "1 day",
        "month": "30 days",
        "year": "365 days",
        "all": "3650 days",
    }
    interval_str = interval_map[period]

    payments_res = await db.execute(
        text(
            """
            SELECT pay.id, pay.external_payment_id, pay.user_id, u.email AS user_email,
                   pay.plan_code, pay.duration_days, pay.amount, pay.currency,
                   pay.status, pay.webhook_signature_valid, pay.failure_reason,
                   pay.created_at, pay.paid_at
            FROM payments pay
            JOIN users u ON u.id = pay.user_id
            WHERE pay.created_at >= NOW() - (:interv)::INTERVAL
            ORDER BY pay.created_at DESC
            LIMIT 50
            """
        ),
        {"interv": interval_str},
    )

    subs_res = await db.execute(
        text(
            """
            SELECT s.id, s.user_id, u.email AS user_email, s.plan_code, s.status,
                   s.started_at, s.expires_at, s.granted_by_admin_id, s.admin_comment
            FROM subscriptions s
            JOIN users u ON u.id = s.user_id
            ORDER BY s.created_at DESC
            LIMIT 30
            """
        )
    )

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
        "payments": [dict(r) for r in payments_res.mappings().all()],
        "subscriptions": [dict(r) for r in subs_res.mappings().all()],
    }


@router.post("/users/{target_user_id}/subscription")
async def admin_manual_change_subscription(
    target_user_id: int,
    payload: ManualSubscriptionChangeRequest,
    admin_user: User = Depends(require_admin_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """
    UC-24 (Шаги 3-4): Ручное изменение тарифного плана конкретного пользователя администратором.
    Вызывает хранимую процедуру PostgreSQL sp_admin_grant_subscription с фиксацией в audit_logs.
    """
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
        "message": f"Хранимая процедура sp_admin_grant_subscription успешно перевела пользователя на тариф '{payload.plan_code}'.",
    }


@router.get("/health-dashboard")
async def admin_scraper_health_dashboard(
    admin_user: User = Depends(require_admin_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """
    UC-25: Мониторинг состояния парсеров и очередей задач (Worker & Scraper Health Check).
    Использует представления БД v_scraper_health_dashboard и v_active_products_to_scrape.
    """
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

    recent_jobs_res = await db.execute(
        text(
            """
            SELECT sjl.id, sjl.product_id, p.article, p.title AS product_title,
                   m.code AS marketplace_code, sjl.queue_name, sjl.http_status,
                   sjl.response_time_ms, sjl.is_antibot_block, sjl.user_agent,
                   sjl.error_message, sjl.created_at
            FROM scraping_jobs_log sjl
            JOIN marketplaces m ON m.id = sjl.marketplace_id
            LEFT JOIN products p ON p.id = sjl.product_id
            ORDER BY sjl.created_at DESC
            LIMIT 30
            """
        )
    )

    # Проверяем длину очередей Celery в Redis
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
        "recent_scraping_jobs": [dict(r) for r in recent_jobs_res.mappings().all()],
    }


@router.get("/audit-logs")
async def admin_get_audit_logs(
    severity: Optional[str] = Query(default=None, pattern="^(INFO|WARNING|ERROR|CRITICAL)$"),
    event_type: Optional[str] = Query(default=None),
    entity_id: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    admin_user: User = Depends(require_admin_user),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    """
    UC-26: Просмотр журнала аудита и логов ошибок с фильтрацией по уровню критичности, типу события и сущности.
    """
    clauses = ["1=1"]
    params: dict[str, Any] = {"limit": limit}

    if severity:
        clauses.append("al.severity = :severity")
        params["severity"] = severity
    if event_type and event_type.strip():
        clauses.append("al.event_type ILIKE :ev")
        params["ev"] = f"%{event_type.strip()}%"
    if entity_id and entity_id.strip():
        clauses.append("al.entity_id = :ent_id")
        params["ent_id"] = entity_id.strip()

    where_sql = " AND ".join(clauses)
    rows = await db.execute(
        text(
            f"""
            SELECT al.id, al.actor_user_id, u.email AS actor_email,
                   al.event_type, al.severity, al.entity_type, al.entity_id,
                   al.description, al.details_json, al.ip_address, al.created_at
            FROM audit_logs al
            LEFT JOIN users u ON u.id = al.actor_user_id
            WHERE {where_sql}
            ORDER BY al.created_at DESC
            LIMIT :limit
            """
        ),
        params,
    )
    return [dict(r) for r in rows.mappings().all()]


@router.post("/force-reparse")
async def admin_force_reparse_and_flush_cache(
    payload: ForceReparseRequest,
    admin_user: User = Depends(require_admin_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """
    UC-27: Ручной запуск перепарсинга и сброс кэша.
    1. Выбирает товар или категорию товаров.
    2. Очищает сохраненный кэш аналитики и истории цен в Redis.
    3. Ставит задачу в приоритетную очередь 'high_priority' И мгновенно выполняет обновление,
       чтобы администратор сразу увидел пересчитанные данные и новую точку цены.
    """
    query = select(Product)
    if payload.product_id:
        query = query.where(Product.id == payload.product_id)
    elif payload.category_id:
        query = query.where(Product.category_id == payload.category_id)
    else:
        query = query.where(Product.status == "active").limit(5)

    res = await db.execute(query)
    products = res.scalars().all()
    if not products:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Товары для перепарсинга не найдены")

    reparsed_items = []
    flushed_keys = 0

    for prod in products:
        # Шаг 3: Инвалидируем кэш аналитики и цен в Redis
        flushed_keys += await cache_delete_pattern(f"product_analytics:{prod.id}:*")
        flushed_keys += await cache_delete_pattern(f"product_history:{prod.id}:*")

        # Ставим задачу в приоритетную очередь Celery high_priority (Шаг 2)
        try:
            scrape_single_product_task.apply_async(
                args=[prod.id, prod.marketplace.code, prod.article, "high_priority", payload.simulate_price_drop_pct],
                queue="high_priority",
            )
        except Exception:
            pass

        # И синхронно обновляем точку в БД, чтобы UI сразу получил свежий срез (Шаг 4)
        scraped = await AntiBotMarketplaceScraper.scrape_product(prod.marketplace.code, prod.article)
        new_price = scraped.current_price
        if payload.simulate_price_drop_pct > 0:
            new_price = Decimal(
                str(round(float(prod.current_price) * (1.0 - payload.simulate_price_drop_pct / 100.0), -1))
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
                "p_in_stock": scraped.in_stock,
                "p_http_status": scraped.http_status,
                "p_response_time_ms": scraped.response_time_ms,
                "p_user_agent": scraped.user_agent,
            },
        )
        reparsed_items.append(
            {
                "product_id": prod.id,
                "article": prod.article,
                "title": prod.title,
                "new_price": float(new_price),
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
            description=f"Выполнен принудительный перепарсинг ({len(reparsed_items)} шт.) и сброс Redis-кэша",
            details_json={"reparsed_count": len(reparsed_items), "flushed_redis_keys": flushed_keys},
        )
    )
    await db.commit()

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
    """
    Позволяет администратору вручную запустить хранимую процедуру оптимизации каталога sp_cleanup_inactive_catalog (UC-20).
    """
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


@router.get("/db-objects-summary")
async def admin_get_database_objects_introspection(
    admin_user: User = Depends(require_admin_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """
    Специальный эндпоинт для демонстрации на защите курсовой по СУБД:
    возвращает живую интроспекцию системного каталога PostgreSQL (pg_tables, pg_trigger, pg_proc, pg_views).
    """
    tables_res = await db.execute(
        text(
            """
            SELECT tablename
            FROM pg_tables
            WHERE schemaname = 'public'
            ORDER BY tablename
            """
        )
    )
    triggers_res = await db.execute(
        text(
            """
            SELECT tgname AS trigger_name, relname AS table_name
            FROM pg_trigger t
            JOIN pg_class c ON c.oid = t.tgrelid
            JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname = 'public' AND NOT t.tgisinternal
            ORDER BY tgname
            """
        )
    )
    routines_res = await db.execute(
        text(
            """
            SELECT proname AS routine_name,
                   CASE prokind WHEN 'p' THEN 'PROCEDURE' ELSE 'FUNCTION' END AS kind
            FROM pg_proc p
            JOIN pg_namespace n ON n.oid = p.pronamespace
            WHERE n.nspname = 'public'
            ORDER BY prokind, proname
            """
        )
    )
    views_res = await db.execute(
        text(
            """
            SELECT viewname
            FROM pg_views
            WHERE schemaname = 'public'
            ORDER BY viewname
            """
        )
    )
    return {
        "tables": [r[0] for r in tables_res.fetchall()],
        "triggers": [dict(r) for r in triggers_res.mappings().all()],
        "routines": [dict(r) for r in routines_res.mappings().all()],
        "views": [r[0] for r in views_res.fetchall()],
    }
