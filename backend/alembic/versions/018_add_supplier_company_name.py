"""Add suppliers.company_name

Revision ID: 018
Revises: 017
"""
from alembic import op
import sqlalchemy as sa

revision = "018"
down_revision = "017"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("suppliers", sa.Column("company_name", sa.String(255), nullable=True))


def downgrade() -> None:
    op.drop_column("suppliers", "company_name")
