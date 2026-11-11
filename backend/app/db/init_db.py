import logging
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
import random

from passlib.context import CryptContext
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import AsyncSessionLocal

logger = logging.getLogger(__name__)
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


async def init_database_and_seed() -> None:
    """
    Выполняет инициализацию всех 15 таблиц, 5 триггеров, 4 функций, 3 процедур и 4 представлений
    из SQL-скрипта, а также наполняет демонстрационными данными (пользователи, товары, 60-дневная история цен),
    если база пуста.
    """
    sql_dir = Path("/app/database")
    if not sql_dir.exists():
        sql_dir = Path(__file__).resolve().parents[3] / "database"

    schema_file = sql_dir / "schema_and_objects.sql"
    seed_file = sql_dir / "seed_data.sql"

    async with AsyncSessionLocal() as db:
        if schema_file.exists():
            sql_content = schema_file.read_text(encoding="utf-8")
            conn = await db.connection()
            raw_conn = await conn.get_raw_connection()
            await raw_conn.driver_connection.execute(sql_content)
            await db.commit()
            logger.info("PostgreSQL schema, triggers, functions, procedures, and views initialized.")

        if seed_file.exists():
            seed_content = seed_file.read_text(encoding="utf-8")
            conn = await db.connection()
            raw_conn = await conn.get_raw_connection()
            await raw_conn.driver_connection.execute(seed_content)
            await db.commit()

        await _seed_demo_users_and_catalog(db)


