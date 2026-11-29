"""Per-user production stages for operators.

Operators see and edit only the job cards waiting on one of their stages.
Operators that exist today are given every stage so nothing changes for them
until an admin narrows it in Settings.

Revision ID: 038
Revises: 037
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "038"
down_revision = "037"
branch_labels = None
depends_on = None

ALL_STAGES = ["printing", "uv", "lamination", "aqua", "punching", "pasting",
              "coating", "final_cutting", "packing", "transport"]


def upgrade() -> None:
    op.add_column("users", sa.Column("production_stages", JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")))
    op.execute(
        sa.text("UPDATE users SET production_stages = CAST(:stages AS jsonb) WHERE role = 'operator'")
        .bindparams(stages=__import__("json").dumps(ALL_STAGES))
    )


def downgrade() -> None:
    op.drop_column("users", "production_stages")
