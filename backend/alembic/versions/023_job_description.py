"""Add orders.job_description and seed its dropdown options.

Revision ID: 023
Revises: 022
"""
from alembic import op
import sqlalchemy as sa

revision = "023"
down_revision = "022"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("orders", sa.Column("job_description", sa.String(100), nullable=True))
    op.execute(
        """
        INSERT INTO dropdown_options (category, label, value, sort_order, is_active)
        SELECT 'job_description', v.label, v.value, v.sort_order, true
        FROM (VALUES
            ('Box Carton', 'Box Carton', 1),
            ('Scrubber Card', 'Scrubber Card', 2),
            ('Job Work', 'Job Work', 3)
        ) AS v(label, value, sort_order)
        WHERE NOT EXISTS (
            SELECT 1 FROM dropdown_options d
            WHERE d.category = 'job_description' AND d.value = v.value
        )
        """
    )


def downgrade() -> None:
    op.execute("DELETE FROM dropdown_options WHERE category = 'job_description'")
    op.drop_column("orders", "job_description")
