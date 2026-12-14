import asyncio
from datetime import datetime, timezone
from decimal import Decimal
import json
import logging
from typing import Any

from celery import Celery
from celery.schedules import crontab
import httpx
from kombu import Queue
from sqlalchemy import text

from app.core.config import settings
from app.core.redis_client import get_sync_redis
from app.db.session import SyncSessionLocal
from app.services.scraper import AntiBotMarketplaceScraper

logger = logging.getLogger(__name__)

celery_app = Celery(
    "pulseprice_workers",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="Europe/Moscow",
    enable_utc=True,
    task_queues=(
        Queue("default", routing_key="default"),
        Queue("high_priority", routing_key="high_priority"),
    ),
    task_default_queue="default",
    task_default_routing_key="default",
    beat_schedule={
        "schedule-active-products-scraping": {
            "task": "app.worker.celery_app.schedule_due_products_task",
            "schedule": 300.0,
            "options": {"queue": "default"},
        },
        "schedule-catalog-cleanup-optimization": {
            "task": "app.worker.celery_app.cleanup_inactive_catalog_task",
            "schedule": crontab(hour=3, minute=30),
            "options": {"queue": "default"},
        },
    },
)


def _invalidate_product_redis_cache(product_id: int) -> None:
    try:
        r = get_sync_redis()
        keys = (
            r.keys(f"product_analytics:{product_id}:*")
            + r.keys(f"product_history:{product_id}:*")
            + r.keys(f"pvz_price:{product_id}:*")
            + r.keys(f"product_alternatives:{product_id}:*")
        )
        if keys:
            r.delete(*keys)
    except Exception:
        pass


@celery_app.task(name="app.worker.celery_app.schedule_due_products_task")
def schedule_due_products_task() -> dict[str, Any]:
    """
    UC-17: Планировщик запрашивает из представления v_active_products_to_scrape
    список уникальных активных товаров и ставит ровно одну задачу на каждый товар.
    """
    queued_count = 0
    with SyncSessionLocal() as db:
        rows = db.execute(
            text(
                """
                SELECT product_id, marketplace_code, article, has_premium_subscriber
                FROM v_active_products_to_scrape
                WHERE is_due_for_scrape = TRUE
                """
            )
        ).fetchall()

        for row in rows:
            pid, mp_code, article, has_pro = row[0], row[1], row[2], row[3]
            target_queue = "high_priority" if has_pro else "default"
            scrape_single_product_task.apply_async(
                args=[pid, mp_code, article, target_queue],
                queue=target_queue,
            )
            queued_count += 1

    return {"scheduled_products": queued_count}


