"""Add full job card production fields (cutting, printing, UV, punching, coating, packing, transport)

Revision ID: 007
Revises: 006
"""

from alembic import op
import sqlalchemy as sa

revision = "007"
down_revision = "006"
branch_labels = None
depends_on = None

NEW_COLUMNS = [
    # CUTTING
    ("full_size", sa.String(50)),
    ("cutting_qty", sa.Integer()),
    # PRINTING
    ("printing_front", sa.String(50)),
    ("printing_back", sa.String(50)),
    ("printing_net_qty", sa.Integer()),
    ("printing_wastage", sa.Integer()),
    ("ink_c", sa.String(50)),
    ("ink_m", sa.String(50)),
    ("ink_y", sa.String(50)),
    ("ink_k", sa.String(50)),
    ("ink_sp1", sa.String(50)),
    ("ink_sp2", sa.String(50)),
    ("ink_sp3", sa.String(50)),
    ("ink_sp4", sa.String(50)),
    # UV / LAMINATION
    ("uv_qty", sa.Integer()),
    ("uv_wastage", sa.Integer()),
    ("uv_net_qty", sa.Integer()),
    ("uv_film", sa.String(100)),
    ("uv_gum", sa.String(100)),
    ("gloss_uv", sa.String(50)),
    ("matt_uv", sa.String(50)),
    ("aqua", sa.String(50)),
    # PUNCHING
    ("punching_qty", sa.Integer()),
    ("punching_wastage", sa.Integer()),
    ("punching_net_qty", sa.Integer()),
    # COATING
    ("coating_qty", sa.Integer()),
    ("coating_wastage", sa.Integer()),
    ("coating_net_qty", sa.Integer()),
    ("coating_type", sa.String(100)),
    ("food_grade", sa.String(100)),
    ("thinner", sa.String(100)),
    # FINAL CUTTING
    ("final_cutting_wastage", sa.Integer()),
    ("final_qty", sa.Integer()),
    # PACKING
    ("packing_qty", sa.Integer()),
    ("packing_bundles", sa.String(50)),
    ("packing_boxes", sa.String(50)),
    # TRANSPORT
    ("transporter", sa.String(255)),
    ("tempo", sa.String(100)),
    ("transport_address", sa.Text()),
]


def upgrade() -> None:
    for col_name, col_type in NEW_COLUMNS:
        op.add_column("print_jobs", sa.Column(col_name, col_type, nullable=True))


def downgrade() -> None:
    for col_name, _ in reversed(NEW_COLUMNS):
        op.drop_column("print_jobs", col_name)
