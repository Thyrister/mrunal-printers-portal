"""Slitting choice on the order (blister cards).

Revision ID: 043
Revises: 042
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "043"
down_revision = "042"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("orders", sa.Column("slitting", JSONB, nullable=False, server_default="[]"))


def downgrade() -> None:
    op.drop_column("orders", "slitting")
