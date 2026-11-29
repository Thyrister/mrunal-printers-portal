"""Add printing-specific fields to orders

Revision ID: 004
Revises: 003
"""
from alembic import op
import sqlalchemy as sa

revision = '004'
down_revision = '003'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('orders', sa.Column('po_number', sa.String(100), nullable=True))
    op.add_column('orders', sa.Column('job_size', sa.String(100), nullable=True))
    op.add_column('orders', sa.Column('paper_size', sa.String(100), nullable=True))
    op.add_column('orders', sa.Column('batch_no', sa.String(100), nullable=True))
    op.add_column('orders', sa.Column('paper_type', sa.String(50), nullable=True))
    op.add_column('orders', sa.Column('gsm', sa.Integer(), nullable=True))
    op.add_column('orders', sa.Column('ups', sa.Integer(), nullable=True))
    op.add_column('orders', sa.Column('qty', sa.Integer(), nullable=True))
    op.add_column('orders', sa.Column('sheet_quantity', sa.Integer(), nullable=True))
    op.add_column('orders', sa.Column('rate', sa.Numeric(12, 2), nullable=True))


def downgrade():
    op.drop_column('orders', 'rate')
    op.drop_column('orders', 'sheet_quantity')
    op.drop_column('orders', 'qty')
    op.drop_column('orders', 'ups')
    op.drop_column('orders', 'gsm')
    op.drop_column('orders', 'paper_type')
    op.drop_column('orders', 'batch_no')
    op.drop_column('orders', 'paper_size')
    op.drop_column('orders', 'job_size')
    op.drop_column('orders', 'po_number')
