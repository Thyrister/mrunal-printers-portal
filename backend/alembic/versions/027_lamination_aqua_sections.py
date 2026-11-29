"""Job card: separate Lamination and Aqua production sections; realign sheet quantity.

Revision ID: 027
Revises: 026
"""
from alembic import op
import sqlalchemy as sa

revision = "027"
down_revision = "026"
branch_labels = None
depends_on = None

_SECTIONS = ("lamination", "aqua")


def upgrade() -> None:
    for sec in _SECTIONS:
        op.add_column("print_jobs", sa.Column(f"{sec}_qty", sa.Integer(), nullable=True))
        op.add_column("print_jobs", sa.Column(f"{sec}_wastage", sa.Integer(), nullable=True))
        op.add_column("print_jobs", sa.Column(f"{sec}_net_qty", sa.Integer(), nullable=True))
        op.add_column(
            "print_jobs",
            sa.Column(f"{sec}_status", sa.String(20), nullable=False, server_default="pending"),
        )

    # The job card's Sheet Quantity is the sales order's (order qty / UPS).
    # Older job cards carried a hand-typed figure; bring them in line.
    op.execute(
        """
        UPDATE print_jobs pj
        SET sheet_quantity = o.sheet_quantity
        FROM orders o
        WHERE pj.order_id = o.id
          AND o.sheet_quantity IS NOT NULL AND o.sheet_quantity > 0
          AND pj.sheet_quantity IS DISTINCT FROM o.sheet_quantity
        """
    )
    # Printing's net quantity follows it while printing is still open.
    op.execute(
        """
        UPDATE print_jobs
        SET printing_net_qty = GREATEST(0, sheet_quantity - COALESCE(printing_wastage, 0))
        WHERE printing_status <> 'completed'
          AND printing_net_qty IS NOT NULL
          AND sheet_quantity IS NOT NULL
        """
    )


def downgrade() -> None:
    for sec in _SECTIONS:
        for suffix in ("status", "net_qty", "wastage", "qty"):
            op.drop_column("print_jobs", f"{sec}_{suffix}")
