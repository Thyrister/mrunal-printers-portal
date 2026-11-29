"""Billing choice on the sales order: With GST / Without GST.

- orders.billing_options: JSON list holding "with_gst" and/or "without_gst".
  The GST percentage the customer is billed at lives in the existing
  orders.tax_rate column (0 when the order is billed without GST).
- Existing sales orders are backfilled from the tax rate they already carry.

Revision ID: 030
Revises: 029
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "030"
down_revision = "029"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "orders",
        sa.Column(
            "billing_options",
            postgresql.JSONB(),
            nullable=False,
            server_default="[]",
        ),
    )
    op.execute(
        """
        UPDATE orders
        SET billing_options = CASE
            WHEN COALESCE(tax_rate, 0) > 0 THEN '["with_gst"]'::jsonb
            ELSE '["without_gst"]'::jsonb
        END
        WHERE order_type = 'sale'
        """
    )


def downgrade() -> None:
    op.drop_column("orders", "billing_options")
