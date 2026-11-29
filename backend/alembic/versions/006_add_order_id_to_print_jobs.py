"""Add order_id to print_jobs

Revision ID: 006
Revises: 005
"""
from alembic import op
import sqlalchemy as sa

revision = "006"
down_revision = "005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("print_jobs", sa.Column("order_id", sa.Integer(), sa.ForeignKey("orders.id"), nullable=True))
    op.create_index("ix_print_jobs_order_id", "print_jobs", ["order_id"])


def downgrade() -> None:
    op.drop_index("ix_print_jobs_order_id", table_name="print_jobs")
    op.drop_column("print_jobs", "order_id")
