"""Initial 15-table schema, PL/pgSQL triggers, functions, procedures, and views

Revision ID: 0001_initial_schema
Revises: 
Create Date: 2026-11-12 07:00:00

"""
from pathlib import Path
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    sql_dir = Path("/app/database")
    if not sql_dir.exists():
        sql_dir = Path(__file__).resolve().parents[3] / "database"

    schema_file = sql_dir / "schema_and_objects.sql"
    seed_file = sql_dir / "seed_data.sql"

    conn = op.get_bind()
    if schema_file.exists():
        raw_sql = schema_file.read_text(encoding="utf-8").replace("%", "%%")
        conn.exec_driver_sql(raw_sql)

    # На случай обновления существующей базы гарантируем наличие колонок подтверждения почты
    conn.exec_driver_sql(
        """
        ALTER TABLE users ADD COLUMN IF NOT EXISTS is_email_verified BOOLEAN NOT NULL DEFAULT FALSE;
        ALTER TABLE users ADD COLUMN IF NOT EXISTS email_verified_at TIMESTAMPTZ;
        """
    )

    if seed_file.exists():
        raw_seed = seed_file.read_text(encoding="utf-8").replace("%", "%%")
        conn.exec_driver_sql(raw_seed)


def downgrade() -> None:
    conn = op.get_bind()
    conn.exec_driver_sql(
        """
        DROP VIEW IF EXISTS v_admin_financial_metrics CASCADE;
        DROP VIEW IF EXISTS v_scraper_health_dashboard CASCADE;
        DROP VIEW IF EXISTS v_user_tracked_catalog_detailed CASCADE;
        DROP VIEW IF EXISTS v_active_products_to_scrape CASCADE;
        DROP TABLE IF EXISTS audit_logs CASCADE;
        DROP TABLE IF EXISTS scraping_jobs_log CASCADE;
        DROP TABLE IF EXISTS payments CASCADE;
        DROP TABLE IF EXISTS subscriptions CASCADE;
        DROP TABLE IF EXISTS price_alerts_log CASCADE;
        DROP TABLE IF EXISTS product_reviews_summary CASCADE;
        DROP TABLE IF EXISTS price_history CASCADE;
        DROP TABLE IF EXISTS user_tracked_products CASCADE;
        DROP TABLE IF EXISTS products CASCADE;
        DROP TABLE IF EXISTS categories CASCADE;
        DROP TABLE IF EXISTS marketplaces CASCADE;
        DROP TABLE IF EXISTS user_notification_channels CASCADE;
        DROP TABLE IF EXISTS user_sessions CASCADE;
        DROP TABLE IF EXISTS users CASCADE;
        DROP TABLE IF EXISTS roles CASCADE;
        """
    )