async def _seed_demo_users_and_catalog(db: AsyncSession) -> None:
    res = await db.execute(text("SELECT COUNT(*) FROM users"))
    count = res.scalar_one()
    if count > 0:
        return

    logger.info("Seeding demo users, products, and 60-day price history...")

    admin_hash = pwd_context.hash("Admin123!")
    pro_hash = pwd_context.hash("Premium123!")
    free_hash = pwd_context.hash("User123!")

    await db.execute(
        text(
            """
            INSERT INTO users (email, full_name, password_hash, role_id)
            VALUES
                ('admin@pulseprice.ru', 'Алексей Громов (Root Admin)', :admin_hash, (SELECT id FROM roles WHERE code = 'admin')),
                ('pro@pulseprice.ru',   'Дмитрий Волков (PRO Аналитик)', :pro_hash, (SELECT id FROM roles WHERE code = 'premium')),
                ('free@pulseprice.ru',  'Екатерина Смирнова (Free)',     :free_hash, (SELECT id FROM roles WHERE code = 'free'))
            ON CONFLICT (email) DO NOTHING
            """
        ),
        {"admin_hash": admin_hash, "pro_hash": pro_hash, "free_hash": free_hash},
    )
    await db.commit()

    # Получаем ID пользователей и справочников
    users_map = {
        row[0]: row[1]
        for row in (await db.execute(text("SELECT email, id FROM users"))).fetchall()
    }
    mp_map = {
        row[0]: row[1]
        for row in (await db.execute(text("SELECT code, id FROM marketplaces"))).fetchall()
    }
    cat_map = {
        row[0]: row[1]
        for row in (await db.execute(text("SELECT external_slug, id FROM categories"))).fetchall()
    }

    demo_products = [
        # Наушники (для демонстрации аналогов UC-11 и фейковой скидки UC-14)
        {
            "mp": mp_map["wb"],
            "cat": cat_map["headphones"],
            "article": "149283712",
            "title": "Беспроводные наушники Sony WH-1000XM5 с активным шумоподавлением Black",
            "brand": "Sony",
            "url": "https://www.wildberries.ru/catalog/149283712/detail.aspx",
            "image_url": "https://images.unsplash.com/photo-1618366712010-f4ae9c647dcb?auto=format&fit=crop&w=600&q=80",
            "base_price": 29990,
            "current_price": 30490,
            "original_price": 48990,  # Завышенная зачеркнутая цена -> сработает триггер фейковой скидки!
            "rating": 4.85,
            "reviews_count": 342,
            "slope": -45.0,
        },
        {
            "mp": mp_map["wb"],
            "cat": cat_map["headphones"],
            "article": "183746291",
            "title": "Беспроводные наушники Sennheiser Momentum 4 Wireless ANC Graphite",
            "brand": "Sennheiser",
            "url": "https://www.wildberries.ru/catalog/183746291/detail.aspx",
            "image_url": "https://images.unsplash.com/photo-1505740420928-5e560c06d30e?auto=format&fit=crop&w=600&q=80",
            "base_price": 26500,
            "current_price": 24990,
            "original_price": 28900,
            "rating": 4.92,
            "reviews_count": 518,
            "slope": -60.0,
        },
        {
            "mp": mp_map["wb"],
            "cat": cat_map["headphones"],
            "article": "192837465",
            "title": "Наушники Bose QuietComfort Ultra Headphones Spatial Audio",
            "brand": "Bose",
            "url": "https://www.wildberries.ru/catalog/192837465/detail.aspx",
            "image_url": "https://images.unsplash.com/photo-1546435770-a3e426bf472b?auto=format&fit=crop&w=600&q=80",
            "base_price": 27900,
            "current_price": 26400,
            "original_price": 30500,
            "rating": 4.89,
            "reviews_count": 210,
            "slope": -25.0,
        },
        # Мониторы
        {
            "mp": mp_map["wb"],
            "cat": cat_map["monitors"],
            "article": "210948573",
            "title": "Игровой монитор LG UltraGear 27GP850-B 27\" Nano IPS 180Hz QHD",
            "brand": "LG",
            "url": "https://www.wildberries.ru/catalog/210948573/detail.aspx",
            "image_url": "https://images.unsplash.com/photo-1527443224154-c4a3942d3acf?auto=format&fit=crop&w=600&q=80",
            "base_price": 31500,
            "current_price": 28990,
            "original_price": 33990,
            "rating": 4.91,
            "reviews_count": 874,
            "slope": -55.0,
        },
        {
            "mp": mp_map["wb"],
            "cat": cat_map["monitors"],
            "article": "229384711",
            "title": "Монитор ASUS ROG Strix XG27ACS 27\" 2K Fast IPS 180Hz USB-C",
            "brand": "ASUS",
            "url": "https://www.wildberries.ru/catalog/229384711/detail.aspx",
            "image_url": "https://images.unsplash.com/photo-1587202372775-e229f172b9d7?auto=format&fit=crop&w=600&q=80",
            "base_price": 27200,
            "current_price": 25490,
            "original_price": 28990,
            "rating": 4.94,
            "reviews_count": 640,
            "slope": -35.0,
        },
        # Клавиатуры
        {
            "mp": mp_map["wb"],
            "cat": cat_map["keyboards"],
            "article": "165432890",
            "title": "Механическая клавиатура Keychron Q1 Pro QMK/VIA Wireless Custom Aluminum",
            "brand": "Keychron",
            "url": "https://www.wildberries.ru/catalog/165432890/detail.aspx",
            "image_url": "https://images.unsplash.com/photo-1595225476474-87563907a212?auto=format&fit=crop&w=600&q=80",
            "base_price": 17500,
            "current_price": 18200,
            "original_price": 24990,  # Искусственно завышенная старая цена
            "rating": 4.88,
            "reviews_count": 412,
            "slope": 22.0,
        },
        {
            "mp": mp_map["wb"],
            "cat": cat_map["keyboards"],
            "article": "174829104",
            "title": "Механическая клавиатура NuPhy Halo75 V2 Wireless Gasket Mount",
            "brand": "NuPhy",
            "url": "https://www.wildberries.ru/catalog/174829104/detail.aspx",
            "image_url": "https://images.unsplash.com/photo-1587829741301-dc798b83add3?auto=format&fit=crop&w=600&q=80",
            "base_price": 14900,
            "current_price": 13990,
            "original_price": 15990,
            "rating": 4.95,
            "reviews_count": 530,
            "slope": -18.0,
        },
        # Смартфоны Ozon
        {
            "mp": mp_map["ozon"],
            "cat": cat_map["smartphones"],
            "article": "948573621",
            "title": "Смартфон Apple iPhone 16 Pro 256GB Natural Titanium Dual eSIM/NanoSIM",
            "brand": "Apple",
            "url": "https://www.ozon.ru/product/948573621/",
            "image_url": "https://images.unsplash.com/photo-1510557880182-3d4d3cba35a5?auto=format&fit=crop&w=600&q=80",
            "base_price": 116000,
            "current_price": 109990,
            "original_price": 124990,
            "rating": 4.96,
            "reviews_count": 1290,
            "slope": -140.0,
        },
    ]

    now = datetime.now(timezone.utc)
    rng = random.Random(42)

    product_ids: list[int] = []
    for item in demo_products:
        res = await db.execute(
            text(
                """
                INSERT INTO products (
                    marketplace_id, category_id, article, title, brand, url, image_url,
                    current_price, original_price, in_stock, rating, reviews_count, status, last_parsed_at
                )
                VALUES (
                    :mp, :cat, :article, :title, :brand, :url, :image_url,
                    :current_price, :original_price, TRUE, :rating, :reviews_count, 'active', NOW()
                )
                RETURNING id
                """
            ),
            item,
        )
        pid = res.scalar_one()
        product_ids.append(pid)

        # Генерируем 45 точек истории цен за последние 45 дней для работы прогнозов и аналитики
        for day_ago in range(45, 0, -1):
            point_time = now - timedelta(days=day_ago, hours=rng.randint(0, 6))
            trend_offset = -item["slope"] * (day_ago / 10.0)
            noise = rng.uniform(-0.025, 0.025) * item["base_price"]
            hist_price = max(round(item["base_price"] + trend_offset + noise, -1), 1000)
            await db.execute(
                text(
                    """
                    INSERT INTO price_history (product_id, price, original_price, in_stock, recorded_at)
                    VALUES (:pid, :price, :orig_price, TRUE, :rec_at)
                    """
                ),
                {
                    "pid": pid,
                    "price": Decimal(str(hist_price)),
                    "orig_price": Decimal(str(item["original_price"])),
                    "rec_at": point_time,
                },
            )

        # Финальная актуальная точка сегодня (сработает триггер trg_sync_product_on_price_insert)
        await db.execute(
            text(
                """
                INSERT INTO price_history (product_id, price, original_price, in_stock, recorded_at)
                VALUES (:pid, :price, :orig_price, TRUE, :rec_at)
                """
            ),
            {
                "pid": pid,
                "price": Decimal(str(item["current_price"])),
                "orig_price": Decimal(str(item["original_price"])),
                "rec_at": now,
            },
        )

    # Привязываем отслеживаемые товары к пользователям
    pro_uid = users_map["pro@pulseprice.ru"]
    free_uid = users_map["free@pulseprice.ru"]

    for idx, pid in enumerate(product_ids[:6]):
        target = Decimal(str(round(demo_products[idx]["current_price"] * 0.94, -1)))
        await db.execute(
            text(
                """
                INSERT INTO user_tracked_products (user_id, product_id, target_price, notify_on_restock, custom_note)
                VALUES (:uid, :pid, :target, TRUE, :note)
                ON CONFLICT DO NOTHING
                """
            ),
            {
                "uid": pro_uid,
                "pid": pid,
                "target": target,
                "note": "Жду сезонную распродажу" if idx % 2 == 0 else "Мониторинг рабочей периферии",
            },
        )

    for idx, pid in enumerate(product_ids[:3]):
        target = Decimal(str(round(demo_products[idx]["current_price"] * 0.92, -1)))
        await db.execute(
            text(
                """
                INSERT INTO user_tracked_products (user_id, product_id, target_price, notify_on_restock)
                VALUES (:uid, :pid, :target, TRUE)
                ON CONFLICT DO NOTHING
                """
            ),
            {"uid": free_uid, "pid": pid, "target": target},
        )

    # Демонстрационные платежи для админской финансовой аналитики (UC-24)
    await db.execute(
        text(
            """
            INSERT INTO payments (user_id, external_payment_id, plan_code, duration_days, amount, currency, status, webhook_signature_valid, paid_at)
            VALUES
                (:pro_uid, 'pay_demo_001_succ', 'premium', 30, 490.00, 'RUB', 'pending', TRUE, NOW() - INTERVAL '15 days'),
                (:pro_uid, 'pay_demo_002_succ', 'premium', 30, 490.00, 'RUB', 'pending', TRUE, NOW() - INTERVAL '2 days'),
                (:free_uid, 'pay_demo_003_fail', 'premium', 30, 490.00, 'RUB', 'failed', TRUE, NULL)
            ON CONFLICT DO NOTHING
            """
        ),
        {"pro_uid": pro_uid, "free_uid": free_uid},
    )
    # Активируем статус succeeded, чтобы сработал триггер trg_upgrade_role_on_payment!
    await db.execute(
        text("UPDATE payments SET status = 'succeeded' WHERE external_payment_id IN ('pay_demo_001_succ', 'pay_demo_002_succ')")
    )

    # Логи скрапинга для дашборда здоровья парсеров (UC-25)
    for pid in product_ids:
        await db.execute(
            text(
                """
                INSERT INTO scraping_jobs_log (product_id, marketplace_id, queue_name, http_status, response_time_ms, is_antibot_block, user_agent)
                VALUES
                    (:pid, :mp, 'default', 200, :rt1, FALSE, 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131.0.0.0'),
                    (:pid, :mp, 'high_priority', 200, :rt2, FALSE, 'Mozilla/5.0 (Macintosh; Intel Mac OS X 14_5) Version/17.5 Safari/605.1.15')
                """
            ),
            {"pid": pid, "mp": mp_map["wb"], "rt1": rng.randint(180, 480), "rt2": rng.randint(210, 520)},
        )

    # Одно событие Anti-Bot 429 для наглядности в журнале аудита и мониторинге (UC-21, UC-25, UC-26)
    await db.execute(
        text(
            """
            INSERT INTO scraping_jobs_log (product_id, marketplace_id, queue_name, http_status, response_time_ms, is_antibot_block, retry_attempt, user_agent, error_message)
            VALUES (:pid, :mp, 'default', 429, 890, TRUE, 1, 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/130.0.0.0', 'HTTP 429 Too Many Requests: сработала защита Anti-Bot, выполнен Exponential Backoff (2.4s)')
            """
        ),
        {"pid": product_ids[0], "mp": mp_map["wb"]},
    )

    await db.execute(
        text(
            """
            INSERT INTO audit_logs (actor_user_id, event_type, severity, entity_type, entity_id, description, details_json)
            VALUES
                (:admin_uid, 'SYSTEM_INITIALIZED', 'INFO', 'system', 'init', 'База данных инициализирована: 15 таблиц, 5 триггеров, 4 функции, 3 процедуры, 4 представления активны', '{"tables": 15, "triggers": 5}'::jsonb),
                (NULL, 'ANTIBOT_RATE_LIMIT_HANDLED', 'WARNING', 'scraper', :pid_str, 'Обнаружен ответ 429 от маркетплейса, включена ротация заголовков и экспоненциальная пауза', '{"http_status": 429, "backoff_sec": 2.4}'::jsonb)
            """
        ),
        {"admin_uid": users_map["admin@pulseprice.ru"], "pid_str": str(product_ids[0])},
    )

    await db.commit()
    logger.info("Demo users and catalog seeded successfully.")
