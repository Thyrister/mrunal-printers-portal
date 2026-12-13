"""Stage remarks and day-end inputs.

* orders.<stage>_remarks: free text an operator leaves on each production stage.
* daily_stage_inputs: material an operator used per job card stage per working
  day, entered at the end of the day.
* operator_days: when a user was asked for their day-end inputs and when they
  handed them in.

The stage list is frozen here as of this revision.

Revision ID: 042
Revises: 041
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "042"
down_revision = "041"
branch_labels = None
depends_on = None

STAGES = ("printing", "uv", "lamination", "aqua", "punching", "pasting", "slitting",
          "coating", "final_cutting", "packing", "transport")


def upgrade() -> None:
    for stage in STAGES:
        op.add_column("orders", sa.Column(f"{stage}_remarks", sa.Text(), nullable=True))

    op.create_table(
        "daily_stage_inputs",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("user_name", sa.String(255), nullable=True),
        sa.Column("work_date", sa.Date(), nullable=False),
        sa.Column("order_id", sa.Integer(), sa.ForeignKey("orders.id", ondelete="CASCADE"), nullable=False),
        sa.Column("stage", sa.String(40), nullable=False),
        sa.Column("materials", JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("user_id", "work_date", "order_id", "stage", name="uq_daily_stage_input"),
    )
    op.create_index("ix_daily_stage_inputs_user_id", "daily_stage_inputs", ["user_id"])
    op.create_index("ix_daily_stage_inputs_work_date", "daily_stage_inputs", ["work_date"])
    op.create_index("ix_daily_stage_inputs_order_stage", "daily_stage_inputs", ["order_id", "stage"])

    op.create_table(
        "operator_days",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("work_date", sa.Date(), nullable=False),
        sa.Column("notified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("user_id", "work_date", name="uq_operator_day"),
    )
    op.create_index("ix_operator_days_work_date", "operator_days", ["work_date"])


def downgrade() -> None:
    op.drop_index("ix_operator_days_work_date", table_name="operator_days")
    op.drop_table("operator_days")
    op.drop_index("ix_daily_stage_inputs_order_stage", table_name="daily_stage_inputs")
    op.drop_index("ix_daily_stage_inputs_work_date", table_name="daily_stage_inputs")
    op.drop_index("ix_daily_stage_inputs_user_id", table_name="daily_stage_inputs")
    op.drop_table("daily_stage_inputs")
    for stage in reversed(STAGES):
        op.drop_column("orders", f"{stage}_remarks")
