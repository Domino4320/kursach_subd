"""Purge non-WB data, add auto_renew, and refine fake discount detection

Revision ID: 0003_wb_only_cleanup
Revises: 0002_user_pvz_and_search_indexes
Create Date: 2026-11-26 17:55:00

"""
from typing import Sequence, Union

from alembic import op

revision: str = "0003_wb_only_cleanup"
down_revision: Union[str, None] = "0002_user_pvz_and_search_indexes"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    conn = op.get_bind()
    conn.exec_driver_sql(
        """
        DELETE FROM scraping_jobs_log
         WHERE marketplace_id IN (SELECT id FROM marketplaces WHERE code <> 'wb');

        DELETE FROM products
         WHERE marketplace_id IN (SELECT id FROM marketplaces WHERE code <> 'wb');

        DELETE FROM categories
         WHERE marketplace_id IN (SELECT id FROM marketplaces WHERE code <> 'wb');

        DELETE FROM marketplaces
         WHERE code <> 'wb';

        UPDATE users
           SET pvz_settings = pvz_settings - 'ozon'
         WHERE pvz_settings IS NOT NULL AND pvz_settings ? 'ozon';

        ALTER TABLE marketplaces DROP CONSTRAINT IF EXISTS marketplaces_code_check;
        ALTER TABLE marketplaces ADD CONSTRAINT marketplaces_code_check CHECK (code IN ('wb'));

        ALTER TABLE subscriptions
            ADD COLUMN IF NOT EXISTS auto_renew BOOLEAN NOT NULL DEFAULT TRUE;

        DELETE FROM product_reviews_summary
         WHERE llm_provider LIKE 'PulsePrice%%';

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

        WITH stats AS (
            SELECT
                p.id AS pid,
                COALESCE(
                    ROUND(CAST(PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY ph.price) AS NUMERIC), 2),
                    p.current_price
                ) AS med_p,
                COALESCE(MAX(ph.price), p.current_price) AS max_p
            FROM products p
            LEFT JOIN price_history ph
              ON ph.product_id = p.id
             AND ph.recorded_at >= NOW() - INTERVAL '60 days'
            GROUP BY p.id, p.current_price
        )
        UPDATE products p
           SET historical_median_price = s.med_p,
               real_discount_pct = CASE
                   WHEN s.med_p > 0 THEN ROUND(((s.med_p - p.current_price) / s.med_p) * 100.0, 2)
                   ELSE 0.00
               END,
               is_fake_discount = CASE
                   WHEN p.original_price IS NOT NULL AND p.original_price > p.current_price AND (
                       (p.original_price > (s.med_p * 1.15) AND p.current_price >= (s.med_p * 0.95))
                       OR (
                           p.original_price > (s.med_p * 1.25)
                           AND p.original_price > (s.max_p * 1.10)
                           AND ((s.med_p - p.current_price) / NULLIF(s.med_p, 0)) < (((p.original_price - p.current_price) / NULLIF(p.original_price, 0)) * 0.5)
                       )
                   ) THEN TRUE
                   ELSE FALSE
               END
          FROM stats s
         WHERE p.id = s.pid;
        """
    )


def downgrade() -> None:
    conn = op.get_bind()
    conn.exec_driver_sql(
        """
        ALTER TABLE marketplaces DROP CONSTRAINT IF EXISTS marketplaces_code_check;
        ALTER TABLE marketplaces ADD CONSTRAINT marketplaces_code_check CHECK (code IN ('wb', 'ozon'));
        """
    )
