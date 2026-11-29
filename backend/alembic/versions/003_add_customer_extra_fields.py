"""Add customer fields: company_name, contact_person, gst_number, delivery_point, transporter

Revision ID: 003
Revises: 002
"""
from alembic import op
import sqlalchemy as sa

revision = '003'
down_revision = '002'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('customers', sa.Column('company_name', sa.String(255), nullable=True))
    op.add_column('customers', sa.Column('contact_person', sa.String(255), nullable=True))
    op.add_column('customers', sa.Column('gst_number', sa.String(50), nullable=True))
    op.add_column('customers', sa.Column('delivery_point', sa.String(255), nullable=True))
    op.add_column('customers', sa.Column('transporter', sa.String(255), nullable=True))
    # Widen phone column from 20 to 50 chars
    op.alter_column('customers', 'phone', type_=sa.String(50), existing_type=sa.String(20))


def downgrade() -> None:
    op.alter_column('customers', 'phone', type_=sa.String(20), existing_type=sa.String(50))
    op.drop_column('customers', 'transporter')
    op.drop_column('customers', 'delivery_point')
    op.drop_column('customers', 'gst_number')
    op.drop_column('customers', 'contact_person')
    op.drop_column('customers', 'company_name')
