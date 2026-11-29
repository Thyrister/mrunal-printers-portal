"""Enforce 1 print job per order (partial unique index on print_jobs.order_id).

Revision ID: 012
Revises: 011
Create Date: 2026-05-04
"""
from alembic import op


revision = "012"
down_revision = "011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Drop the duplicate-allowing pairings, if any, by failing loud — we *expect*
    # production to currently have at most one job per order. If a duplicate
    # exists, the index creation will fail and operators must clean it up first.
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_print_jobs_order_id "
        "ON print_jobs (order_id) WHERE order_id IS NOT NULL"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS uq_print_jobs_order_id")
