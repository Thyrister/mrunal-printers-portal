"""Add job_material_allocations table

Revision ID: 005
Revises: 004
"""
from alembic import op
import sqlalchemy as sa

revision = '005'
down_revision = '004'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'job_material_allocations',
        sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column('print_job_id', sa.Integer(), sa.ForeignKey('print_jobs.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('material_id', sa.Integer(), sa.ForeignKey('consumable_materials.id'), nullable=False, index=True),
        sa.Column('quantity_assigned', sa.Numeric(12, 4), nullable=False),
        sa.Column('quantity_used', sa.Numeric(12, 4), nullable=False, server_default='0'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
    )


def downgrade():
    op.drop_table('job_material_allocations')
