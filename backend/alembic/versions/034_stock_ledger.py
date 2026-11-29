"""Append-only stock ledger.

* stock_movements: one row per stock change with the balance after it.
  inventory_items.current_stock stays as the cached total.
* Each item with stock gets an "opening" movement for its current balance,
  so the ledger sums to current_stock from day one.
* current_stock / total_consumed widen to 4 decimals to match allocations.

Revision ID: 034
Revises: 033
"""
import sqlalchemy as sa
from alembic import op

revision = "034"
down_revision = "033"
branch_labels = None
depends_on = None

KINDS = ("opening", "purchase", "po_receipt", "po_reversal", "sale_issue", "sale_return",
         "job_issue", "job_return", "adjustment")


def upgrade() -> None:
    op.alter_column("inventory_items", "current_stock", type_=sa.Numeric(14, 4), existing_nullable=False)
    op.alter_column("inventory_items", "total_consumed", type_=sa.Numeric(14, 4), existing_nullable=False)

    op.create_table(
        "stock_movements",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("material_id", sa.Integer(), sa.ForeignKey("inventory_items.id"), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("quantity", sa.Numeric(14, 4), nullable=False),
        sa.Column("balance_after", sa.Numeric(14, 4), nullable=False),
        sa.Column("order_id", sa.Integer(), sa.ForeignKey("orders.id", ondelete="SET NULL"), nullable=True),
        sa.Column("note", sa.String(500), nullable=True),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("quantity <> 0", name="ck_stock_movements_quantity_nonzero"),
        sa.CheckConstraint("balance_after >= 0", name="ck_stock_movements_balance_nonneg"),
        sa.CheckConstraint("kind IN (" + ", ".join(f"'{k}'" for k in KINDS) + ")", name="ck_stock_movements_kind"),
    )
    op.create_index("ix_stock_movements_material_created", "stock_movements", ["material_id", "created_at"])
    op.create_index("ix_stock_movements_order_id", "stock_movements", ["order_id"])

    op.execute(
        """
        INSERT INTO stock_movements (material_id, kind, quantity, balance_after, note)
        SELECT id, 'opening', current_stock, current_stock, 'Opening balance when the stock ledger started'
        FROM inventory_items
        WHERE current_stock > 0
        ORDER BY id
        """
    )


def downgrade() -> None:
    op.drop_index("ix_stock_movements_order_id", table_name="stock_movements")
    op.drop_index("ix_stock_movements_material_created", table_name="stock_movements")
    op.drop_table("stock_movements")
    op.alter_column("inventory_items", "total_consumed", type_=sa.Numeric(12, 2), existing_nullable=False)
    op.alter_column("inventory_items", "current_stock", type_=sa.Numeric(12, 2), existing_nullable=False)
