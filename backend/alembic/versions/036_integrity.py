"""Order party constraint and foreign-key indexes.

* A sales order needs a customer and a purchase order a supplier.
* Index the foreign keys that lists and deletes filter on.

Revision ID: 036
Revises: 035
"""
from alembic import op

revision = "036"
down_revision = "035"
branch_labels = None
depends_on = None

INDEXES = (
    ("ix_orders_customer_id", "orders", "customer_id"),
    ("ix_orders_supplier_id", "orders", "supplier_id"),
    ("ix_orders_assigned_to", "orders", "assigned_to"),
    ("ix_order_items_material_id", "order_items", "material_id"),
    ("ix_stock_adjustments_material_id", "stock_adjustments", "material_id"),
)


def upgrade() -> None:
    op.create_check_constraint(
        "ck_orders_party", "orders",
        "(order_type = 'sale' AND customer_id IS NOT NULL) OR (order_type = 'purchase' AND supplier_id IS NOT NULL)",
    )
    for name, table, column in INDEXES:
        op.create_index(name, table, [column])


def downgrade() -> None:
    for name, table, _ in reversed(INDEXES):
        op.drop_index(name, table_name=table)
    op.drop_constraint("ck_orders_party", "orders", type_="check")
