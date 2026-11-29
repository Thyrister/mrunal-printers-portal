"""Job card: rename cutting_qty to sheet_quantity.

Revision ID: 026
Revises: 025
"""
from alembic import op

revision = "026"
down_revision = "025"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("print_jobs", "cutting_qty", new_column_name="sheet_quantity")
    # Keep the update history readable: old log rows used the old field name.
    op.execute(
        """
        UPDATE print_job_update_log
        SET changes = (changes - 'cutting_qty')
            || jsonb_build_object('sheet_quantity', changes -> 'cutting_qty')
        WHERE jsonb_exists(changes, 'cutting_qty')
        """
    )


def downgrade() -> None:
    op.execute(
        """
        UPDATE print_job_update_log
        SET changes = (changes - 'sheet_quantity')
            || jsonb_build_object('cutting_qty', changes -> 'sheet_quantity')
        WHERE jsonb_exists(changes, 'sheet_quantity')
        """
    )
    op.alter_column("print_jobs", "sheet_quantity", new_column_name="cutting_qty")
