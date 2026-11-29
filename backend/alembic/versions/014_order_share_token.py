"""Add share_token to orders for public tracking page.

Revision ID: 014
Revises: 013
Create Date: 2026-05-05
"""
from alembic import op
import sqlalchemy as sa


revision = "014"
down_revision = "013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "orders",
        sa.Column("share_token", sa.String(length=64), nullable=True),
    )
    op.create_index(
        "ix_orders_share_token",
        "orders",
        ["share_token"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index("ix_orders_share_token", table_name="orders")
    op.drop_column("orders", "share_token")