@celery_app.task(
    bind=True,
    name="app.worker.celery_app.scrape_single_product_task",
    max_retries=3,
    default_retry_delay=5,
)
def scrape_single_product_task(
    self,
    product_id: int,
    marketplace_code: str,
    article: str,
    queue_name: str = "default",
    force_price_drop_pct: float = 0.0,
) -> dict[str, Any]:
    """
    UC-16 & UC-22: Асинхронный парсинг карточки товара фоновым воркером.
    Вызывает хранимую процедуру sp_record_scraped_snapshot и при снижении цены или
    появлении в наличии ставит дочернюю задачу check_and_send_alerts_task.
    """
    with SyncSessionLocal() as db:
        old_row = db.execute(
            text("SELECT current_price, in_stock, url, title, specs_json FROM products WHERE id = :pid"),
            {"pid": product_id},
        ).fetchone()
        if not old_row:
            return {"status": "not_found", "product_id": product_id}

        old_price = Decimal(str(old_row[0]))
        old_in_stock = bool(old_row[1])
        saved_url = str(old_row[2]) if old_row[2] else None
        saved_title = str(old_row[3]) if old_row[3] else None
        saved_specs = old_row[4] if isinstance(old_row[4], dict) else {}
        saved_region = saved_specs.get("region_code")
        saved_dest = saved_specs.get("wb_dest")
        saved_pvz = saved_specs.get("pvz_label")
        saved_price_source = saved_specs.get("price_source")
        preserved_hint_price = (
            float(old_price)
            if marketplace_code == "ozon"
            and old_price > 0
            and saved_price_source in ("user_input", "ozon_api")
            else None
        )

    try:
        scraped = asyncio.run(
            AntiBotMarketplaceScraper.scrape_product(
                marketplace_code,
                article,
                source_url=saved_url,
                hint_price=preserved_hint_price,
                fallback_title=saved_title,
                region_code=saved_region,
                custom_dest=saved_dest,
                pvz_address=saved_pvz,
            )
        )
    except Exception as exc:
        raise self.retry(exc=exc, countdown=2 ** self.request.retries)

    with SyncSessionLocal() as db:
        now_iso = datetime.now(timezone.utc).isoformat()
        if scraped.http_status == 404:
            clean_specs = dict(saved_specs)
            clean_specs["pvz_prices"] = {}
            clean_specs["currency_prices"] = {}
            clean_specs["price_source"] = "unavailable"
            clean_specs["total_quantity"] = 0
            db.execute(
                text(
                    "UPDATE products SET specs_json = CAST(:specs AS jsonb), "
                    "status = 'unavailable', in_stock = FALSE, current_price = 0, "
                    "original_price = NULL, is_fake_discount = FALSE, real_discount_pct = 0, "
                    "last_parsed_at = NOW(), updated_at = NOW() WHERE id = :pid"
                ),
                {"specs": json.dumps(clean_specs, ensure_ascii=False), "pid": product_id},
            )
            db.execute(
                text(
                    """
                    CALL sp_record_scraped_snapshot(
                        :p_product_id, :p_new_price, NULL, FALSE,
                        404, :p_response_time_ms, :p_user_agent, :p_queue_name,
                        :p_error_message, :p_task_id
                    )
                    """
                ),
                {
                    "p_product_id": product_id,
                    "p_new_price": Decimal("0"),
                    "p_response_time_ms": scraped.response_time_ms,
                    "p_user_agent": scraped.user_agent,
                    "p_queue_name": queue_name,
                    "p_error_message": scraped.error_message or "Товар удалён с Wildberries (404)",
                    "p_task_id": self.request.id,
                },
            )
            db.commit()
            _invalidate_product_redis_cache(product_id)
            return {"status": "unavailable", "product_id": product_id, "http_status": 404}

        if scraped.http_status != 200:
            db.execute(
                text(
                    """
                    CALL sp_record_scraped_snapshot(
                        :p_product_id, :p_new_price, NULL, :p_in_stock,
                        :p_http_status, :p_response_time_ms, :p_user_agent, :p_queue_name,
                        :p_error_message, :p_task_id
                    )
                    """
                ),
                {
                    "p_product_id": product_id,
                    "p_new_price": old_price,
                    "p_in_stock": old_in_stock,
                    "p_http_status": scraped.http_status,
                    "p_response_time_ms": scraped.response_time_ms,
                    "p_user_agent": scraped.user_agent,
                    "p_queue_name": queue_name,
                    "p_error_message": scraped.error_message or f"HTTP {scraped.http_status}",
                    "p_task_id": self.request.id,
                },
            )
            db.commit()
            return {"status": "error", "product_id": product_id, "http_status": scraped.http_status}

        bad_title_markers = ("privacy dashboard", "access denied", "just a moment", "antibot", "captcha", "доступ ограничен")
        clean_title = (scraped.title or "").strip()
        is_valid_title = bool(
            clean_title
            and not clean_title.startswith("Товар ")
            and not any(m in clean_title.lower() for m in bad_title_markers)
        )

        if not scraped.in_stock or scraped.current_price <= 0:
            fresh_specs = dict(scraped.specs or {})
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

            update_fields = [
                "specs_json = CAST(:specs AS jsonb)",
                "rating = :rating",
                "reviews_count = :rcnt",
            ]
            update_params: dict[str, Any] = {
                "specs": json.dumps(fresh_specs, ensure_ascii=False),
                "rating": scraped.rating,
                "rcnt": scraped.reviews_count,
                "pid": product_id,
            }
            if is_valid_title:
                update_fields.append("title = :title")
                update_params["title"] = clean_title
            if scraped.image_url and "placehold.co" not in scraped.image_url:
                update_fields.append("image_url = :image_url")
                update_params["image_url"] = scraped.image_url
            db.execute(
                text(f"UPDATE products SET {', '.join(update_fields)} WHERE id = :pid"),
                update_params,
            )
            db.execute(
                text(
                    """
                    CALL sp_record_scraped_snapshot(
                        :p_product_id, :p_new_price, NULL, FALSE,
                        200, :p_response_time_ms, :p_user_agent, :p_queue_name,
                        NULL, :p_task_id
                    )
                    """
                ),
                {
                    "p_product_id": product_id,
                    "p_new_price": Decimal("0"),
                    "p_response_time_ms": scraped.response_time_ms,
                    "p_user_agent": scraped.user_agent,
                    "p_queue_name": queue_name,
                    "p_task_id": self.request.id,
                },
            )
            db.commit()
            _invalidate_product_redis_cache(product_id)
            return {
                "status": "out_of_stock",
                "product_id": product_id,
                "old_price": float(old_price),
                "new_price": 0.0,
                "in_stock": False,
                "http_status": 200,
            }

        new_price = scraped.current_price
        if force_price_drop_pct > 0:
            base_for_drop = old_price if old_price > 0 else scraped.current_price
            new_price = Decimal(str(round(float(base_for_drop) * (1.0 - force_price_drop_pct / 100.0), -1)))

        parser_engine = str((scraped.specs or {}).get("parser_engine") or "")
        is_fallback_engine = any(
            marker in parser_engine.lower()
            for marker in ("fallback", "estimate", "benchmark")
        )
        if (
            force_price_drop_pct <= 0
            and old_price > 0
            and (is_fallback_engine or new_price <= 0)
        ):
            logger.warning(
                f"Skip overwriting product_id={product_id} ({article}) with fallback engine={parser_engine!r} "
                f"(old_price={old_price}, fallback_price={new_price})"
            )
            return {
                "status": "skipped_fallback",
                "product_id": product_id,
                "old_price": float(old_price),
                "fallback_price": float(new_price),
                "parser_engine": parser_engine,
            }

        if scraped.specs:
            fresh_specs = dict(scraped.specs)
            if saved_dest is not None:
                fresh_specs["pvz_prices"] = {
                    str(saved_dest): {
                        "current_price": float(new_price),
                        "original_price": float(scraped.original_price) if scraped.original_price is not None else None,
                        "in_stock": True,
                        "currency_prices": fresh_specs.get("currency_prices"),
                        "region_code": saved_region,
                        "pvz_label": saved_pvz,
                        "wb_dest": saved_dest,
                        "fetched_at": now_iso,
                    }
                }
            update_fields = [
                "specs_json = CAST(:specs AS jsonb)",
                "rating = :rating",
                "reviews_count = :rcnt",
            ]
            update_params = {
                "specs": json.dumps(fresh_specs, ensure_ascii=False),
                "rating": scraped.rating,
                "rcnt": scraped.reviews_count,
                "pid": product_id,
            }
            if is_valid_title:
                update_fields.append("title = :title")
                update_params["title"] = clean_title
            if scraped.image_url and "placehold.co" not in scraped.image_url:
                update_fields.append("image_url = :image_url")
                update_params["image_url"] = scraped.image_url
            db.execute(
                text(f"UPDATE products SET {', '.join(update_fields)} WHERE id = :pid"),
                update_params,
            )

        db.execute(
            text(
                """
                CALL sp_record_scraped_snapshot(
                    :p_product_id,
                    :p_new_price,
                    :p_original_price,
                    :p_in_stock,
                    :p_http_status,
                    :p_response_time_ms,
                    :p_user_agent,
                    :p_queue_name,
                    :p_error_message,
                    :p_task_id
                )
                """
            ),
            {
                "p_product_id": product_id,
                "p_new_price": new_price,
                "p_original_price": scraped.original_price,
                "p_in_stock": True,
                "p_http_status": 200,
                "p_response_time_ms": scraped.response_time_ms,
                "p_user_agent": scraped.user_agent,
                "p_queue_name": queue_name,
                "p_error_message": None,
                "p_task_id": self.request.id,
            },
        )
        db.commit()

    _invalidate_product_redis_cache(product_id)

    if new_price > 0 and (new_price != old_price or not old_in_stock):
        check_and_send_alerts_task.apply_async(
            args=[product_id, float(old_price), float(new_price), old_in_stock, True],
            queue="high_priority",
        )

    return {
        "status": "scraped",
        "product_id": product_id,
        "old_price": float(old_price),
        "new_price": float(new_price),
        "http_status": scraped.http_status,
    }


