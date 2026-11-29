"""Add print_jobs.ready_qty (Ready Sheet)

Ready Sheet is the last step of Final Cutting: the finished card count,
Final Cutting sheets (final_qty) x cards per sheet (UPS). It is what Packing
receives, what is delivered, and what the customer is billed for. It is always
computed by the server and never entered by a user.

Existing jobs are backfilled. Packing QTY that was copied from Final Cutting
sheets is converted to the card count as well.

Revision ID: 021
Revises: 020
"""
from alembic import op
import sqlalchemy as sa

revision = "021"
down_revision = "020"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("print_jobs", sa.Column("ready_qty", sa.Integer(), nullable=True))
    op.execute(
        "UPDATE print_jobs SET packing_qty = final_qty * cards_per_sheet "
        "WHERE final_qty > 0 AND packing_qty = final_qty"
    )
    op.execute(
        "UPDATE print_jobs SET ready_qty = final_qty * cards_per_sheet "
        "WHERE final_qty > 0"
    )


def downgrade() -> None:
    op.execute(
        "UPDATE print_jobs SET packing_qty = final_qty "
        "WHERE ready_qty IS NOT NULL AND packing_qty = ready_qty"
    )
    op.drop_column("print_jobs", "ready_qty")
