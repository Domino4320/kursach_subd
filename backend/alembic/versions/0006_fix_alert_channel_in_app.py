"""Fix fn_get_triggered_subscribers channel fallback to in_app and backfill logs

Revision ID: 0006_fix_alert_channel_in_app
Revises: 0005_fix_unavailable_oos
Create Date: 2026-12-14 18:20:00

"""
from typing import Sequence, Union

from alembic import op

revision: str = "0006_fix_alert_channel_in_app"
down_revision: Union[str, None] = "0005_fix_unavailable_oos"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    conn = op.get_bind()
    conn.exec_driver_sql(
        """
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
                CASE
                    WHEN unc.channel_type IS NOT NULL AND COALESCE(BTRIM(unc.destination), '') <> ''
                        THEN unc.channel_type::VARCHAR(32)
                    ELSE 'in_app'::VARCHAR(32)
                END AS channel_type,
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
                  (p_old_in_stock = FALSE AND p_new_in_stock = TRUE AND utp.notify_on_restock = TRUE)
                  OR
                  (
                      p_new_in_stock = TRUE
                      AND p_new_price <= utp.target_price
                      AND (utp.last_notified_price IS NULL OR utp.last_notified_price > p_new_price)
                  )
              );
        END;
        $$;

        UPDATE price_alerts_log pal
           SET channel_type = 'in_app'
         WHERE pal.channel_type = 'telegram'
           AND NOT EXISTS (
               SELECT 1
                 FROM user_notification_channels unc
                WHERE unc.user_id = pal.user_id
                  AND unc.channel_type = 'telegram'
                  AND unc.is_enabled = TRUE
                  AND COALESCE(BTRIM(unc.destination), '') <> ''
           );
        """
    )


def downgrade() -> None:
    conn = op.get_bind()
    conn.exec_driver_sql(
        """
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
                  (p_old_in_stock = FALSE AND p_new_in_stock = TRUE AND utp.notify_on_restock = TRUE)
                  OR
                  (
                      p_new_in_stock = TRUE
                      AND p_new_price <= utp.target_price
                      AND (utp.last_notified_price IS NULL OR utp.last_notified_price > p_new_price)
                  )
              );
        END;
        $$;
        """
    )