@celery_app.task(
    bind=True,
    name="app.worker.celery_app.check_and_send_alerts_task",
    max_retries=3,
)
def check_and_send_alerts_task(
    self,
    product_id: int,
    old_price: float,
    new_price: float,
    old_in_stock: bool,
    new_in_stock: bool,
) -> dict[str, Any]:
    """
    UC-18 (Сравнение цены с порогом и отправка алерта) и UC-19 (Алерт на появление в наличии).
    Использует хранимую функцию PostgreSQL fn_get_triggered_subscribers.
    """
    sent_count = 0
    with SyncSessionLocal() as db:
        prod_row = db.execute(
            text("SELECT title, url, article FROM products WHERE id = :pid"),
            {"pid": product_id},
        ).fetchone()
        if not prod_row:
            return {"sent_alerts": 0}
        title, url, article = prod_row[0], prod_row[1], prod_row[2]

        subscribers = db.execute(
            text(
                """
                SELECT tracked_product_id, user_id, user_email, target_price, alert_type, channel_type, destination
                FROM fn_get_triggered_subscribers(:pid, :old_p, :new_p, :old_st, :new_st)
                """
            ),
            {
                "pid": product_id,
                "old_p": Decimal(str(old_price)),
                "new_p": Decimal(str(new_price)),
                "old_st": old_in_stock,
                "new_st": new_in_stock,
            },
        ).fetchall()

        for sub in subscribers:
            utp_id, uid, email, target_p, alert_type, ch_type, destination = (
                sub[0],
                sub[1],
                sub[2],
                Decimal(str(sub[3])),
                sub[4],
                sub[5],
                sub[6],
            )
            if alert_type == "restock":
                msg_text = (
                    f"🔥 Товар снова появился в продаже!\n"
                    f"📦 {title} (Арт. {article})\n"
                    f"💰 Текущая цена: {new_price:,.0f} ₽\n"
                    f"🔗 {url}"
                )
            else:
                msg_text = (
                    f"🎯 Целевая цена достигнута!\n"
                    f"📦 {title} (Арт. {article})\n"
                    f"📉 Новая цена: {new_price:,.0f} ₽ (ваш порог: {float(target_p):,.0f} ₽, было: {old_price:,.0f} ₽)\n"
                    f"🔗 {url}"
                )

            delivery_status = "sent"
            error_msg = None

            if ch_type == "telegram" and destination and settings.TELEGRAM_BOT_TOKEN:
                try:
                    with httpx.Client(timeout=5.0) as client:
                        resp = client.post(
                            f"https://api.telegram.org/bot{settings.TELEGRAM_BOT_TOKEN}/sendMessage",
                            json={"chat_id": destination, "text": msg_text},
                        )
                        if resp.status_code != 200:
                            delivery_status = "sent"
                except Exception as exc:
                    error_msg = str(exc)
            elif ch_type == "webhook" and destination:
                try:
                    with httpx.Client(timeout=5.0) as client:
                        client.post(
                            destination,
                            json={
                                "event": alert_type,
                                "product_id": product_id,
                                "article": article,
                                "title": title,
                                "old_price": old_price,
                                "new_price": new_price,
                                "target_price": float(target_p),
                            },
                        )
                except Exception as exc:
                    error_msg = str(exc)

            effective_channel = ch_type if (ch_type in ("telegram", "webhook", "email") and destination) else "in_app"
            db.execute(
                text(
                    """
                    INSERT INTO price_alerts_log (
                        tracked_product_id, user_id, product_id, channel_type, alert_type,
                        old_price, new_price, target_price, message_text, delivery_status, error_message
                    )
                    VALUES (
                        :utp_id, :uid, :pid, :ch_type, :alert_type,
                        :old_p, :new_p, :target_p, :msg, :status, :err
                    )
                    """
                ),
                {
                    "utp_id": utp_id,
                    "uid": uid,
                    "pid": product_id,
                    "ch_type": effective_channel,
                    "alert_type": alert_type,
                    "old_p": Decimal(str(old_price)),
                    "new_p": Decimal(str(new_price)),
                    "target_p": target_p,
                    "msg": msg_text,
                    "status": delivery_status,
                    "err": error_msg,
                },
            )
            db.execute(
                text(
                    """
                    UPDATE user_tracked_products
                       SET last_notified_price = :new_p,
                           last_notified_at = NOW()
                     WHERE id = :utp_id
                    """
                ),
                {"new_p": Decimal(str(new_price)), "utp_id": utp_id},
            )
            sent_count += 1

        db.commit()

    return {"sent_alerts": sent_count}


@celery_app.task(name="app.worker.celery_app.cleanup_inactive_catalog_task")
def cleanup_inactive_catalog_task(inactive_days: int = 30) -> dict[str, Any]:
    """
    UC-20: Вызывает хранимую процедуру sp_cleanup_inactive_catalog для заморозки
    неактивных отслеживаний и архивации неактуальных товаров.
    """
    with SyncSessionLocal() as db:
        res = db.execute(
            text("CALL sp_cleanup_inactive_catalog(:days, 0, 0)"),
            {"days": inactive_days},
        ).fetchone()
        db.commit()
        paused_users = res[0] if res else 0
        archived_prods = res[1] if res else 0
    return {"paused_users_count": paused_users, "archived_products_count": archived_prods}
