"""Job card: order mapping, Drip, and a Pasting production section.

Revision ID: 025
Revises: 024
"""
from alembic import op
import sqlalchemy as sa

revision = "025"
down_revision = "024"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("print_jobs", sa.Column("job_description", sa.String(100), nullable=True))
    op.add_column("print_jobs", sa.Column("drip", sa.String(50), nullable=True))
    op.add_column("print_jobs", sa.Column("pasting_qty", sa.Integer(), nullable=True))
    op.add_column("print_jobs", sa.Column("pasting_wastage", sa.Integer(), nullable=True))
    op.add_column("print_jobs", sa.Column("pasting_net_qty", sa.Integer(), nullable=True))
    op.add_column(
        "print_jobs",
        sa.Column("pasting_status", sa.String(20), nullable=False, server_default="pending"),
    )

    # Existing job cards pick up what their sales order already holds.
    op.execute(
        """
        UPDATE print_jobs pj
        SET job_description = o.job_description
        FROM orders o
        WHERE pj.order_id = o.id AND pj.job_description IS NULL AND o.job_description IS NOT NULL
        """
    )
    op.execute(
        """
        UPDATE print_jobs pj
        SET cutting_qty = o.sheet_quantity
        FROM orders o
        WHERE pj.order_id = o.id
          AND (pj.cutting_qty IS NULL OR pj.cutting_qty = 0)
          AND o.sheet_quantity IS NOT NULL AND o.sheet_quantity > 0
        """
    )
    op.execute(
        """
        UPDATE print_jobs
        SET coating_type = left(
            (SELECT string_agg(v, ', ') FROM jsonb_array_elements_text(hsl_coating) AS v), 100)
        WHERE jsonb_array_length(hsl_coating) > 0 AND coating_type IS NULL
        """
    )


def downgrade() -> None:
    for column in (
        "pasting_status",
        "pasting_net_qty",
        "pasting_wastage",
        "pasting_qty",
        "drip",
        "job_description",
    ):
        op.drop_column("print_jobs", column)
