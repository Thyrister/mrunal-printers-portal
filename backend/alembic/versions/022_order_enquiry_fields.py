"""Rename colour to printing, drop order printing size and batch no, add surface finishing.

Revision ID: 022
Revises: 021
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "022"
down_revision = "021"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("orders", "colour", new_column_name="printing")
    op.alter_column("print_jobs", "colour", new_column_name="printing")
    op.alter_column("sales_enquiries", "colour", new_column_name="printing")
    op.drop_column("orders", "paper_size")
    op.drop_column("orders", "batch_no")
    op.add_column(
        "orders",
        sa.Column("surface_finishing", JSONB, nullable=False, server_default="[]"),
    )
    op.add_column(
        "print_jobs",
        sa.Column("surface_finishing", JSONB, nullable=False, server_default="[]"),
    )
    op.execute("UPDATE dropdown_options SET category = 'printing' WHERE category = 'color'")


def downgrade() -> None:
    op.execute("UPDATE dropdown_options SET category = 'color' WHERE category = 'printing'")
    op.drop_column("print_jobs", "surface_finishing")
    op.drop_column("orders", "surface_finishing")
    op.add_column("orders", sa.Column("batch_no", sa.String(100), nullable=True))
    op.add_column("orders", sa.Column("paper_size", sa.String(100), nullable=True))
    op.alter_column("sales_enquiries", "printing", new_column_name="colour")
    op.alter_column("print_jobs", "printing", new_column_name="colour")
    op.alter_column("orders", "printing", new_column_name="colour")
