
INSERT INTO roles (code, name, max_tracked_products, can_use_ai, can_use_forecast, can_find_alternatives, can_export, monthly_price)
VALUES
    ('guest',   'Гость',                  0,   FALSE, FALSE, FALSE, FALSE, 0.00),
    ('free',    'Базовый (Free)',         5,   FALSE, FALSE, FALSE, FALSE, 0.00),
    ('premium', 'Профессиональный (PRO)', 100, TRUE,  TRUE,  TRUE,  TRUE,  490.00),
    ('admin',   'Администратор системы',  999, TRUE,  TRUE,  TRUE,  TRUE,  0.00)
ON CONFLICT (code) DO UPDATE
SET max_tracked_products = EXCLUDED.max_tracked_products,
    can_use_ai = EXCLUDED.can_use_ai,
    can_use_forecast = EXCLUDED.can_use_forecast,
    can_find_alternatives = EXCLUDED.can_find_alternatives,
    can_export = EXCLUDED.can_export,
    monthly_price = EXCLUDED.monthly_price;

INSERT INTO marketplaces (code, name, base_url, scrape_interval_minutes, rate_limit_per_min, is_active)
VALUES
    ('wb', 'Wildberries', 'https://www.wildberries.ru', 30, 35, TRUE)
ON CONFLICT (code) DO NOTHING;

INSERT INTO categories (marketplace_id, external_slug, name)
VALUES
    ((SELECT id FROM marketplaces WHERE code = 'wb'), 'headphones', 'Беспроводные наушники и аудиотехника'),
    ((SELECT id FROM marketplaces WHERE code = 'wb'), 'monitors',   'Игровые и профессиональные мониторы'),
    ((SELECT id FROM marketplaces WHERE code = 'wb'), 'keyboards',  'Механические клавиатуры и периферия')
ON CONFLICT (marketplace_id, external_slug) DO NOTHING;
