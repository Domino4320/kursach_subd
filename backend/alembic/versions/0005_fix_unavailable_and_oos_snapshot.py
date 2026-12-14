"""Fix sp_record_scraped_snapshot and analytics functions for 404 and OOS products

Revision ID: 0005_fix_unavailable_and_oos_snapshot
Revises: 0004_add_task_id_to_scrape_proc
Create Date: 2026-12-14 18:00:00

"""
from typing import Sequence, Union

from alembic import op

revision: str = "0005_fix_unavailable_oos"
down_revision: Union[str, None] = "0004_add_task_id_to_scrape_proc"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    conn = op.get_bind()
    conn.exec_driver_sql(
        """
        DELETE FROM price_history WHERE price <= 0;

        CREATE OR REPLACE FUNCTION fn_trg_sync_product_on_price_insert()
        RETURNS TRIGGER
        LANGUAGE plpgsql
        AS $$
        DECLARE
            v_median_price NUMERIC(12, 2);
            v_max_price NUMERIC(12, 2);
            v_is_fake BOOLEAN := FALSE;
            v_real_discount NUMERIC(6, 2) := 0.00;
        BEGIN
            SELECT
                ROUND(CAST(PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY ph.price) AS NUMERIC), 2),
                MAX(ph.price)
              INTO v_median_price, v_max_price
              FROM price_history ph
             WHERE ph.product_id = NEW.product_id
               AND ph.price > 0
               AND ph.recorded_at >= NOW() - INTERVAL '60 days';

            IF v_median_price IS NULL OR v_median_price <= 0 THEN
                v_median_price := NEW.price;
            END IF;
            IF v_max_price IS NULL OR v_max_price <= 0 THEN
                v_max_price := NEW.price;
            END IF;

            IF NEW.original_price IS NOT NULL AND NEW.original_price > NEW.price THEN
                IF NEW.original_price > (v_median_price * 1.15) AND NEW.price >= (v_median_price * 0.95) THEN
                    v_is_fake := TRUE;
                ELSIF NEW.original_price > (v_median_price * 1.25)
                  AND NEW.original_price > (v_max_price * 1.10)
                  AND ((v_median_price - NEW.price) / NULLIF(v_median_price, 0)) < (((NEW.original_price - NEW.price) / NULLIF(NEW.original_price, 0)) * 0.5) THEN
                    v_is_fake := TRUE;
                END IF;
            END IF;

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
               AND ph.price > 0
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
                    WHEN v_first_price IS NOT NULL AND v_first_price > 0 AND p.current_price > 0
                    THEN ROUND(((p.current_price - v_first_price) / v_first_price) * 100.0, 2)
                    ELSE 0.00
                END AS price_change_pct,
                p.is_fake_discount,
                p.real_discount_pct
            FROM products p
            LEFT JOIN price_history ph
              ON ph.product_id = p.id
             AND ph.price > 0
            WHERE p.id = p_product_id
            GROUP BY p.id;
        END;
        $$;

        CREATE OR REPLACE PROCEDURE sp_record_scraped_snapshot(
            p_product_id BIGINT,
            p_new_price NUMERIC(12, 2),
            p_original_price NUMERIC(12, 2),
            p_in_stock BOOLEAN,
            p_http_status INT,
            p_response_time_ms INT,
            p_user_agent VARCHAR(255),
            p_queue_name VARCHAR(64) DEFAULT 'default',
            p_error_message TEXT DEFAULT NULL,
            p_task_id VARCHAR(128) DEFAULT NULL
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

            INSERT INTO scraping_jobs_log (
                product_id, marketplace_id, task_id, queue_name, http_status,
                response_time_ms, is_antibot_block, user_agent, error_message
            )
            VALUES (
                p_product_id,
                v_marketplace_id,
                p_task_id,
                p_queue_name,
                p_http_status,
                p_response_time_ms,
                (p_http_status IN (401, 403, 429, 498, 503)),
                p_user_agent,
                p_error_message
            );

            IF p_http_status = 404 THEN
                UPDATE products
                   SET status = 'unavailable',
                       in_stock = FALSE,
                       current_price = 0,
                       original_price = NULL,
                       is_fake_discount = FALSE,
                       real_discount_pct = 0,
                       last_parsed_at = NOW(),
                       updated_at = NOW()
                 WHERE id = p_product_id;
                RETURN;
            END IF;

            IF p_http_status = 200 AND (p_in_stock = FALSE OR p_new_price IS NULL OR p_new_price <= 0) THEN
                UPDATE products
                   SET in_stock = FALSE,
                       current_price = 0,
                       original_price = NULL,
                       is_fake_discount = FALSE,
                       real_discount_pct = 0,
                       status = CASE WHEN status = 'unavailable' THEN 'active' ELSE status END,
                       last_parsed_at = NOW(),
                       updated_at = NOW()
                 WHERE id = p_product_id;
                RETURN;
            END IF;

            IF p_http_status = 200 AND p_in_stock = TRUE AND p_new_price IS NOT NULL AND p_new_price > 0 THEN
                UPDATE products
                   SET status = 'active'
                 WHERE id = p_product_id
                   AND status = 'unavailable';

                INSERT INTO price_history (product_id, price, original_price, in_stock, recorded_at)
                VALUES (p_product_id, p_new_price, p_original_price, p_in_stock, NOW());
            END IF;
        END;
        $$;
        """
    )


def downgrade() -> None:
    conn = op.get_bind()
    conn.exec_driver_sql(
        """
        CREATE OR REPLACE PROCEDURE sp_record_scraped_snapshot(
            p_product_id BIGINT,
            p_new_price NUMERIC(12, 2),
            p_original_price NUMERIC(12, 2),
            p_in_stock BOOLEAN,
            p_http_status INT,
            p_response_time_ms INT,
            p_user_agent VARCHAR(255),
            p_queue_name VARCHAR(64) DEFAULT 'default',
            p_error_message TEXT DEFAULT NULL,
            p_task_id VARCHAR(128) DEFAULT NULL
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

            INSERT INTO scraping_jobs_log (
                product_id, marketplace_id, task_id, queue_name, http_status,
                response_time_ms, is_antibot_block, user_agent, error_message
            )
            VALUES (
                p_product_id,
                v_marketplace_id,
                p_task_id,
                p_queue_name,
                p_http_status,
                p_response_time_ms,
                (p_http_status IN (403, 429, 503)),
                p_user_agent,
                p_error_message
            );

            IF p_http_status = 404 THEN
                UPDATE products
                   SET status = 'archived',
                       in_stock = FALSE,
                       updated_at = NOW()
                 WHERE id = p_product_id;
                RETURN;
            END IF;

            IF p_http_status = 200 AND p_new_price IS NOT NULL THEN
                INSERT INTO price_history (product_id, price, original_price, in_stock, recorded_at)
                VALUES (p_product_id, p_new_price, p_original_price, p_in_stock, NOW());
            END IF;
        END;
        $$;
        """
    )
