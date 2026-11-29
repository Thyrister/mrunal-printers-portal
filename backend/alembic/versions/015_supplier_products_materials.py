"""Add supplier gst_number, supplier_products, supplier_materials.

Revision ID: 015
Revises: 014
Create Date: 2026-05-05
"""
from alembic import op
import sqlalchemy as sa


revision = "015"
down_revision = "014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. gst_number on suppliers (idempotent — column may already exist on some envs)
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    cols = {c["name"] for c in inspector.get_columns("suppliers")}
    if "gst_number" not in cols:
        op.add_column("suppliers", sa.Column("gst_number", sa.String(length=20), nullable=True))

    # 2. supplier_products association
    if "supplier_products" not in inspector.get_table_names():
        op.create_table(
            "supplier_products",
            sa.Column("supplier_id", sa.Integer(), sa.ForeignKey("suppliers.id", ondelete="CASCADE"), primary_key=True),
            sa.Column("product_id", sa.Integer(), sa.ForeignKey("products.id", ondelete="CASCADE"), primary_key=True),
        )
        op.create_index("ix_supplier_products_product_id", "supplier_products", ["product_id"])

    # 3. supplier_materials association
    if "supplier_materials" not in inspector.get_table_names():
        op.create_table(
            "supplier_materials",
            sa.Column("supplier_id", sa.Integer(), sa.ForeignKey("suppliers.id", ondelete="CASCADE"), primary_key=True),
            sa.Column("material_id", sa.Integer(), sa.ForeignKey("consumable_materials.id", ondelete="CASCADE"), primary_key=True),
        )
        op.create_index("ix_supplier_materials_material_id", "supplier_materials", ["material_id"])


def downgrade() -> None:
    op.drop_index("ix_supplier_materials_material_id", table_name="supplier_materials")
    op.drop_table("supplier_materials")
    op.drop_index("ix_supplier_products_product_id", table_name="supplier_products")
    op.drop_table("supplier_products")
    op.drop_column("suppliers", "gst_number")
