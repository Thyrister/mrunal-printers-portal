"""Concurrency safety and data integrity.

* order_number_seq / job_number_seq: numbers come from Postgres sequences
  instead of max()+1, so parallel creates never collide.
* orders.version: optimistic-lock counter bumped on every update.
* orders.current_stage: the production stage a job card is waiting on,
  indexed so job lists can be filtered by stage.
* CHECK constraints so stock, quantities, payments and statuses cannot hold
  impossible values even if application code has a bug.

Additive only: no columns or rows are removed.

Revision ID: 033
Revises: 032
"""
from types import SimpleNamespace

import sqlalchemy as sa
from alembic import op

from app.domain.production import current_stage

revision = "033"
down_revision = "032"
branch_labels = None
depends_on = None

# The stages that existed at this revision. Frozen here so that adding a stage
# later does not change what this migration does (later migrations add theirs).
PRODUCTION_SECTIONS = (
    "printing", "uv", "lamination", "aqua", "punching", "pasting",
    "coating", "final_cutting", "packing", "transport",
)

ORDER_STATUSES = ("draft", "confirmed", "completed", "cancelled", "placed", "received")
JOB_STATUSES = ("created", "in_production", "printed", "delivered", "cancelled")
SECTION_STATUSES = ("pending", "in_progress", "completed")
NON_NEGATIVE_ORDER_INTS = (
    "qty",
    "sheet_quantity",
    "wastage_allowance",
    "plate_quantity",
    "printing_wastage",
    "uv_wastage",
    "lamination_wastage",
    "aqua_wastage",
    "punching_wastage",
    "pasting_wastage",
    "coating_wastage",
    "final_cutting_wastage",
)


def _in(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{v}'" for v in values)


CHECKS: list[tuple[str, str, str]] = [
    ("inventory_items", "ck_inventory_items_stock_non_negative", "current_stock >= 0"),
    ("inventory_items", "ck_inventory_items_threshold_non_negative", "low_stock_threshold >= 0"),
    ("orders", "ck_orders_order_type", f"order_type IN ({_in(('sale', 'purchase'))})"),
    ("orders", "ck_orders_status", f"status IN ({_in(ORDER_STATUSES)})"),
    ("orders", "ck_orders_job_status", f"job_status IS NULL OR job_status IN ({_in(JOB_STATUSES)})"),
    ("orders", "ck_orders_tax_rate", "tax_rate >= 0 AND tax_rate <= 100"),
    *[
        ("orders", f"ck_orders_{sec}_status", f"{sec}_status IN ({_in(SECTION_STATUSES)})")
        for sec in PRODUCTION_SECTIONS
    ],
    *[("orders", f"ck_orders_{col}_non_negative", f"{col} IS NULL OR {col} >= 0") for col in NON_NEGATIVE_ORDER_INTS],
    ("order_items", "ck_order_items_quantity_positive", "quantity > 0"),
    ("order_items", "ck_order_items_unit_price_non_negative", "unit_price >= 0"),
    ("purchase_payments", "ck_purchase_payments_amount_positive", "amount > 0"),
    ("job_material_allocations", "ck_job_material_allocations_assigned_positive", "quantity_assigned > 0"),
    ("job_material_allocations", "ck_job_material_allocations_used_non_negative", "quantity_used >= 0"),
]


def upgrade() -> None:
    op.execute("CREATE SEQUENCE IF NOT EXISTS order_number_seq")
    op.execute("SELECT setval('order_number_seq', COALESCE((SELECT max(order_number) FROM orders), 0) + 1, false)")
    op.execute("CREATE SEQUENCE IF NOT EXISTS job_number_seq")
    op.execute(
        "SELECT setval('job_number_seq', GREATEST(COALESCE((SELECT max(job_number) FROM orders), 99), 99) + 1, false)"
    )

    op.add_column("orders", sa.Column("version", sa.Integer(), nullable=False, server_default="1"))
    op.add_column("orders", sa.Column("current_stage", sa.String(20), nullable=True))
    op.create_index("ix_orders_current_stage", "orders", ["current_stage"])
    op.create_index("ix_orders_type_status", "orders", ["order_type", "status"])

    bind = op.get_bind()
    cols = ["id", "job_number", "job_status", "surface_finishing", "pasting"] + [f"{s}_status" for s in PRODUCTION_SECTIONS]
    rows = bind.execute(sa.text(f"SELECT {', '.join(cols)} FROM orders WHERE job_number IS NOT NULL")).mappings()
    for row in rows:
        stage = current_stage(SimpleNamespace(**row))
        bind.execute(sa.text("UPDATE orders SET current_stage = :s WHERE id = :id"), {"s": stage, "id": row["id"]})

    for table, name, expr in CHECKS:
        op.create_check_constraint(name, table, expr)


def downgrade() -> None:
    for table, name, _expr in reversed(CHECKS):
        op.drop_constraint(name, table, type_="check")
    op.drop_index("ix_orders_type_status", table_name="orders")
    op.drop_index("ix_orders_current_stage", table_name="orders")
    op.drop_column("orders", "current_stage")
    op.drop_column("orders", "version")
    op.execute("DROP SEQUENCE IF EXISTS job_number_seq")
    op.execute("DROP SEQUENCE IF EXISTS order_number_seq")
