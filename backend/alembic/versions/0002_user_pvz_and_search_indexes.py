"""Add user pvz_settings JSONB and trigram/composite search indexes

Revision ID: 0002_user_pvz_and_search_indexes
Revises: 0001_initial_schema
Create Date: 2026-11-18 11:00:00

"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0002_user_pvz_and_search_indexes"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    conn = op.get_bind()
    conn.exec_driver_sql(
        """
        ALTER TABLE users
            ADD COLUMN IF NOT EXISTS pvz_settings JSONB NOT NULL DEFAULT '{}'::jsonb;

        CREATE EXTENSION IF NOT EXISTS pg_trgm;

        CREATE INDEX IF NOT EXISTS idx_products_title_trgm
            ON products USING gin (title gin_trgm_ops);
        CREATE INDEX IF NOT EXISTS idx_products_article_trgm
            ON products USING gin (article gin_trgm_ops);
        CREATE INDEX IF NOT EXISTS idx_products_brand_trgm
            ON products USING gin (brand gin_trgm_ops);
        CREATE INDEX IF NOT EXISTS idx_products_mp_created_at
            ON products (marketplace_id, created_at DESC);
        CREATE INDEX IF NOT EXISTS idx_utp_user_active_created
            ON user_tracked_products (user_id, is_active, created_at DESC);
        """
    )


def downgrade() -> None:
    conn = op.get_bind()
    conn.exec_driver_sql(
        """
        DROP INDEX IF EXISTS idx_utp_user_active_created;
        DROP INDEX IF EXISTS idx_products_mp_created_at;
        DROP INDEX IF EXISTS idx_products_brand_trgm;
        DROP INDEX IF EXISTS idx_products_article_trgm;
        DROP INDEX IF EXISTS idx_products_title_trgm;
        ALTER TABLE users DROP COLUMN IF EXISTS pvz_settings;
        """
    )
