"""Add punching, pasting and HSL coating, and rename Scrubber Card to Blister card.

Revision ID: 024
Revises: 023
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "024"
down_revision = "023"
branch_labels = None
depends_on = None

_CHOICES = {
    "punching": ["Card Perforation", "Carton Punching", "Embossing", "Debossing", "Foiling"],
    "pasting": ["Lock Bottom", "Side Pasting", "Sweet Box"],
    "hsl_coating": ["Solvent based", "Water Based"],
}


def upgrade() -> None:
    for table in ("orders", "print_jobs"):
        for column in ("punching", "pasting", "hsl_coating"):
            op.add_column(table, sa.Column(column, JSONB, nullable=False, server_default="[]"))

    op.execute(
        """
        UPDATE dropdown_options
        SET label = 'Blister card', value = 'Blister card'
        WHERE category = 'job_description'
          AND (lower(value) = 'scrubber card' OR lower(label) = 'scrubber card')
        """
    )
    op.execute(
        """
        UPDATE orders
        SET job_description = 'Blister card'
        WHERE lower(job_description) = 'scrubber card'
        """
    )

    for category, labels in _CHOICES.items():
        for index, label in enumerate(labels, start=1):
            op.execute(
                sa.text(
                    """
                    INSERT INTO dropdown_options (category, label, value, sort_order, is_active)
                    SELECT :category, :label, :label, :sort_order, true
                    WHERE NOT EXISTS (
                        SELECT 1 FROM dropdown_options d
                        WHERE d.category = :category AND d.value = :label
                    )
                    """
                ).bindparams(category=category, label=label, sort_order=index)
            )


def downgrade() -> None:
    op.execute(
        """
        UPDATE dropdown_options
        SET label = 'Scrubber Card', value = 'Scrubber Card'
        WHERE category = 'job_description' AND value = 'Blister card'
        """
    )
    op.execute(
        """
        UPDATE orders SET job_description = 'Scrubber Card'
        WHERE job_description = 'Blister card'
        """
    )
    op.execute("DELETE FROM dropdown_options WHERE category IN ('punching', 'pasting', 'hsl_coating')")
    for table in ("print_jobs", "orders"):
        for column in ("hsl_coating", "pasting", "punching"):
            op.drop_column(table, column)
