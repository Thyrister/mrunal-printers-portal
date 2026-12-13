"""Starting dropdown lists for a new install.

Paper Type, Plate Type, Printing and Sizes were typed in by hand on the first
install, so a fresh database had empty lists. Each category is filled only when
it has no options at all, so an existing install (or one whose admin has already
set them up) is left exactly as it is.

Revision ID: 044
Revises: 043
"""
import sqlalchemy as sa
from alembic import op

revision = "044"
down_revision = "043"
branch_labels = None
depends_on = None

# (category, [(label, value), ...]) in display order.
DEFAULTS = {
    "paper_type": [("350 GSM G/B Duplex", "350 GSM G/B"), ("395 GSM Multi Color", "395 GSM Multi")],
    "plate_type": [("NEW Plate", "NEW"), ("REPEAT Plate", "REPEAT")],
    "print_size": [("14x24", "14x24"), ("14x20", "14x20"), ("22x28", "22x28"), ("23x36", "23x36")],
    "printing": [("4+1 Color", "4+1 Col"), ("4 Color", "4 Color"), ("4+4 Color", "4+4 Col"), ("1 Color", "1 Color")],
}


def upgrade() -> None:
    conn = op.get_bind()
    for category, options in DEFAULTS.items():
        if conn.scalar(sa.text("SELECT 1 FROM dropdown_options WHERE category = :c LIMIT 1"), {"c": category}):
            continue
        for order, (label, value) in enumerate(options, start=1):
            conn.execute(
                sa.text(
                    "INSERT INTO dropdown_options (category, label, value, sort_order, is_active) "
                    "VALUES (:c, :l, :v, :o, true)"
                ),
                {"c": category, "l": label, "v": value, "o": order},
            )


def downgrade() -> None:
    # Nothing to undo: the options may since have been edited by an admin.
    pass
