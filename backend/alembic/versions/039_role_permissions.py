"""Editable permissions per role.

Only the changes an admin makes are stored; until then every role uses the
defaults in domain.access. Note the new manager default: managers no longer
see the dashboard, billing, cost calculator, activity logs or any money, and
cannot cancel or delete records. An admin can grant any of these back in
Settings -> Access Control.

Revision ID: 039
Revises: 038
"""
import sqlalchemy as sa
from alembic import op

revision = "039"
down_revision = "038"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "role_permissions",
        sa.Column("role", sa.String(20), primary_key=True),
        sa.Column("permission", sa.String(50), primary_key=True),
        sa.Column("allowed", sa.Boolean(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("role_permissions")
