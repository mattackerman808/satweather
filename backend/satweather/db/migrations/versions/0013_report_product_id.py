"""Index metar, taf and pirep by product_id.

/api/products/{id} counts and lists the decoded reports of the product
it shows (metar/taf/pirep WHERE product_id = :id), for every product, not
only collectives. Without these indexes each request read all of metar
(11 GB by 2026-12), so product pages, and the Forecast tab's discussion
that loads through one, took minutes.

Built CONCURRENTLY so ingest keeps writing reports while metar is
scanned; that cannot run inside a transaction. An index left invalid by
an interrupted build is dropped and rebuilt.

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-09
"""

from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None

TABLES = ("metar", "taf", "pirep")


def upgrade() -> None:
    with op.get_context().autocommit_block():
        for t in TABLES:
            op.execute(
                f"""
                DO $$ BEGIN
                    IF EXISTS (SELECT 1 FROM pg_index WHERE indexrelid = to_regclass('{t}_product_id')
                               AND NOT indisvalid) THEN
                        EXECUTE 'DROP INDEX {t}_product_id';
                    END IF;
                END $$
                """
            )
            op.execute(f"CREATE INDEX CONCURRENTLY IF NOT EXISTS {t}_product_id ON {t} (product_id)")


def downgrade() -> None:
    with op.get_context().autocommit_block():
        for t in TABLES:
            op.execute(f"DROP INDEX CONCURRENTLY IF EXISTS {t}_product_id")
