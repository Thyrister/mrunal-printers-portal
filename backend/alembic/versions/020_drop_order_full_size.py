"""Drop orders.full_size

Card Size and Full Size are the same measurement. The sales order keeps it
once, as job_size, and the job card copies that value into both of its fields.

Revision ID: 020
Revises: 019
"""
from alembic import op
import sqlalchemy as sa

revision = "020"
down_revision = "019"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_column("orders", "full_size")


def downgrade() -> None:
    op.add_column("orders", sa.Column("full_size", sa.String(50), nullable=True))
