"""Slitting stage for blister cards, and sales enquiries.

* Slitting: quantity, wastage and net quantity columns and a status, laid out
  like every other stage.
* Enquiries: orders.status may now also be 'enquiry' (a sales enquiry that has
  not been taken forward as an order yet).

Revision ID: 041
Revises: 040
"""
import sqlalchemy as sa
from alembic import op

revision = "041"
down_revision = "040"
branch_labels = None
depends_on = None

OLD_STATUSES = "'draft', 'confirmed', 'completed', 'cancelled', 'placed', 'received'"
NEW_STATUSES = "'enquiry', " + OLD_STATUSES


def upgrade() -> None:
    for col in ("slitting_qty", "slitting_wastage", "slitting_net_qty"):
        op.add_column("orders", sa.Column(col, sa.Integer(), nullable=True))
    op.add_column("orders", sa.Column("slitting_status", sa.String(20), nullable=False, server_default="pending"))
    op.create_check_constraint(
        "ck_orders_slitting_status", "orders", "slitting_status IN ('pending', 'in_progress', 'completed')"
    )
    op.create_check_constraint("ck_orders_slitting_wastage_non_negative", "orders", "slitting_wastage IS NULL OR slitting_wastage >= 0")
    op.drop_constraint("ck_orders_status", "orders", type_="check")
    op.create_check_constraint("ck_orders_status", "orders", f"status IN ({NEW_STATUSES})")


def downgrade() -> None:
    op.execute("DELETE FROM orders WHERE status = 'enquiry'")
    op.drop_constraint("ck_orders_status", "orders", type_="check")
    op.create_check_constraint("ck_orders_status", "orders", f"status IN ({OLD_STATUSES})")
    op.drop_constraint("ck_orders_slitting_wastage_non_negative", "orders", type_="check")
    op.drop_constraint("ck_orders_slitting_status", "orders", type_="check")
    for col in ("slitting_status", "slitting_net_qty", "slitting_wastage", "slitting_qty"):
        op.drop_column("orders", col)
