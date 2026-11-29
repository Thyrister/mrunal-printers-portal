"""Add job-card details to sales orders: job_name, colour, full_size

The job card now reads these from its linked order instead of asking for them
again, so the sales order has to capture them.

Revision ID: 019
Revises: 018
"""
from alembic import op
import sqlalchemy as sa

revision = "019"
down_revision = "018"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("orders", sa.Column("job_name", sa.String(255), nullable=True))
    op.add_column("orders", sa.Column("colour", sa.String(50), nullable=True))
    op.add_column("orders", sa.Column("full_size", sa.String(50), nullable=True))


def downgrade() -> None:
    op.drop_column("orders", "full_size")
    op.drop_column("orders", "colour")
    op.drop_column("orders", "job_name")
