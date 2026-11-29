"""Purchase order payments and GST choice.

- purchase_payments: each payment made against a purchase order. A purchase
  order can be paid in several parts until its total is covered.
- Existing purchase orders get a billing choice (With GST when they already
  carry a tax rate, otherwise Without GST).

Revision ID: 031
Revises: 030
"""
from alembic import op
import sqlalchemy as sa

revision = "031"
down_revision = "030"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "purchase_payments",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("order_id", sa.Integer(), sa.ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("paid_on", sa.Date(), nullable=False),
        sa.Column("method", sa.String(30), nullable=True),
        sa.Column("reference", sa.String(100), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.execute(
        """
        UPDATE orders
        SET billing_options = CASE
            WHEN COALESCE(tax_rate, 0) > 0 THEN '["with_gst"]'::jsonb
            ELSE '["without_gst"]'::jsonb
        END
        WHERE order_type = 'purchase' AND billing_options = '[]'::jsonb
        """
    )


def downgrade() -> None:
    op.drop_table("purchase_payments")
