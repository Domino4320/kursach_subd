-- =============================================================================
-- КУРСОВОЙ ПРОЕКТ ПО СУБД: АНАЛИТИЧЕСКАЯ СИСТЕМА ОТСЛЕЖИВАНИЯ ЦЕН МАРКЕТПЛЕЙСОВ
-- СУБД: PostgreSQL 16+
-- Содержит:
--   - 15 таблиц в 3НФ с ограничениями целостности и индексами
--   - 5 триггеров (BEFORE / AFTER) на PL/pgSQL
--   - 4 хранимые функции (статистика, поиск аналогов, регрессионный прогноз, алерты)
--   - 3 хранимые процедуры (очистка каталога, выдача подписки, запись скрапинга)
--   - 4 представления (VIEW) для аналитики, мониторинга и планировщика
-- =============================================================================

SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;

-- -----------------------------------------------------------------------------
-- 1. ТАБЛИЦЫ (15 ТАБЛИЦ В 3-Й НОРМАЛЬНОЙ ФОРМЕ)
-- -----------------------------------------------------------------------------

-- 1.1. Справочник ролей и тарифных планов
CREATE TABLE IF NOT EXISTS roles (
    id SERIAL PRIMARY KEY,
    code VARCHAR(32) NOT NULL UNIQUE CHECK (code IN ('guest', 'free', 'premium', 'admin')),
    name VARCHAR(64) NOT NULL,
    max_tracked_products INT NOT NULL DEFAULT 5 CHECK (max_tracked_products >= 0),
    can_use_ai BOOLEAN NOT NULL DEFAULT FALSE,
    can_use_forecast BOOLEAN NOT NULL DEFAULT FALSE,
    can_find_alternatives BOOLEAN NOT NULL DEFAULT FALSE,
    can_export BOOLEAN NOT NULL DEFAULT FALSE,
    monthly_price NUMERIC(10, 2) NOT NULL DEFAULT 0.00,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 1.2. Пользователи системы (UC-01, UC-02, UC-23)
CREATE TABLE IF NOT EXISTS users (
    id BIGSERIAL PRIMARY KEY,
    email VARCHAR(255) NOT NULL UNIQUE,
    full_name VARCHAR(120) NOT NULL DEFAULT 'Пользователь',
    password_hash VARCHAR(255) NOT NULL,
    role_id INT NOT NULL REFERENCES roles(id) ON DELETE RESTRICT,
    is_email_verified BOOLEAN NOT NULL DEFAULT FALSE,
    email_verified_at TIMESTAMPTZ,
    is_blocked BOOLEAN NOT NULL DEFAULT FALSE,
    block_reason TEXT,
    blocked_at TIMESTAMPTZ,
    last_active_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_users_email ON users(email);
CREATE INDEX IF NOT EXISTS idx_users_role_blocked ON users(role_id, is_blocked);
CREATE INDEX IF NOT EXISTS idx_users_last_active ON users(last_active_at);

-- 1.3. Сессии пользователей и Refresh-токены (UC-02, UC-23)
CREATE TABLE IF NOT EXISTS user_sessions (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    refresh_token_jti VARCHAR(128) NOT NULL UNIQUE,
    user_agent TEXT,
    ip_address VARCHAR(64),
    is_revoked BOOLEAN NOT NULL DEFAULT FALSE,
    expires_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_user_sessions_user_active ON user_sessions(user_id, is_revoked);

-- 1.4. Каналы уведомлений пользователя (Telegram / Webhook) (UC-03, UC-18, UC-19)
CREATE TABLE IF NOT EXISTS user_notification_channels (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    channel_type VARCHAR(32) NOT NULL CHECK (channel_type IN ('telegram', 'webhook', 'email')),
    destination VARCHAR(512) NOT NULL, -- telegram_chat_id или URL вебхука
    channel_metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    is_verified BOOLEAN NOT NULL DEFAULT TRUE,
    is_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (user_id, channel_type)
);

-- 1.5. Справочник маркетплейсов (UC-04, UC-16, UC-21)
CREATE TABLE IF NOT EXISTS marketplaces (
    id SERIAL PRIMARY KEY,
    code VARCHAR(32) NOT NULL UNIQUE CHECK (code IN ('wb', 'ozon')),
    name VARCHAR(64) NOT NULL,
    base_url VARCHAR(255) NOT NULL,
    scrape_interval_minutes INT NOT NULL DEFAULT 30 CHECK (scrape_interval_minutes >= 1),
    rate_limit_per_min INT NOT NULL DEFAULT 30,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 1.6. Категории товаров для поиска выгодных аналогов (UC-11)
CREATE TABLE IF NOT EXISTS categories (
    id BIGSERIAL PRIMARY KEY,
    marketplace_id INT NOT NULL REFERENCES marketplaces(id) ON DELETE CASCADE,
    external_slug VARCHAR(128) NOT NULL,
    name VARCHAR(255) NOT NULL,
    parent_id BIGINT REFERENCES categories(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (marketplace_id, external_slug)
);

-- 1.7. Глобальный каталог товаров (UC-04, UC-11, UC-14, UC-16, UC-20)
CREATE TABLE IF NOT EXISTS products (
    id BIGSERIAL PRIMARY KEY,
    marketplace_id INT NOT NULL REFERENCES marketplaces(id) ON DELETE RESTRICT,
    category_id BIGINT REFERENCES categories(id) ON DELETE SET NULL,
    article VARCHAR(64) NOT NULL,
    title VARCHAR(512) NOT NULL,
    brand VARCHAR(128) DEFAULT 'Не указан',
    url TEXT NOT NULL,
    image_url TEXT,
    current_price NUMERIC(12, 2) NOT NULL CHECK (current_price >= 0),
    original_price NUMERIC(12, 2) CHECK (original_price IS NULL OR original_price >= 0),
    in_stock BOOLEAN NOT NULL DEFAULT TRUE,
    rating NUMERIC(3, 2) NOT NULL DEFAULT 0.00 CHECK (rating >= 0 AND rating <= 5.00),
    reviews_count INT NOT NULL DEFAULT 0 CHECK (reviews_count >= 0),
    specs_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    is_fake_discount BOOLEAN NOT NULL DEFAULT FALSE,
    real_discount_pct NUMERIC(6, 2) NOT NULL DEFAULT 0.00,
    historical_median_price NUMERIC(12, 2),
    status VARCHAR(32) NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'inactive', 'archived', 'unavailable')),
    last_parsed_at TIMESTAMPTZ,
    last_tracked_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (marketplace_id, article)
);

CREATE INDEX IF NOT EXISTS idx_products_marketplace_article ON products(marketplace_id, article);
CREATE INDEX IF NOT EXISTS idx_products_category_status ON products(category_id, status);
CREATE INDEX IF NOT EXISTS idx_products_status_last_parsed ON products(status, last_parsed_at);

-- 1.8. Связь «Пользователь — Отслеживаемый товар» (UC-04, UC-05, UC-06, UC-07)
CREATE TABLE IF NOT EXISTS user_tracked_products (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    product_id BIGINT NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    target_price NUMERIC(12, 2) NOT NULL CHECK (target_price >= 0),
    notify_on_restock BOOLEAN NOT NULL DEFAULT TRUE,
    notify_on_any_drop BOOLEAN NOT NULL DEFAULT FALSE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    custom_note VARCHAR(255),
    last_notified_price NUMERIC(12, 2),
    last_notified_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (user_id, product_id)
);

CREATE INDEX IF NOT EXISTS idx_utp_user_active ON user_tracked_products(user_id, is_active);
CREATE INDEX IF NOT EXISTS idx_utp_product_active ON user_tracked_products(product_id, is_active);

-- 1.9. Временной ряд истории цен и наличия товара (UC-08, UC-09, UC-13, UC-14, UC-16)
CREATE TABLE IF NOT EXISTS price_history (
    id BIGSERIAL PRIMARY KEY,
    product_id BIGINT NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    price NUMERIC(12, 2) NOT NULL CHECK (price >= 0),
    original_price NUMERIC(12, 2) CHECK (original_price IS NULL OR original_price >= 0),
    in_stock BOOLEAN NOT NULL DEFAULT TRUE,
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_price_history_product_date ON price_history(product_id, recorded_at DESC);

-- 1.10. Кэш ИИ-выжимок по отзывам товара (UC-12)
CREATE TABLE IF NOT EXISTS product_reviews_summary (
    id BIGSERIAL PRIMARY KEY,
    product_id BIGINT NOT NULL REFERENCES products(id) ON DELETE CASCADE UNIQUE,
    reviews_analyzed_count INT NOT NULL DEFAULT 0,
    pros_list JSONB NOT NULL DEFAULT '[]'::jsonb,
    cons_list JSONB NOT NULL DEFAULT '[]'::jsonb,
    verdict TEXT NOT NULL,
    sentiment_score INT NOT NULL DEFAULT 80 CHECK (sentiment_score >= 0 AND sentiment_score <= 100),
    llm_provider VARCHAR(64) NOT NULL DEFAULT 'local_nlp',
    llm_model VARCHAR(64) NOT NULL DEFAULT 'heuristic-ru-v1',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at TIMESTAMPTZ NOT NULL DEFAULT (NOW() + INTERVAL '7 days')
);

-- 1.11. История отправленных алертов пользователям (защита от спама, UC-18, UC-19)
CREATE TABLE IF NOT EXISTS price_alerts_log (
    id BIGSERIAL PRIMARY KEY,
    tracked_product_id BIGINT NOT NULL REFERENCES user_tracked_products(id) ON DELETE CASCADE,
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    product_id BIGINT NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    channel_type VARCHAR(32) NOT NULL,
    alert_type VARCHAR(32) NOT NULL CHECK (alert_type IN ('price_target_reached', 'price_drop', 'restock')),
    old_price NUMERIC(12, 2),
    new_price NUMERIC(12, 2) NOT NULL,
    target_price NUMERIC(12, 2),
    message_text TEXT NOT NULL,
    delivery_status VARCHAR(32) NOT NULL DEFAULT 'sent' CHECK (delivery_status IN ('pending', 'sent', 'failed')),
    error_message TEXT,
    sent_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_price_alerts_user_sent ON price_alerts_log(user_id, sent_at DESC);

-- 1.12. Подписки пользователей (UC-10, UC-24)
CREATE TABLE IF NOT EXISTS subscriptions (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    plan_code VARCHAR(32) NOT NULL DEFAULT 'premium' CHECK (plan_code IN ('free', 'premium')),
    status VARCHAR(32) NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'expired', 'cancelled')),
    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at TIMESTAMPTZ NOT NULL,
    granted_by_admin_id BIGINT REFERENCES users(id) ON DELETE SET NULL,
    admin_comment TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_subscriptions_user_status ON subscriptions(user_id, status);

-- 1.13. Финансовые платежи и транзакции эквайринга (UC-10, UC-24)
CREATE TABLE IF NOT EXISTS payments (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    subscription_id BIGINT REFERENCES subscriptions(id) ON DELETE SET NULL,
    external_payment_id VARCHAR(128) NOT NULL UNIQUE,
    plan_code VARCHAR(32) NOT NULL DEFAULT 'premium',
    duration_days INT NOT NULL DEFAULT 30,
    amount NUMERIC(10, 2) NOT NULL CHECK (amount >= 0),
    currency VARCHAR(8) NOT NULL DEFAULT 'RUB',
    status VARCHAR(32) NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'succeeded', 'failed', 'cancelled')),
    payment_method VARCHAR(64) DEFAULT 'bank_card_emulator',
    checkout_url TEXT,
    webhook_signature_valid BOOLEAN,
    failure_reason TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    paid_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_payments_status_created ON payments(status, created_at DESC);

-- 1.14. Журнал выполнения задач парсинга и Anti-Bot событий (UC-21, UC-22, UC-25)
CREATE TABLE IF NOT EXISTS scraping_jobs_log (
    id BIGSERIAL PRIMARY KEY,
    product_id BIGINT REFERENCES products(id) ON DELETE SET NULL,
    marketplace_id INT NOT NULL REFERENCES marketplaces(id) ON DELETE CASCADE,
    task_id VARCHAR(128),
    queue_name VARCHAR(64) NOT NULL DEFAULT 'default',
    http_status INT NOT NULL,
    response_time_ms INT NOT NULL DEFAULT 0,
    is_antibot_block BOOLEAN NOT NULL DEFAULT FALSE,
    retry_attempt INT NOT NULL DEFAULT 0,
    user_agent VARCHAR(255),
    proxy_used VARCHAR(128),
    error_message TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_scraping_jobs_created ON scraping_jobs_log(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_scraping_jobs_mp_status ON scraping_jobs_log(marketplace_id, http_status);

-- 1.15. Журнал системного аудита и действий администраторов (UC-23, UC-24, UC-26, UC-27)
CREATE TABLE IF NOT EXISTS audit_logs (
    id BIGSERIAL PRIMARY KEY,
    actor_user_id BIGINT REFERENCES users(id) ON DELETE SET NULL,
    event_type VARCHAR(64) NOT NULL,
    severity VARCHAR(16) NOT NULL DEFAULT 'INFO' CHECK (severity IN ('INFO', 'WARNING', 'ERROR', 'CRITICAL')),
    entity_type VARCHAR(64),
    entity_id VARCHAR(64),
    description TEXT NOT NULL,
    details_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    ip_address VARCHAR(64),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_audit_logs_Filter ON audit_logs(severity, event_type, created_at DESC);


-- =============================================================================
-- 2. ТРИГГЕРНЫЕ ФУНКЦИИ И ТРИГГЕРЫ (5 ШТ.)
-- =============================================================================

-- 2.1. Триггер №1: Контроль тарифного лимита отслеживаемых товаров пользователя (UC-04)
CREATE OR REPLACE FUNCTION fn_trg_check_tracking_limit()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_current_count INT;
    v_max_allowed INT;
    v_is_blocked BOOLEAN;
BEGIN
    -- Если запись деактивируется, лимит не проверяем
    IF NEW.is_active = FALSE THEN
        RETURN NEW;
    END IF;

    SELECT u.is_blocked, r.max_tracked_products
      INTO v_is_blocked, v_max_allowed
      FROM users u
      JOIN roles r ON r.id = u.role_id
     WHERE u.id = NEW.user_id;

    IF v_is_blocked THEN
        RAISE EXCEPTION 'USER_BLOCKED: Аккаунт пользователя заблокирован администратором';
    END IF;

    SELECT COUNT(*)
      INTO v_current_count
      FROM user_tracked_products utp
     WHERE utp.user_id = NEW.user_id
       AND utp.is_active = TRUE
       AND (TG_OP = 'INSERT' OR utp.id <> NEW.id);

    IF v_current_count >= v_max_allowed THEN
        RAISE EXCEPTION 'TRACKING_LIMIT_EXCEEDED: Достигнут лимит отслеживаемых товаров (%) для вашего тарифа', v_max_allowed;
    END IF;

    NEW.updated_at := NOW();
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_check_tracking_limit ON user_tracked_products;
CREATE TRIGGER trg_check_tracking_limit
BEFORE INSERT OR UPDATE ON user_tracked_products
FOR EACH ROW
EXECUTE FUNCTION fn_trg_check_tracking_limit();


-- 2.2. Триггер №2: Синхронизация карточки товара и авто-детекция фейковых скидок при добавлении точки цены (UC-14, UC-16)
CREATE OR REPLACE FUNCTION fn_trg_sync_product_on_price_insert()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_median_price NUMERIC(12, 2);
    v_is_fake BOOLEAN := FALSE;
    v_real_discount NUMERIC(6, 2) := 0.00;
BEGIN
    -- Рассчитываем историческую медиану за последние 60 дней (не включая только что вставленную запись, если есть история)
    SELECT ROUND(
        CAST(PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY ph.price) AS NUMERIC), 2
    )
      INTO v_median_price
      FROM price_history ph
     WHERE ph.product_id = NEW.product_id
       AND ph.recorded_at >= NOW() - INTERVAL '60 days';

    IF v_median_price IS NULL OR v_median_price <= 0 THEN
        v_median_price := NEW.price;
    END IF;

    -- Реализация UC-14: Детекция искусственных («фейковых») скидок
    -- Если продавец указал зачеркнутую цену (original_price > current_price),
    -- проверяем, не завышена ли зачеркнутая цена относительно исторической медианы (>15%)
    -- и не выше ли текущая цена самой исторической медианы.
    IF NEW.original_price IS NOT NULL AND NEW.original_price > NEW.price THEN
        IF NEW.original_price > (v_median_price * 1.15) AND NEW.price >= (v_median_price * 0.95) THEN
            v_is_fake := TRUE;
        END IF;
    END IF;

    -- Реальный процент скидки относительно исторической медианы
    IF v_median_price > 0 THEN
        v_real_discount := ROUND(((v_median_price - NEW.price) / v_median_price) * 100.0, 2);
    END IF;

    UPDATE products
       SET current_price = NEW.price,
           original_price = COALESCE(NEW.original_price, original_price),
           in_stock = NEW.in_stock,
           historical_median_price = v_median_price,
           is_fake_discount = v_is_fake,
           real_discount_pct = v_real_discount,
           last_parsed_at = NEW.recorded_at,
           updated_at = NOW()
     WHERE id = NEW.product_id;

    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_sync_product_on_price_insert ON price_history;
CREATE TRIGGER trg_sync_product_on_price_insert
AFTER INSERT ON price_history
FOR EACH ROW
EXECUTE FUNCTION fn_trg_sync_product_on_price_insert();


-- 2.3. Триггер №3: Управление жизненным циклом активности товара при добавлении/удалении отслеживания (UC-04, UC-07, UC-20)
CREATE OR REPLACE FUNCTION fn_trg_handle_tracking_lifecycle()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_product_id BIGINT;
    v_active_subscribers INT;
BEGIN
    IF TG_OP = 'DELETE' THEN
        v_product_id := OLD.product_id;
    ELSE
        v_product_id := NEW.product_id;
    END IF;

    SELECT COUNT(*)
      INTO v_active_subscribers
      FROM user_tracked_products utp
     WHERE utp.product_id = v_product_id
       AND utp.is_active = TRUE;

    IF v_active_subscribers > 0 THEN
        UPDATE products
           SET status = CASE WHEN status IN ('inactive', 'archived') THEN 'active' ELSE status END,
               last_tracked_at = NOW(),
               updated_at = NOW()
         WHERE id = v_product_id;
    ELSE
        -- UC-07 п.3: Если товар больше никто не отслеживает, он помечается как неактивный
        UPDATE products
           SET status = CASE WHEN status = 'active' THEN 'inactive' ELSE status END,
               last_tracked_at = NOW(),
               updated_at = NOW()
         WHERE id = v_product_id;
    END IF;

    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_handle_tracking_lifecycle ON user_tracked_products;
CREATE TRIGGER trg_handle_tracking_lifecycle
AFTER INSERT OR UPDATE OR DELETE ON user_tracked_products
FOR EACH ROW
EXECUTE FUNCTION fn_trg_handle_tracking_lifecycle();


-- 2.4. Триггер №4: Каскадная блокировка пользователя, отзыв JWT-сессий и остановка отслеживания (UC-23)
CREATE OR REPLACE FUNCTION fn_trg_enforce_user_block()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    IF NEW.is_blocked = TRUE AND (OLD.is_blocked = FALSE OR OLD.is_blocked IS NULL) THEN
        NEW.blocked_at := NOW();

        -- 1. Инвалидируем все активные сессии пользователя
        UPDATE user_sessions
           SET is_revoked = TRUE
         WHERE user_id = NEW.id
           AND is_revoked = FALSE;

        -- 2. Деактивируем все отслеживания пользователя (триггер №3 автоматически переведет уникальные товары в inactive)
        UPDATE user_tracked_products
           SET is_active = FALSE,
               updated_at = NOW()
         WHERE user_id = NEW.id
           AND is_active = TRUE;

        -- 3. Записываем событие в журнал аудита
        INSERT INTO audit_logs (actor_user_id, event_type, severity, entity_type, entity_id, description, details_json)
        VALUES (
            NULL,
            'USER_BLOCKED_ENFORCED',
            'WARNING',
            'user',
            NEW.id::TEXT,
            'Пользователь заблокирован: сессии отозваны, парсинг индивидуальных товаров остановлен',
            jsonb_build_object('email', NEW.email, 'reason', COALESCE(NEW.block_reason, 'Не указана'))
        );
    END IF;

    NEW.updated_at := NOW();
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_enforce_user_block ON users;
CREATE TRIGGER trg_enforce_user_block
BEFORE UPDATE OF is_blocked ON users
FOR EACH ROW
EXECUTE FUNCTION fn_trg_enforce_user_block();


-- 2.5. Триггер №5: Автоматическая активация Premium-подписки и смена роли при успешной оплате (UC-10)
CREATE OR REPLACE FUNCTION fn_trg_upgrade_role_on_payment()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_premium_role_id INT;
    v_sub_id BIGINT;
BEGIN
    IF NEW.status = 'succeeded' AND OLD.status <> 'succeeded' THEN
        SELECT id INTO v_premium_role_id FROM roles WHERE code = 'premium' LIMIT 1;

        -- Деактивируем старые активные подписки
        UPDATE subscriptions
           SET status = 'expired'
         WHERE user_id = NEW.user_id
           AND status = 'active';

        -- Создаем новую активную подписку
        INSERT INTO subscriptions (user_id, plan_code, status, started_at, expires_at)
        VALUES (
            NEW.user_id,
            'premium',
            'active',
            NOW(),
            NOW() + (NEW.duration_days || ' days')::INTERVAL
        )
        RETURNING id INTO v_sub_id;

        NEW.subscription_id := v_sub_id;
        NEW.paid_at := COALESCE(NEW.paid_at, NOW());

        -- Повышаем роль пользователя до Premium (если он не Admin)
        UPDATE users
           SET role_id = v_premium_role_id,
               updated_at = NOW()
         WHERE id = NEW.user_id
           AND role_id <> (SELECT id FROM roles WHERE code = 'admin' LIMIT 1);

        -- Фиксируем в журнале аудита
        INSERT INTO audit_logs (actor_user_id, event_type, severity, entity_type, entity_id, description, details_json)
        VALUES (
            NEW.user_id,
            'PAYMENT_SUCCEEDED_PREMIUM_ACTIVATED',
            'INFO',
            'payment',
            NEW.external_payment_id,
            'Успешная оплата подписки: тариф пользователя повышен до Premium',
            jsonb_build_object('amount', NEW.amount, 'currency', NEW.currency, 'subscription_id', v_sub_id)
        );
    END IF;

    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_upgrade_role_on_payment ON payments;
CREATE TRIGGER trg_upgrade_role_on_payment
BEFORE UPDATE OF status ON payments
FOR EACH ROW
EXECUTE FUNCTION fn_trg_upgrade_role_on_payment();


-- =============================================================================
-- 3. ХРАНИМЫЕ ФУНКЦИИ (4 ШТ.)
-- =============================================================================

-- 3.1. Функция №1: Расчет базовой и расширенной аналитики цен за выбранный период (UC-08, UC-14)
CREATE OR REPLACE FUNCTION fn_get_product_price_analytics(
    p_product_id BIGINT,
    p_days INT DEFAULT 30
)
RETURNS TABLE (
    product_id BIGINT,
    period_days INT,
    data_points_count BIGINT,
    current_price NUMERIC(12, 2),
    original_price NUMERIC(12, 2),
    min_price NUMERIC(12, 2),
    max_price NUMERIC(12, 2),
    avg_price NUMERIC(12, 2),
    median_price NUMERIC(12, 2),
    std_deviation NUMERIC(12, 2),
    price_change_pct NUMERIC(6, 2),
    is_fake_discount BOOLEAN,
    real_discount_pct NUMERIC(6, 2)
)
LANGUAGE plpgsql
AS $$
DECLARE
    v_first_price NUMERIC(12, 2);
BEGIN
    SELECT ph.price
      INTO v_first_price
      FROM price_history ph
     WHERE ph.product_id = p_product_id
     ORDER BY ph.recorded_at ASC
     LIMIT 1;

    RETURN QUERY
    SELECT
        p.id AS product_id,
        p_days AS period_days,
        COUNT(ph.id) AS data_points_count,
        p.current_price,
        p.original_price,
        COALESCE(MIN(ph.price), p.current_price) AS min_price,
        COALESCE(MAX(ph.price), p.current_price) AS max_price,
        COALESCE(ROUND(AVG(ph.price), 2), p.current_price) AS avg_price,
        COALESCE(
            ROUND(CAST(PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY ph.price) AS NUMERIC), 2),
            p.current_price
        ) AS median_price,
        COALESCE(ROUND(STDDEV(ph.price), 2), 0.00) AS std_deviation,
        CASE
            WHEN v_first_price IS NOT NULL AND v_first_price > 0
            THEN ROUND(((p.current_price - v_first_price) / v_first_price) * 100.0, 2)
            ELSE 0.00
        END AS price_change_pct,
        p.is_fake_discount,
        p.real_discount_pct
    FROM products p
    LEFT JOIN price_history ph
      ON ph.product_id = p.id
    WHERE p.id = p_product_id
    GROUP BY p.id;
END;
$$;


-- 3.2. Функция №2: Поиск и ранжирование более выгодных аналогов по комплексному «Индексу выгоды» (Value Score) и целевому ПВЗ (UC-11)
DROP FUNCTION IF EXISTS fn_find_better_alternatives(BIGINT, INT);
DROP FUNCTION IF EXISTS fn_find_better_alternatives(BIGINT, INT, BIGINT);

CREATE OR REPLACE FUNCTION fn_find_better_alternatives(
    p_product_id BIGINT,
    p_limit INT DEFAULT 5,
    p_pvz_dest BIGINT DEFAULT NULL
)
RETURNS TABLE (
    candidate_id BIGINT,
    marketplace_code VARCHAR(32),
    article VARCHAR(64),
    title VARCHAR(512),
    brand VARCHAR(128),
    url TEXT,
    image_url TEXT,
    current_price NUMERIC(12, 2),
    rating NUMERIC(3, 2),
    reviews_count INT,
    is_fake_discount BOOLEAN,
    price_saving_rub NUMERIC(12, 2),
    price_saving_pct NUMERIC(6, 2),
    source_value_score NUMERIC(10, 2),
    candidate_value_score NUMERIC(10, 2),
    pvz_dest BIGINT,
    pvz_label VARCHAR(512)
)
LANGUAGE plpgsql
AS $$
DECLARE
    v_category_id BIGINT;
    v_source_price NUMERIC(12, 2);
    v_source_rating NUMERIC(3, 2);
    v_source_reviews INT;
    v_source_score NUMERIC(10, 2);
    v_source_dest BIGINT;
BEGIN
    SELECT p.category_id, p.current_price, p.rating, p.reviews_count,
           NULLIF(p.specs_json->>'wb_dest', '')::BIGINT
      INTO v_category_id, v_source_price, v_source_rating, v_source_reviews, v_source_dest
      FROM products p
     WHERE p.id = p_product_id;

    IF v_source_price IS NULL OR v_source_price <= 0 THEN
        RETURN;
    END IF;

    -- Если целевой ПВЗ не передан явно, берем ПВЗ исходного товара
    IF p_pvz_dest IS NULL THEN
        p_pvz_dest := v_source_dest;
    END IF;

    -- Комплексный Индекс выгоды (Value Score):
    -- Учитывает качество (rating * 20), доверие по числу отзывов (LN(reviews + 1) * 4)
    -- и отношение базовой цены к цене кандидата.
    v_source_score := ROUND(
        (
            (COALESCE(v_source_rating, 4.0) * 16.0) +
            (LN(GREATEST(COALESCE(v_source_reviews, 1), 1) + 1)::NUMERIC * 3.5)
        )::NUMERIC,
        2
    );

    RETURN QUERY
    WITH scored_candidates AS (
        SELECT
            c.id AS cand_id,
            m.code AS mp_code,
            c.article,
            c.title,
            c.brand,
            c.url,
            c.image_url,
            c.current_price,
            c.rating,
            c.reviews_count,
            c.is_fake_discount,
            ROUND(v_source_price - c.current_price, 2) AS saving_rub,
            ROUND(((v_source_price - c.current_price) / v_source_price) * 100.0, 2) AS saving_pct,
            v_source_score AS src_score,
            ROUND(
                (
                    (
                        (COALESCE(c.rating, 4.0) * 16.0) +
                        (LN(GREATEST(COALESCE(c.reviews_count, 1), 1) + 1)::NUMERIC * 3.5)
                    ) * LEAST(GREATEST(v_source_price / NULLIF(c.current_price, 0), 0.5), 1.8)
                    - (CASE WHEN c.is_fake_discount THEN 8.0 ELSE 0.0 END)
                    + (CASE WHEN p_pvz_dest IS NOT NULL AND NULLIF(c.specs_json->>'wb_dest', '')::BIGINT = p_pvz_dest THEN 5.0 ELSE 0.0 END)
                )::NUMERIC,
                2
            ) AS cand_score,
            NULLIF(c.specs_json->>'wb_dest', '')::BIGINT AS cand_pvz_dest,
            COALESCE(c.specs_json->>'pvz_label', 'ПВЗ маркетплейса')::VARCHAR(512) AS cand_pvz_label
        FROM products c
        JOIN marketplaces m ON m.id = c.marketplace_id
        WHERE c.id <> p_product_id
          AND c.in_stock = TRUE
          AND c.status = 'active'
          AND (v_category_id IS NULL OR c.category_id = v_category_id)
    )
    SELECT
        sc.cand_id,
        sc.mp_code,
        sc.article,
        sc.title,
        sc.brand,
        sc.url,
        sc.image_url,
        sc.current_price,
        sc.rating,
        sc.reviews_count,
        sc.is_fake_discount,
        sc.saving_rub,
        sc.saving_pct,
        sc.src_score,
        sc.cand_score,
        sc.cand_pvz_dest,
        sc.cand_pvz_label
    FROM scored_candidates sc
    WHERE sc.cand_score > sc.src_score
       OR (sc.current_price < v_source_price AND sc.rating >= v_source_rating - 0.2)
    ORDER BY
        (CASE WHEN p_pvz_dest IS NOT NULL AND sc.cand_pvz_dest = p_pvz_dest THEN 0 ELSE 1 END),
        sc.cand_score DESC,
        sc.current_price ASC
    LIMIT p_limit;
END;
$$;


-- 3.3. Функция №3: Математическое прогнозирование динамики цен методом линейной регрессии и волатильности (UC-13)
CREATE OR REPLACE FUNCTION fn_calculate_linear_forecast(
    p_product_id BIGINT,
    p_history_days INT DEFAULT 60,
    p_forecast_days INT DEFAULT 7
)
RETURNS TABLE (
    day_offset INT,
    forecast_date DATE,
    predicted_price NUMERIC(12, 2),
    lower_bound NUMERIC(12, 2),
    upper_bound NUMERIC(12, 2),
    trend_slope_per_day NUMERIC(12, 4),
    recommendation VARCHAR(32)
)
LANGUAGE plpgsql
AS $$
DECLARE
    v_points_count INT;
    v_slope NUMERIC;
    v_intercept NUMERIC;
    v_stddev NUMERIC;
    v_current_price NUMERIC(12, 2);
    v_max_x NUMERIC;
    v_recommendation VARCHAR(32);
BEGIN
    SELECT COUNT(*),
           COALESCE(REGR_SLOPE(price, x_day), 0),
           COALESCE(REGR_INTERCEPT(price, x_day), AVG(price)),
           COALESCE(STDDEV(price), 0),
           MAX(x_day)
      INTO v_points_count, v_slope, v_intercept, v_stddev, v_max_x
      FROM (
          SELECT
              ph.price,
              EXTRACT(EPOCH FROM (ph.recorded_at - MIN(ph.recorded_at) OVER ())) / 86400.0 AS x_day
          FROM (
              SELECT price, recorded_at
              FROM price_history
              WHERE product_id = p_product_id
              ORDER BY recorded_at DESC
              LIMIT GREATEST(p_history_days, 30)
          ) ph
      ) t;

    IF v_points_count < 5 THEN
        RAISE EXCEPTION 'INSUFFICIENT_HISTORY: Недостаточно исторических точек (%) для построения достоверного прогноза (минимум 5)', v_points_count;
    END IF;

    SELECT p.current_price INTO v_current_price FROM products p WHERE p.id = p_product_id;

    IF v_slope < -5.0 THEN
        v_recommendation := 'WAIT_FOR_DROP';
    ELSIF v_slope > 5.0 THEN
        v_recommendation := 'BUY_NOW';
    ELSE
        v_recommendation := 'STABLE_PRICE';
    END IF;

    RETURN QUERY
    SELECT
        gs.d AS day_offset,
        (CURRENT_DATE + gs.d)::DATE AS forecast_date,
        ROUND(GREATEST(v_current_price + (v_slope * gs.d), v_current_price * 0.4)::NUMERIC, 2)::NUMERIC(12, 2) AS predicted_price,
        ROUND(GREATEST(v_current_price + (v_slope * gs.d) - (v_stddev * 0.65 * SQRT(gs.d)::NUMERIC), v_current_price * 0.3)::NUMERIC, 2)::NUMERIC(12, 2) AS lower_bound,
        ROUND((v_current_price + (v_slope * gs.d) + (v_stddev * 0.65 * SQRT(gs.d)::NUMERIC))::NUMERIC, 2)::NUMERIC(12, 2) AS upper_bound,
        ROUND(v_slope::NUMERIC, 4)::NUMERIC(12, 4) AS trend_slope_per_day,
        v_recommendation AS recommendation
    FROM generate_series(1, p_forecast_days) AS gs(d);
END;
$$;


-- 3.4. Функция №4: Выборка подписчиков для отправки алертов при снижении цены или появлении в наличии (UC-18, UC-19)
CREATE OR REPLACE FUNCTION fn_get_triggered_subscribers(
    p_product_id BIGINT,
    p_old_price NUMERIC(12, 2),
    p_new_price NUMERIC(12, 2),
    p_old_in_stock BOOLEAN,
    p_new_in_stock BOOLEAN
)
RETURNS TABLE (
    tracked_product_id BIGINT,
    user_id BIGINT,
    user_email VARCHAR(255),
    target_price NUMERIC(12, 2),
    alert_type VARCHAR(32),
    channel_type VARCHAR(32),
    destination VARCHAR(512)
)
LANGUAGE plpgsql
AS $$
BEGIN
    RETURN QUERY
    SELECT
        utp.id AS tracked_product_id,
        u.id AS user_id,
        u.email AS user_email,
        utp.target_price,
        CASE
            WHEN p_old_in_stock = FALSE AND p_new_in_stock = TRUE AND utp.notify_on_restock = TRUE
                THEN 'restock'::VARCHAR(32)
            WHEN p_new_price <= utp.target_price
                THEN 'price_target_reached'::VARCHAR(32)
            ELSE 'price_drop'::VARCHAR(32)
        END AS alert_type,
        COALESCE(unc.channel_type, 'telegram')::VARCHAR(32) AS channel_type,
        COALESCE(unc.destination, '')::VARCHAR(512) AS destination
    FROM user_tracked_products utp
    JOIN users u ON u.id = utp.user_id
    LEFT JOIN user_notification_channels unc
      ON unc.user_id = u.id
     AND unc.is_enabled = TRUE
    WHERE utp.product_id = p_product_id
      AND utp.is_active = TRUE
      AND u.is_blocked = FALSE
      AND (
          -- Условие 1 (UC-19): Товар снова появился в наличии
          (p_old_in_stock = FALSE AND p_new_in_stock = TRUE AND utp.notify_on_restock = TRUE)
          OR
          -- Условие 2 (UC-18): Цена стала ниже или равна целевой (и мы еще не слали алерт по этой или более низкой цене)
          (
              p_new_in_stock = TRUE
              AND p_new_price <= utp.target_price
              AND (utp.last_notified_price IS NULL OR utp.last_notified_price > p_new_price)
          )
      );
END;
$$;


-- =============================================================================
-- 4. ХРАНИМЫЕ ПРОЦЕДУРЫ (3 ШТ.)
-- =============================================================================

-- 4.1. Процедура №1: Оптимизация каталога, заморозка неактивных пользователей и архивация товаров (UC-20 + Вопрос оптимизации №1 и №2)
CREATE OR REPLACE PROCEDURE sp_cleanup_inactive_catalog(
    p_inactive_days INT DEFAULT 30,
    INOUT p_paused_users_count INT DEFAULT 0,
    INOUT p_archived_products_count INT DEFAULT 0
)
LANGUAGE plpgsql
AS $$
BEGIN
    -- Шаг 1 (Вопрос оптимизации №2): Если пользователь не заходил в API более p_inactive_days дней
    -- И у него НЕ привязан активный Telegram-канал, приостанавливаем его отслеживания
    WITH paused_utp AS (
        UPDATE user_tracked_products utp
           SET is_active = FALSE,
               updated_at = NOW()
          FROM users u
         WHERE utp.user_id = u.id
           AND utp.is_active = TRUE
           AND u.last_active_at < NOW() - (p_inactive_days || ' days')::INTERVAL
           AND NOT EXISTS (
               SELECT 1
                 FROM user_notification_channels unc
                WHERE unc.user_id = u.id
                  AND unc.channel_type = 'telegram'
                  AND unc.is_enabled = TRUE
           )
        RETURNING utp.user_id
    )
    SELECT COUNT(DISTINCT user_id) INTO p_paused_users_count FROM paused_utp;

    -- Шаг 2 (UC-20 и Вопрос оптимизации №1): Переводим товары со статусом inactive (0 подписчиков),
    -- которые не отслеживались более p_inactive_days дней, в статус archived (история цен сохраняется!)
    WITH archived_prods AS (
        UPDATE products p
           SET status = 'archived',
               updated_at = NOW()
         WHERE p.status = 'inactive'
           AND p.last_tracked_at < NOW() - (p_inactive_days || ' days')::INTERVAL
           AND NOT EXISTS (
               SELECT 1
                 FROM user_tracked_products utp
                WHERE utp.product_id = p.id
                  AND utp.is_active = TRUE
           )
        RETURNING p.id
    )
    SELECT COUNT(*) INTO p_archived_products_count FROM archived_prods;

    INSERT INTO audit_logs (actor_user_id, event_type, severity, entity_type, entity_id, description, details_json)
    VALUES (
        NULL,
        'CATALOG_OPTIMIZATION_COMPLETED',
        'INFO',
        'catalog',
        'global',
        'Выполнена плановая оптимизация каталога и очистка неактивных отслеживаний',
        jsonb_build_object(
            'inactive_days_threshold', p_inactive_days,
            'paused_users_count', p_paused_users_count,
            'archived_products_count', p_archived_products_count
        )
    );
END;
$$;


-- 4.2. Процедура №2: Ручное управление подпиской пользователя администратором с аудитом (UC-24)
CREATE OR REPLACE PROCEDURE sp_admin_grant_subscription(
    p_admin_id BIGINT,
    p_target_user_id BIGINT,
    p_plan_code VARCHAR(32),
    p_duration_days INT,
    p_reason TEXT
)
LANGUAGE plpgsql
AS $$
DECLARE
    v_role_id INT;
    v_sub_id BIGINT;
BEGIN
    SELECT id INTO v_role_id FROM roles WHERE code = p_plan_code;
    IF v_role_id IS NULL THEN
        RAISE EXCEPTION 'INVALID_PLAN_CODE: Неизвестный код тарифа %', p_plan_code;
    END IF;

    UPDATE subscriptions
       SET status = 'cancelled'
     WHERE user_id = p_target_user_id
       AND status = 'active';

    IF p_plan_code = 'premium' THEN
        INSERT INTO subscriptions (user_id, plan_code, status, started_at, expires_at, granted_by_admin_id, admin_comment)
        VALUES (
            p_target_user_id,
            'premium',
            'active',
            NOW(),
            NOW() + (p_duration_days || ' days')::INTERVAL,
            p_admin_id,
            p_reason
        )
        RETURNING id INTO v_sub_id;
    END IF;

    UPDATE users
       SET role_id = v_role_id,
           updated_at = NOW()
     WHERE id = p_target_user_id;

    INSERT INTO audit_logs (actor_user_id, event_type, severity, entity_type, entity_id, description, details_json)
    VALUES (
        p_admin_id,
        'ADMIN_SUBSCRIPTION_CHANGE',
        'INFO',
        'user',
        p_target_user_id::TEXT,
        'Администратор вручную изменил тарифный план пользователя',
        jsonb_build_object(
            'target_user_id', p_target_user_id,
            'new_plan', p_plan_code,
            'duration_days', p_duration_days,
            'reason', p_reason,
            'subscription_id', v_sub_id
        )
    );
END;
$$;


-- 4.3. Процедура №3: Транзакционная запись результата скрапинга карточки товара (UC-16, UC-22)
CREATE OR REPLACE PROCEDURE sp_record_scraped_snapshot(
    p_product_id BIGINT,
    p_new_price NUMERIC(12, 2),
    p_original_price NUMERIC(12, 2),
    p_in_stock BOOLEAN,
    p_http_status INT,
    p_response_time_ms INT,
    p_user_agent VARCHAR(255),
    p_queue_name VARCHAR(64) DEFAULT 'default',
    p_error_message TEXT DEFAULT NULL
)
LANGUAGE plpgsql
AS $$
DECLARE
    v_marketplace_id INT;
    v_old_price NUMERIC(12, 2);
    v_old_in_stock BOOLEAN;
BEGIN
    SELECT marketplace_id, current_price, in_stock
      INTO v_marketplace_id, v_old_price, v_old_in_stock
      FROM products
     WHERE id = p_product_id;

    -- Записываем событие в лог скрапера
    INSERT INTO scraping_jobs_log (
        product_id, marketplace_id, queue_name, http_status,
        response_time_ms, is_antibot_block, user_agent, error_message
    )
    VALUES (
        p_product_id,
        v_marketplace_id,
        p_queue_name,
        p_http_status,
        p_response_time_ms,
        (p_http_status IN (403, 429, 503)),
        p_user_agent,
        p_error_message
    );

    -- Если 404 — товар удален с маркетплейса (UC-16 Исключение 2)
    IF p_http_status = 404 THEN
        UPDATE products
           SET status = 'archived',
               in_stock = FALSE,
               updated_at = NOW()
         WHERE id = p_product_id;
        RETURN;
    END IF;

    -- При успешном ответе (200) добавляем точку в историю цен
    -- (триггер trg_sync_product_on_price_insert сам обновит карточку товара и проверит фейковую скидку)
    IF p_http_status = 200 AND p_new_price IS NOT NULL THEN
        INSERT INTO price_history (product_id, price, original_price, in_stock, recorded_at)
        VALUES (p_product_id, p_new_price, p_original_price, p_in_stock, NOW());
    END IF;
END;
$$;


-- =============================================================================
-- 5. ПРЕДСТАВЛЕНИЯ (VIEW, 4 ШТ.)
-- =============================================================================

-- 5.1. Представление №1: Уникальные активные товары для планировщика задач Celery Beat (UC-17)
CREATE OR REPLACE VIEW v_active_products_to_scrape AS
SELECT
    p.id AS product_id,
    p.article,
    p.title,
    p.url,
    m.id AS marketplace_id,
    m.code AS marketplace_code,
    m.scrape_interval_minutes,
    p.current_price,
    p.in_stock,
    p.last_parsed_at,
    COUNT(utp.id) AS active_subscribers_count,
    BOOL_OR(r.code = 'premium') AS has_premium_subscriber,
    CASE
        WHEN p.last_parsed_at IS NULL THEN TRUE
        WHEN NOW() >= p.last_parsed_at + (m.scrape_interval_minutes || ' minutes')::INTERVAL THEN TRUE
        ELSE FALSE
    END AS is_due_for_scrape
FROM products p
JOIN marketplaces m ON m.id = p.marketplace_id
JOIN user_tracked_products utp ON utp.product_id = p.id AND utp.is_active = TRUE
JOIN users u ON u.id = utp.user_id AND u.is_blocked = FALSE
JOIN roles r ON r.id = u.role_id
WHERE p.status = 'active'
  AND m.is_active = TRUE
GROUP BY p.id, m.id;


-- 5.2. Представление №2: Детальная витрина отслеживаемых товаров пользователя (UC-05, UC-14)
CREATE OR REPLACE VIEW v_user_tracked_catalog_detailed AS
SELECT
    utp.id AS tracking_id,
    utp.user_id,
    utp.product_id,
    utp.target_price,
    utp.notify_on_restock,
    utp.is_active AS tracking_active,
    utp.custom_note,
    utp.last_notified_price,
    utp.created_at AS tracked_since,
    p.article,
    p.title,
    p.brand,
    p.url,
    p.image_url,
    p.current_price,
    p.original_price,
    p.in_stock,
    p.rating,
    p.reviews_count,
    p.is_fake_discount,
    p.real_discount_pct,
    p.historical_median_price,
    p.status AS product_status,
    p.last_parsed_at,
    m.code AS marketplace_code,
    m.name AS marketplace_name,
    c.name AS category_name,
    ROUND(p.current_price - utp.target_price, 2) AS diff_to_target_rub,
    CASE
        WHEN p.current_price <= utp.target_price THEN TRUE
        ELSE FALSE
    END AS is_target_reached
FROM user_tracked_products utp
JOIN products p ON p.id = utp.product_id
JOIN marketplaces m ON m.id = p.marketplace_id
LEFT JOIN categories c ON c.id = p.category_id;


-- 5.3. Представление №3: Дашборд состояния парсеров и Anti-Bot блокировок за 24 часа (UC-25)
CREATE OR REPLACE VIEW v_scraper_health_dashboard AS
SELECT
    m.id AS marketplace_id,
    m.code AS marketplace_code,
    m.name AS marketplace_name,
    COUNT(sjl.id) AS total_requests_24h,
    COUNT(sjl.id) FILTER (WHERE sjl.http_status = 200) AS success_requests_24h,
    COUNT(sjl.id) FILTER (WHERE sjl.http_status >= 400) AS failed_requests_24h,
    COUNT(sjl.id) FILTER (WHERE sjl.is_antibot_block = TRUE) AS antibot_blocks_24h,
    COALESCE(
        ROUND(
            (COUNT(sjl.id) FILTER (WHERE sjl.http_status = 200)::NUMERIC / NULLIF(COUNT(sjl.id), 0)) * 100.0,
            2
        ),
        100.00
    ) AS success_rate_pct,
    COALESCE(ROUND(AVG(sjl.response_time_ms), 0), 0) AS avg_response_time_ms
FROM marketplaces m
LEFT JOIN scraping_jobs_log sjl
  ON sjl.marketplace_id = m.id
 AND sjl.created_at >= NOW() - INTERVAL '24 hours'
GROUP BY m.id, m.code, m.name;


-- 5.4. Представление №4: Финансовая аналитика и конверсия подписок для администратора (UC-24)
CREATE OR REPLACE VIEW v_admin_financial_metrics AS
SELECT
    COALESCE(SUM(pay.amount) FILTER (WHERE pay.status = 'succeeded'), 0.00) AS total_revenue_rub,
    COALESCE(SUM(pay.amount) FILTER (WHERE pay.status = 'succeeded' AND pay.paid_at >= NOW() - INTERVAL '30 days'), 0.00) AS revenue_30d_rub,
    COUNT(pay.id) FILTER (WHERE pay.status = 'succeeded') AS succeeded_payments_count,
    COUNT(pay.id) FILTER (WHERE pay.status IN ('failed', 'cancelled')) AS failed_payments_count,
    (SELECT COUNT(*) FROM users) AS total_users_count,
    (SELECT COUNT(*) FROM users u JOIN roles r ON r.id = u.role_id WHERE r.code = 'premium') AS active_premium_users,
    (SELECT COUNT(*) FROM users u JOIN roles r ON r.id = u.role_id WHERE r.code = 'free') AS free_users_count,
    ROUND(
        (
            (SELECT COUNT(*)::NUMERIC FROM users u JOIN roles r ON r.id = u.role_id WHERE r.code = 'premium') /
            NULLIF((SELECT COUNT(*) FROM users u JOIN roles r ON r.id = u.role_id WHERE r.code IN ('free', 'premium')), 0)
        ) * 100.0,
        2
    ) AS premium_conversion_pct
FROM payments pay;
