"""Add p_task_id parameter to sp_record_scraped_snapshot

Revision ID: 0004_add_task_id_to_scrape_proc
Revises: 0003_wb_only_cleanup
Create Date: 2026-11-27 12:57:00

"""
from typing import Sequence, Union

from alembic import op

revision: str = "0004_add_task_id_to_scrape_proc"
down_revision: Union[str, None] = "0003_wb_only_cleanup"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    conn = op.get_bind()
    conn.exec_driver_sql(
        """
        DROP PROCEDURE IF EXISTS sp_record_scraped_snapshot(
            BIGINT, NUMERIC, NUMERIC, BOOLEAN, INT, INT, VARCHAR, VARCHAR, TEXT
        );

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


def downgrade() -> None:
    conn = op.get_bind()
    conn.exec_driver_sql(
        """
        DROP PROCEDURE IF EXISTS sp_record_scraped_snapshot(
            BIGINT, NUMERIC, NUMERIC, BOOLEAN, INT, INT, VARCHAR, VARCHAR, TEXT, VARCHAR
        );
        """
    )
