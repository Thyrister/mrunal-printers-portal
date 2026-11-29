"""Extend order_items: nullable product_id, add material_id and unit, decimal quantity.

Revision ID: 016
Revises: 015
Create Date: 2026-05-05
"""
from alembic import op
import sqlalchemy as sa


revision = "016"
down_revision = "015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    cols = {c["name"]: c for c in inspector.get_columns("order_items")}

    # product_id -> nullable
    if "product_id" in cols and not cols["product_id"]["nullable"]:
        op.alter_column("order_items", "product_id", existing_type=sa.Integer(), nullable=True)

    # material_id (nullable FK)
    if "material_id" not in cols:
        op.add_column("order_items", sa.Column("material_id", sa.Integer(), nullable=True))
        op.create_foreign_key(
            "fk_order_items_material_id_consumable_materials",
            "order_items", "consumable_materials",
            ["material_id"], ["id"],
        )

    # unit column
    if "unit" not in cols:
        op.add_column("order_items", sa.Column("unit", sa.String(length=20), nullable=True))

    # quantity Integer -> Numeric(12,3)
    if "quantity" in cols:
        col_type = str(cols["quantity"]["type"]).lower()
        if "integer" in col_type or col_type.startswith("int"):
            op.alter_column(
                "order_items", "quantity",
                existing_type=sa.Integer(),
                type_=sa.Numeric(12, 3),
                postgresql_using="quantity::numeric(12,3)",
            )


def downgrade() -> None:
    op.alter_column(
        "order_items", "quantity",
        existing_type=sa.Numeric(12, 3),
        type_=sa.Integer(),
        postgresql_using="quantity::integer",
    )
    op.drop_column("order_items", "unit")
    op.drop_constraint("fk_order_items_material_id_consumable_materials", "order_items", type_="foreignkey")
    op.drop_column("order_items", "material_id")
    op.alter_column("order_items", "product_id", existing_type=sa.Integer(), nullable=False)
