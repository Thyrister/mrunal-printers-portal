"""Unify Sales Orders, Job Cards, and Production into the single `orders` table.

Every Sales Order, its Job Card, and all Production section stages now live on
the exact same row in `orders` so all workflows read and update a single
database entry with zero duplication or drift.

Revision ID: 029
Revises: 028
"""
from alembic import op
import sqlalchemy as sa

revision = "029"
down_revision = "028"
branch_labels = None
depends_on = None

_SECTION_STATUSES = (
    "printing_status",
    "uv_status",
    "lamination_status",
    "aqua_status",
    "punching_status",
    "pasting_status",
    "coating_status",
    "final_cutting_status",
    "packing_status",
    "transport_status",
)


def upgrade() -> None:
    # Widen shared string columns on orders so job/order edits never truncate.
    op.alter_column("orders", "paper_type", type_=sa.String(100), existing_type=sa.String(50), existing_nullable=True)
    op.alter_column("orders", "printing", type_=sa.String(100), existing_type=sa.String(50), existing_nullable=True)

    # Job card header & cutting columns on orders
    op.add_column("orders", sa.Column("job_number", sa.Integer(), nullable=True))
    op.add_column("orders", sa.Column("job_date", sa.DateTime(timezone=True), nullable=True))
    op.add_column("orders", sa.Column("job_status", sa.String(20), nullable=True))
    op.add_column("orders", sa.Column("party_name", sa.String(255), nullable=True))
    op.add_column("orders", sa.Column("printing_size", sa.String(100), nullable=True))
    op.add_column("orders", sa.Column("full_size", sa.String(100), nullable=True))
    op.add_column("orders", sa.Column("wastage_allowance", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("orders", sa.Column("ctp_plate_type", sa.String(100), nullable=True))
    op.add_column("orders", sa.Column("plate_quantity", sa.Integer(), nullable=False, server_default="0"))

    # Production columns on orders
    op.add_column("orders", sa.Column("printing_net_qty", sa.Integer(), nullable=True))
    op.add_column("orders", sa.Column("printing_wastage", sa.Integer(), nullable=True))
    for col in ("ink_c", "ink_m", "ink_y", "ink_k", "ink_sp1", "ink_sp2", "ink_sp3", "ink_sp4"):
        op.add_column("orders", sa.Column(col, sa.String(50), nullable=True))

    for sec in ("uv", "lamination", "aqua", "punching", "pasting", "coating"):
        op.add_column("orders", sa.Column(f"{sec}_qty", sa.Integer(), nullable=True))
        op.add_column("orders", sa.Column(f"{sec}_wastage", sa.Integer(), nullable=True))
        op.add_column("orders", sa.Column(f"{sec}_net_qty", sa.Integer(), nullable=True))

    op.add_column("orders", sa.Column("uv_film", sa.String(100), nullable=True))
    op.add_column("orders", sa.Column("uv_gum", sa.String(100), nullable=True))
    for col in ("gloss_uv", "matt_uv", "aqua", "drip"):
        op.add_column("orders", sa.Column(col, sa.String(50), nullable=True))

    for col in ("coating_type", "food_grade", "thinner"):
        op.add_column("orders", sa.Column(col, sa.String(100), nullable=True))

    op.add_column("orders", sa.Column("final_cutting_wastage", sa.Integer(), nullable=True))
    op.add_column("orders", sa.Column("final_qty", sa.Integer(), nullable=True))
    op.add_column("orders", sa.Column("ready_qty", sa.Integer(), nullable=True))

    op.add_column("orders", sa.Column("packing_qty", sa.Integer(), nullable=True))
    op.add_column("orders", sa.Column("packing_bundles", sa.String(50), nullable=True))
    op.add_column("orders", sa.Column("packing_boxes", sa.String(50), nullable=True))

    op.add_column("orders", sa.Column("transporter", sa.String(255), nullable=True))
    op.add_column("orders", sa.Column("tempo", sa.String(100), nullable=True))
    op.add_column("orders", sa.Column("transport_address", sa.Text(), nullable=True))

    for status_col in _SECTION_STATUSES:
        op.add_column(
            "orders",
            sa.Column(status_col, sa.String(20), nullable=False, server_default="pending"),
        )
    op.add_column("orders", sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True))

    # Populate party_name from linked customer and default full_size from job_size.
    op.execute(
        """
        UPDATE orders o
        SET party_name = c.name
        FROM customers c
        WHERE o.customer_id = c.id AND o.party_name IS NULL
        """
    )
    op.execute(
        """
        UPDATE orders
        SET full_size = job_size
        WHERE full_size IS NULL AND job_size IS NOT NULL
        """
    )

    # Defensive: if any legacy print_jobs row had no order_id, create an order row for it first.
    op.execute(
        """
        DO $$
        DECLARE
            rec RECORD;
            new_oid INTEGER;
            next_onum INTEGER;
        BEGIN
            FOR rec IN SELECT * FROM print_jobs WHERE order_id IS NULL ORDER BY id LOOP
                SELECT COALESCE(MAX(order_number), 0) + 1 INTO next_onum FROM orders;
                INSERT INTO orders (
                    order_number, order_type, customer_id, party_name, order_date,
                    deliver_by_date, job_name, job_description, job_size, printing,
                    printing_front, printing_back, surface_finishing, punching,
                    pasting, hsl_coating, paper_type, ups, qty, sheet_quantity,
                    subtotal, tax_rate, tax_amount, total, status, notes, created_by
                ) VALUES (
                    next_onum, 'sale', rec.customer_id, rec.party_name, rec.date,
                    rec.delivery_date, rec.job_name, rec.job_description, rec.card_size, rec.printing,
                    rec.printing_front, rec.printing_back, rec.surface_finishing, rec.punching,
                    rec.pasting, rec.hsl_coating, rec.paper_type, rec.cards_per_sheet, rec.quantity, rec.sheet_quantity,
                    0, 0, 0, 0, 'confirmed', rec.instructions, rec.created_by
                ) RETURNING id INTO new_oid;
                UPDATE print_jobs SET order_id = new_oid WHERE id = rec.id;
            END LOOP;
        END $$;
        """
    )

    # Copy all job card & production data from print_jobs onto its orders row.
    op.execute(
        """
        UPDATE orders o
        SET
            job_number = pj.job_number,
            job_date = pj.date,
            job_status = pj.status,
            party_name = COALESCE(o.party_name, pj.party_name),
            customer_id = COALESCE(o.customer_id, pj.customer_id),
            job_name = COALESCE(o.job_name, pj.job_name),
            job_description = COALESCE(o.job_description, pj.job_description),
            job_size = COALESCE(o.job_size, pj.card_size),
            printing = COALESCE(o.printing, pj.printing),
            printing_front = COALESCE(o.printing_front, pj.printing_front),
            printing_back = COALESCE(o.printing_back, pj.printing_back),
            surface_finishing = CASE WHEN jsonb_array_length(o.surface_finishing) > 0 THEN o.surface_finishing ELSE pj.surface_finishing END,
            punching = CASE WHEN jsonb_array_length(o.punching) > 0 THEN o.punching ELSE pj.punching END,
            pasting = CASE WHEN jsonb_array_length(o.pasting) > 0 THEN o.pasting ELSE pj.pasting END,
            hsl_coating = CASE WHEN jsonb_array_length(o.hsl_coating) > 0 THEN o.hsl_coating ELSE pj.hsl_coating END,
            paper_type = COALESCE(o.paper_type, pj.paper_type),
            gsm = COALESCE(
                o.gsm,
                CASE WHEN pj.paper_gsm ~ '^[0-9]{1,9}$' THEN pj.paper_gsm::integer ELSE NULL END
            ),
            ups = COALESCE(o.ups, pj.cards_per_sheet),
            qty = COALESCE(o.qty, pj.quantity),
            sheet_quantity = COALESCE(o.sheet_quantity, pj.sheet_quantity),
            deliver_by_date = COALESCE(o.deliver_by_date, pj.delivery_date),
            notes = COALESCE(o.notes, pj.instructions),
            printing_size = pj.printing_size,
            full_size = COALESCE(pj.full_size, o.full_size, o.job_size),
            wastage_allowance = COALESCE(pj.wastage_allowance, 0),
            ctp_plate_type = pj.ctp_plate_type,
            plate_quantity = COALESCE(pj.plate_quantity, 0),
            printing_net_qty = pj.printing_net_qty,
            printing_wastage = pj.printing_wastage,
            ink_c = pj.ink_c,
            ink_m = pj.ink_m,
            ink_y = pj.ink_y,
            ink_k = pj.ink_k,
            ink_sp1 = pj.ink_sp1,
            ink_sp2 = pj.ink_sp2,
            ink_sp3 = pj.ink_sp3,
            ink_sp4 = pj.ink_sp4,
            uv_qty = pj.uv_qty,
            uv_wastage = pj.uv_wastage,
            uv_net_qty = pj.uv_net_qty,
            uv_film = pj.uv_film,
            uv_gum = pj.uv_gum,
            gloss_uv = pj.gloss_uv,
            matt_uv = pj.matt_uv,
            aqua = pj.aqua,
            drip = pj.drip,
            lamination_qty = pj.lamination_qty,
            lamination_wastage = pj.lamination_wastage,
            lamination_net_qty = pj.lamination_net_qty,
            aqua_qty = pj.aqua_qty,
            aqua_wastage = pj.aqua_wastage,
            aqua_net_qty = pj.aqua_net_qty,
            punching_qty = pj.punching_qty,
            punching_wastage = pj.punching_wastage,
            punching_net_qty = pj.punching_net_qty,
            pasting_qty = pj.pasting_qty,
            pasting_wastage = pj.pasting_wastage,
            pasting_net_qty = pj.pasting_net_qty,
            coating_qty = pj.coating_qty,
            coating_wastage = pj.coating_wastage,
            coating_net_qty = pj.coating_net_qty,
            coating_type = pj.coating_type,
            food_grade = pj.food_grade,
            thinner = pj.thinner,
            final_cutting_wastage = pj.final_cutting_wastage,
            final_qty = pj.final_qty,
            ready_qty = pj.ready_qty,
            packing_qty = pj.packing_qty,
            packing_bundles = pj.packing_bundles,
            packing_boxes = pj.packing_boxes,
            transporter = pj.transporter,
            tempo = pj.tempo,
            transport_address = pj.transport_address,
            printing_status = COALESCE(pj.printing_status, 'pending'),
            uv_status = COALESCE(pj.uv_status, 'pending'),
            lamination_status = COALESCE(pj.lamination_status, 'pending'),
            aqua_status = COALESCE(pj.aqua_status, 'pending'),
            punching_status = COALESCE(pj.punching_status, 'pending'),
            pasting_status = COALESCE(pj.pasting_status, 'pending'),
            coating_status = COALESCE(pj.coating_status, 'pending'),
            final_cutting_status = COALESCE(pj.final_cutting_status, 'pending'),
            packing_status = COALESCE(pj.packing_status, 'pending'),
            transport_status = COALESCE(pj.transport_status, 'pending'),
            completed_at = pj.completed_at
        FROM print_jobs pj
        WHERE o.id = pj.order_id
        """
    )

    op.create_index("ix_orders_job_number", "orders", ["job_number"], unique=True)
    op.create_index("ix_orders_job_date", "orders", ["job_date"], unique=False)
    op.create_index("ix_orders_job_status", "orders", ["job_status"], unique=False)

    # Re-point dependent foreign keys from print_jobs.id -> orders.id
    op.drop_constraint("job_material_allocations_print_job_id_fkey", "job_material_allocations", type_="foreignkey")
    op.drop_constraint("material_consumption_log_print_job_id_fkey", "material_consumption_log", type_="foreignkey")
    op.drop_constraint("print_job_update_log_print_job_id_fkey", "print_job_update_log", type_="foreignkey")
    op.drop_constraint("sales_enquiries_print_job_id_fkey", "sales_enquiries", type_="foreignkey")

    for tbl in ("job_material_allocations", "material_consumption_log", "print_job_update_log", "sales_enquiries"):
        op.execute(
            f"""
            UPDATE {tbl} t
            SET print_job_id = pj.order_id
            FROM print_jobs pj
            WHERE t.print_job_id = pj.id
            """
        )

    for tbl, ondelete in (
        ("job_material_allocations", "CASCADE"),
        ("material_consumption_log", None),
        ("print_job_update_log", "CASCADE"),
    ):
        op.drop_index(f"ix_{tbl}_print_job_id", table_name=tbl)
        op.alter_column(tbl, "print_job_id", new_column_name="order_id")
        op.create_index(f"ix_{tbl}_order_id", tbl, ["order_id"], unique=False)
        op.create_foreign_key(
            f"{tbl}_order_id_fkey",
            tbl,
            "orders",
            ["order_id"],
            ["id"],
            ondelete=ondelete,
        )

    op.create_foreign_key(
        "sales_enquiries_print_job_id_fkey",
        "sales_enquiries",
        "orders",
        ["print_job_id"],
        ["id"],
    )

    # Drop the redundant print_jobs table now that everything lives on orders.
    op.drop_table("print_jobs")


def downgrade() -> None:
    raise NotImplementedError("Downgrading unified orders table is not supported")
