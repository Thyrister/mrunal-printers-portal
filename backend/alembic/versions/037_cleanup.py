"""Drop the removed flow prototype's tables and match columns to the models.

* sales_enquiries, material_requirements, purchase_requests and
  purchase_request_events belonged to the department-flow prototype, which
  has been removed. They are empty.
* Timestamps and flags that always get a server default become NOT NULL.

Revision ID: 037
Revises: 036
"""
import sqlalchemy as sa
from alembic import op

revision = "037"
down_revision = "036"
branch_labels = None
depends_on = None

FLOW_TABLES = ("purchase_request_events", "purchase_requests", "material_requirements", "sales_enquiries")

# (table, column, value for any legacy NULL)
NOT_NULL = (
    ("audit_log", "created_at", "now()"),
    ("customers", "is_active", "true"),
    ("customers", "created_at", "now()"),
    ("customers", "updated_at", "now()"),
    ("dropdown_options", "sort_order", "0"),
    ("dropdown_options", "is_active", "true"),
    ("inventory_items", "created_at", "now()"),
    ("inventory_items", "updated_at", "now()"),
    ("job_material_allocations", "created_at", "now()"),
    ("material_consumption_log", "created_at", "now()"),
    ("material_purchases", "created_at", "now()"),
    ("notifications", "is_read", "false"),
    ("notifications", "created_at", "now()"),
    ("orders", "created_at", "now()"),
    ("orders", "updated_at", "now()"),
    ("products", "is_active", "true"),
    ("products", "created_at", "now()"),
    ("products", "updated_at", "now()"),
    ("settings", "updated_at", "now()"),
    ("stock_adjustments", "created_at", "now()"),
    ("suppliers", "is_active", "true"),
    ("suppliers", "created_at", "now()"),
    ("suppliers", "updated_at", "now()"),
    ("users", "is_active", "true"),
    ("users", "created_at", "now()"),
    ("users", "updated_at", "now()"),
)


def upgrade() -> None:
    for table in FLOW_TABLES:
        op.execute(sa.text(f"DROP TABLE IF EXISTS {table}"))
    for table, column, fill in NOT_NULL:
        op.execute(sa.text(f"UPDATE {table} SET {column} = {fill} WHERE {column} IS NULL"))
        op.alter_column(table, column, nullable=False)


def downgrade() -> None:
    # The prototype tables are not recreated: they were empty and nothing uses them.
    for table, column, _ in reversed(NOT_NULL):
        op.alter_column(table, column, nullable=True)
