"""Printing front/back counts and wastage allowance.

- orders.printing_front / printing_back: whole numbers entered on the sales order.
- print_jobs.printing_front / printing_back: String(50) -> Integer (read-only on the job card).
- print_jobs.wastage_allowance: sheets the operators may waste before the sheet quantity starts dropping.
- Job cards take Order QTY and Sheet Quantity from their sales order; bring older rows in line.

Revision ID: 028
Revises: 027
"""
from alembic import op
import sqlalchemy as sa

revision = "028"
down_revision = "027"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("orders", sa.Column("printing_front", sa.Integer(), nullable=True))
    op.add_column("orders", sa.Column("printing_back", sa.Integer(), nullable=True))

    # Anything that is not a plain whole number cannot be kept as an integer.
    for col in ("printing_front", "printing_back"):
        op.execute(
            f"""
            ALTER TABLE print_jobs
            ALTER COLUMN {col} TYPE INTEGER
            USING (CASE WHEN {col} ~ '^[0-9]{{1,9}}$' THEN {col}::integer ELSE NULL END)
            """
        )

    op.add_column(
        "print_jobs",
        sa.Column("wastage_allowance", sa.Integer(), nullable=False, server_default="0"),
    )

    # Order QTY and Sheet Quantity on a job card always come from its order.
    op.execute(
        """
        UPDATE print_jobs pj
        SET quantity = o.qty
        FROM orders o
        WHERE pj.order_id = o.id
          AND o.qty IS NOT NULL AND o.qty > 0
          AND pj.quantity IS DISTINCT FROM o.qty
        """
    )
    op.execute(
        """
        UPDATE print_jobs pj
        SET sheet_quantity = COALESCE(
            NULLIF(o.sheet_quantity, 0),
            CASE WHEN o.qty > 0 AND o.ups > 0 THEN CEIL(o.qty::numeric / o.ups)::integer END
        )
        FROM orders o
        WHERE pj.order_id = o.id
          AND COALESCE(
                NULLIF(o.sheet_quantity, 0),
                CASE WHEN o.qty > 0 AND o.ups > 0 THEN CEIL(o.qty::numeric / o.ups)::integer END
              ) IS NOT NULL
          AND pj.sheet_quantity IS DISTINCT FROM COALESCE(
                NULLIF(o.sheet_quantity, 0),
                CASE WHEN o.qty > 0 AND o.ups > 0 THEN CEIL(o.qty::numeric / o.ups)::integer END
              )
        """
    )


def downgrade() -> None:
    op.drop_column("print_jobs", "wastage_allowance")
    for col in ("printing_front", "printing_back"):
        op.execute(f"ALTER TABLE print_jobs ALTER COLUMN {col} TYPE VARCHAR(50) USING {col}::text")
    op.drop_column("orders", "printing_back")
    op.drop_column("orders", "printing_front")
