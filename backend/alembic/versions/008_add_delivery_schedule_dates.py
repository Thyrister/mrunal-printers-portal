"""Add delivery schedule dates to orders (received_date, deliver_by_date)

Revision ID: 008
Revises: 007
"""

from alembic import op
import sqlalchemy as sa

revision = "008"
down_revision = "007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("orders", sa.Column("received_date", sa.DateTime(timezone=True), nullable=True))
    op.add_column("orders", sa.Column("deliver_by_date", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("orders", "deliver_by_date")
    op.drop_column("orders", "received_date")
