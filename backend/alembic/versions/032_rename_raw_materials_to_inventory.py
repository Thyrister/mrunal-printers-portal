"""Raw Materials are now called Inventory.

Renames the consumable_materials table (and its sequence, keys and the FK on
order_items that carries the table name) to inventory_items. Activity log
entries are moved to the new table name. Rows and ids are unchanged, and
other tables keep pointing at it through their material_id columns.

Revision ID: 032
Revises: 031
"""
from alembic import op

revision = "032"
down_revision = "031"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE consumable_materials RENAME TO inventory_items")
    op.execute("ALTER SEQUENCE consumable_materials_id_seq RENAME TO inventory_items_id_seq")
    op.execute("ALTER TABLE inventory_items RENAME CONSTRAINT consumable_materials_pkey TO inventory_items_pkey")
    op.execute("ALTER TABLE inventory_items RENAME CONSTRAINT consumable_materials_name_key TO inventory_items_name_key")
    op.execute(
        "ALTER TABLE order_items RENAME CONSTRAINT fk_order_items_material_id_consumable_materials "
        "TO fk_order_items_material_id_inventory_items"
    )
    op.execute("UPDATE audit_log SET table_name = 'inventory_items' WHERE table_name = 'consumable_materials'")


def downgrade() -> None:
    op.execute("UPDATE audit_log SET table_name = 'consumable_materials' WHERE table_name = 'inventory_items'")
    op.execute(
        "ALTER TABLE order_items RENAME CONSTRAINT fk_order_items_material_id_inventory_items "
        "TO fk_order_items_material_id_consumable_materials"
    )
    op.execute("ALTER TABLE inventory_items RENAME CONSTRAINT inventory_items_name_key TO consumable_materials_name_key")
    op.execute("ALTER TABLE inventory_items RENAME CONSTRAINT inventory_items_pkey TO consumable_materials_pkey")
    op.execute("ALTER SEQUENCE inventory_items_id_seq RENAME TO consumable_materials_id_seq")
    op.execute("ALTER TABLE inventory_items RENAME TO consumable_materials")
