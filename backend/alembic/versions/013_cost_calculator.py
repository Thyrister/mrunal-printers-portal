"""Cost Calculator: cost_calculations + cost_calculator_rates.

Revision ID: 013
Revises: 012
Create Date: 2026-05-05
"""
from alembic import op
import sqlalchemy as sa


revision = "013"
down_revision = "012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "cost_calculations",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("carton_name", sa.String(length=255), nullable=False),
        sa.Column("no_of_cartons", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("no_of_colours", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("gsm_of_duplex", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("sheet_length", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("sheet_width", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("fitting_per_sheet", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("wastage_pct", sa.Numeric(8, 2), nullable=False, server_default="0"),
        sa.Column("cost_of_duplex", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("plate_cost", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("printing_cost_per_col_per_1000", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("lam_film_length", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("lam_film_width", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("lam_cost", sa.Numeric(12, 6), nullable=False, server_default="0"),
        sa.Column("punching_cost_per_1000", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("pasting_cost_per_1000", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("e_flute_per_sheet", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("margin_pct", sa.Numeric(8, 2), nullable=False, server_default="0"),
        sa.Column("packing_forwarding", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("punch_cost", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("transport", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("box_rate", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("results", sa.JSON(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_cost_calculations_carton_name", "cost_calculations", ["carton_name"])
    op.create_index("ix_cost_calculations_created_at", "cost_calculations", ["created_at"])

    op.create_table(
        "cost_calculator_rates",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("category", sa.String(length=50), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("length", sa.Numeric(12, 2), nullable=True),
        sa.Column("width", sa.Numeric(12, 2), nullable=True),
        sa.Column("qty", sa.Numeric(12, 2), nullable=True),
        sa.Column("unit", sa.String(length=40), nullable=True),
        sa.Column("rate", sa.Numeric(12, 4), nullable=False, server_default="0"),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_cost_calculator_rates_category", "cost_calculator_rates", ["category"])

    # Seed the rate tables from the original spreadsheet (admin can edit later).
    op.execute("""
        INSERT INTO cost_calculator_rates (category, name, length, width, qty, unit, rate) VALUES
        ('uv',                  'UV',                              18,   25,   NULL, 'Sq Inch',     31),
        ('drip_off',            'Drip Off',                        18,   25,   NULL, 'Sq Inch',     0.6),
        ('uv_printing',         '5000 Qty',                        NULL, NULL, 5000, 'per col',     600),
        ('uv_printing',         '3000 Qty',                        NULL, NULL, 3000, 'per col',     800),
        ('uv_printing',         '2000 Qty',                        NULL, NULL, 2000, 'per col',     900),
        ('uv_printing',         '1000 Qty',                        NULL, NULL, 1000, 'per col',     1000),
        ('aquas_varnish',       'Size 21x32',                      21,   32,   NULL, 'Sq Inch',     350),
        ('aquas_varnish',       'Size 25x38',                      25,   38,   NULL, 'Sq Inch',     0),
        ('silver_lam',          'Silver Lamination',               NULL, NULL, NULL, 'Sq Inch',     0.45),
        ('plate',               'Plate (per col.)',                NULL, NULL, NULL, 'each',        450),
        ('gold_foiling',        'Gold Foiling',                    NULL, NULL, NULL, 'Sq Inch',     0.175),
        ('gold_foiling_die',    'Gold Foiling Die',                NULL, NULL, NULL, 'Sq Inch',     3.25),
        ('e_flute_corrugation', '15 X 20.5',                       15,   20.5, NULL, 'per sheet',   5),
        ('e_flute_corrugation', '19 X 25',                         19,   25,   NULL, 'per sheet',   6.7),
        ('e_flute_corrugation', '23 X 30',                         23,   30,   NULL, 'per sheet',   10.65),
        ('coating',             'Drum (per 35 lit)',               NULL, NULL, 35,   'litre',       160),
        ('thinner',             'Thinner (per 7500 sheets)',       NULL, NULL, 7500, 'litre',       110),
        ('printing_ink',        'C',                               NULL, NULL, NULL, 'Kg',          4),
        ('printing_ink',        'M',                               NULL, NULL, NULL, 'Kg',          36),
        ('printing_ink',        'Y',                               NULL, NULL, NULL, 'Kg',          41),
        ('printing_ink',        'K',                               NULL, NULL, NULL, 'Kg',          5)
    """)


def downgrade() -> None:
    op.drop_index("ix_cost_calculator_rates_category", table_name="cost_calculator_rates")
    op.drop_table("cost_calculator_rates")
    op.drop_index("ix_cost_calculations_created_at", table_name="cost_calculations")
    op.drop_index("ix_cost_calculations_carton_name", table_name="cost_calculations")
    op.drop_table("cost_calculations")
