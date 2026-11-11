# PULSE//PRICE — Швейцарский аналитический терминал цен и мониторинга маркетплейсов

Полнофункциональный курсовой проект по дисциплине **«Системы управления базами данных (СУБД)»**, реализующий все **27 пользовательских, премиальных, системных и администраторских прецедентов (UC-01 — UC-27)**.

---

## 🚀 Быстрый запуск в Docker (в 1 команду)

```bash
docker compose up --build -d
```

После запуска сервисы доступны по адресам:
- **Веб-терминал и Админ-консоль (Vue 3 + Tailwind CSS):** [http://localhost:5173](http://localhost:5173)
- **Swagger / OpenAPI документация бэкенда (FastAPI):** [http://localhost:8000/docs](http://localhost:8000/docs)
- **PostgreSQL 16 (внешний порт для DBeaver / DataGrip / pgAdmin):** `localhost:5433` (User: `pulseprice`, Pass: `pulseprice_secret`, DB: `pulseprice_db`)
- **Redis 7:** `localhost:6380`

### Демо-аккаунты (доступны в 1 клик прямо на экране входа):
| Роль | Email | Пароль | Доступные сценарии |
| :--- | :--- | :--- | :--- |
| **Root Администратор** | `admin@pulseprice.ru` | `Admin123!` | Отдельный Админ-терминал (`/admin`), UC-23..UC-27 + все PRO-функции |
| **PRO Аналитик (Premium)** | `pro@pulseprice.ru` | `Premium123!` | Лимит 100 товаров, ИИ-выжимка отзывов, поиск аналогов, прогноз цен, экспорт CSV/JSON/PDF (UC-11..UC-15) |
| **Базовый (Free)** | `free@pulseprice.ru` | `User123!` | Лимит 5 товаров, радар цен, привязка Telegram, оплата PRO через шлюз (UC-03..UC-10) |

---

## 🐘 Архитектура СУБД PostgreSQL (для пояснительной записки)

Полный DDL-скрипт со всеми объектами находится в файле [`database/schema_and_objects.sql`](database/schema_and_objects.sql).

### 1. Таблицы (15 таблиц в 3-й нормальной форме):
1. `roles` — справочник тарифных планов и лимитов (`guest`, `free`, `premium`, `admin`).
2. `users` — учетные записи пользователей, статус блокировки и метка активности `last_active_at`.
3. `user_sessions` — активные JWT Refresh-сессии для мгновенного отзыва при бане.
4. `user_notification_channels` — верифицированные каналы уведомлений (Telegram `chat_id`, Webhook).
5. `marketplaces` — справочник маркетплейсов (`wb`, `ozon`) и интервалов опроса.
6. `categories` — категории каталога для поиска аналогов.
7. `products` — глобальный каталог товаров с флагами фейковых скидок (`is_fake_discount`, `real_discount_pct`, `historical_median_price`).
8. `user_tracked_products` — таблица связей «Пользователь — Товар» с целевой ценой (`target_price`).
9. `price_history` — временной ряд котировок цен и статуса наличия.
10. `product_reviews_summary` — долговечный кэш ИИ-выжимок по отзывам с TTL (`expires_at`).
11. `price_alerts_log` — журнал отправленных уведомлений (защита от повторного спама на том же уровне цены).
12. `subscriptions` — история и сроки действия подписок PRO.
13. `payments` — транзакции платежного шлюза и статус проверки криптографической подписи Webhook.
14. `scraping_jobs_log` — телеметрия парсинга, время отклика МП и события Anti-Bot (HTTP 429/403).
15. `audit_logs` — системный журнал аудита действий администраторов и ошибок (`INFO`, `WARNING`, `ERROR`).

### 2. Триггеры PL/pgSQL (5 шт.):
- **`trg_check_tracking_limit`** (`BEFORE INSERT OR UPDATE ON user_tracked_products`) — контролирует на уровне СУБД непревышение лимита отслеживаемых товаров согласно роли пользователя (UC-04).
- **`trg_sync_product_on_price_insert`** (`AFTER INSERT ON price_history`) — при записи новой точки цены автоматически обновляет карточку товара, считает 60-дневную медиану (`PERCENTILE_CONT(0.5)`) и выставляет флаг `is_fake_discount = TRUE`, если продавец завысил зачеркнутую цену (UC-14, UC-16).
- **`trg_handle_tracking_lifecycle`** (`AFTER INSERT OR UPDATE OR DELETE ON user_tracked_products`) — автоматически переводит товар в статус `inactive`, если у него не осталось активных подписчиков, и возвращает в `active` при новом добавлении (UC-07).
- **`trg_enforce_user_block`** (`BEFORE UPDATE OF is_blocked ON users`) — при блокировке пользователя администратором автоматически отзывает все его JWT-сессии в `user_sessions`, деактивирует его отслеживания (останавливая парсинг эксклюзивных товаров) и создает запись в `audit_logs` (UC-23).
- **`trg_upgrade_role_on_payment`** (`BEFORE UPDATE OF status ON payments`) — при подтверждении оплаты (`status = 'succeeded'`) автоматически создает активную запись в `subscriptions` и повышает роль пользователя до `premium` (UC-10).

### 3. Хранимые функции (`FUNCTION`, 4 шт.):
- **`fn_get_product_price_analytics(p_product_id, p_days)`** — рассчитывает `min`, `max`, `avg`, `median` (`PERCENTILE_CONT`), стандартное отклонение (`STDDEV`) и процент изменения цены за период (UC-08).
- **`fn_find_better_alternatives(p_product_id, p_limit)`** — рассчитывает комплексный «Индекс выгоды» (`Value Score`) на основе цены, рейтинга и логарифма числа отзывов и возвращает топ лучших аналогов в категории (UC-11).
- **`fn_calculate_linear_forecast(p_product_id, p_history_days, p_forecast_days)`** — строит 7-дневный математический прогноз цен с доверительным интервалом на базе линейной регрессии PostgreSQL (`REGR_SLOPE`, `REGR_INTERCEPT`, `STDDEV`) и формирует вердикт `BUY_NOW` / `WAIT_FOR_DROP` (UC-13).
- **`fn_get_triggered_subscribers(...)`** — находит подписчиков для отправки алерта при достижении целевой цены или появлении товара в наличии (UC-18, UC-19).

### 4. Хранимые процедуры (`PROCEDURE`, 3 шт.):
- **`sp_cleanup_inactive_catalog(p_inactive_days, ...)`** — замораживает отслеживания неактивных пользователей (без Telegram и без запросов > 30 дней) и переводит неактуальные товары в `archived` с сохранением истории цен (UC-20).
- **`sp_admin_grant_subscription(...)`** — транзакционное изменение тарифа пользователя администратором с записью в журнал аудита (UC-24).
- **`sp_record_scraped_snapshot(...)`** — атомарная запись результата парсинга карточки, лога Anti-Bot и точки истории цен (UC-16, UC-22).

### 5. Представления (`VIEW`, 4 шт.):
- **`v_active_products_to_scrape`** — выборка уникальных активных товаров для планировщика Celery Beat с приоритетом для PRO-подписчиков (UC-17).
- **`v_user_tracked_catalog_detailed`** — витрина отслеживаемых товаров пользователя с расчетом дельты до целевой цены и индикатором фейковой скидки (UC-05).
- **`v_scraper_health_dashboard`** — агрегированная статистика здоровья парсеров, среднее время ответа и процент ошибок 429 за 24 часа (UC-25).
- **`v_admin_financial_metrics`** — сводные финансовые метрики: выручка, успешные/отклоненные платежи, конверсия `Free -> Premium` (UC-24).
