"""Stored invoices.

* invoices / invoice_lines: the bill frozen as it was issued.
* invoice_counters: gapless numbering per financial year (MP/2026-27/0001).
* Sales orders that exist now keep their old MP-INV-NNNN number when their
  invoice is issued; the highest such order number is recorded in settings.

Revision ID: 035
Revises: 034
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "035"
down_revision = "034"
branch_labels = None
depends_on = None

LEGACY_CUTOFF_SETTING = "legacy_invoice_max_order_number"


def upgrade() -> None:
    op.create_table(
        "invoices",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("invoice_number", sa.String(30), nullable=False, unique=True),
        sa.Column("financial_year", sa.String(7), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=True),
        sa.Column("order_id", sa.Integer(), sa.ForeignKey("orders.id"), nullable=False),
        sa.Column("invoice_date", sa.Date(), nullable=False),
        sa.Column("with_gst", sa.Boolean(), nullable=False),
        sa.Column("seller", JSONB(), nullable=False),
        sa.Column("buyer", JSONB(), nullable=False),
        sa.Column("meta", JSONB(), nullable=False),
        sa.Column("subtotal", sa.Numeric(14, 2), nullable=False),
        sa.Column("tax_rate", sa.Numeric(5, 2), nullable=False),
        sa.Column("tax_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("total", sa.Numeric(14, 2), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="issued"),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("cancelled_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancel_reason", sa.String(500), nullable=True),
        sa.CheckConstraint("status IN ('issued', 'cancelled')", name="ck_invoices_status"),
        sa.CheckConstraint("subtotal >= 0 AND tax_amount >= 0 AND total >= 0", name="ck_invoices_amounts_nonneg"),
        sa.CheckConstraint("tax_rate >= 0 AND tax_rate <= 100", name="ck_invoices_tax_rate"),
    )
    op.create_index("ix_invoices_financial_year", "invoices", ["financial_year"])
    op.create_index("ix_invoices_order_id", "invoices", ["order_id"])
    op.create_index("uq_invoices_order_issued", "invoices", ["order_id"], unique=True,
                    postgresql_where=sa.text("status = 'issued'"))

    op.create_table(
        "invoice_lines",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("invoice_id", sa.Integer(), sa.ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("hsn", sa.String(20), nullable=True),
        sa.Column("qty", sa.Numeric(14, 2), nullable=False),
        sa.Column("rate", sa.Numeric(14, 2), nullable=False),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.CheckConstraint("qty > 0", name="ck_invoice_lines_qty_positive"),
        sa.CheckConstraint("rate >= 0", name="ck_invoice_lines_rate_nonneg"),
    )
    op.create_index("ix_invoice_lines_invoice_id", "invoice_lines", ["invoice_id"])

    op.create_table(
        "invoice_counters",
        sa.Column("financial_year", sa.String(7), primary_key=True),
        sa.Column("last_sequence", sa.Integer(), nullable=False, server_default="0"),
    )

    op.execute(sa.text(f"""
        INSERT INTO settings (key, value)
        SELECT '{LEGACY_CUTOFF_SETTING}', jsonb_build_object('order_number', MAX(order_number))
        FROM orders WHERE order_type = 'sale'
        HAVING MAX(order_number) IS NOT NULL
        ON CONFLICT (key) DO NOTHING
    """))


def downgrade() -> None:
    op.execute(sa.text(f"DELETE FROM settings WHERE key = '{LEGACY_CUTOFF_SETTING}'"))
    op.drop_table("invoice_counters")
    op.drop_index("ix_invoice_lines_invoice_id", table_name="invoice_lines")
    op.drop_table("invoice_lines")
    op.drop_index("uq_invoices_order_issued", table_name="invoices")
    op.drop_index("ix_invoices_order_id", table_name="invoices")
    op.drop_index("ix_invoices_financial_year", table_name="invoices")
    op.drop_table("invoices")
