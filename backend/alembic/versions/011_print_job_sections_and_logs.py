"""Add per-section status, paper_gsm/ups, print_job_update_log, and material_ratios settings.

- Adds `paper_gsm`, `cards_per_sheet` to print_jobs
- Adds per-section status columns (printing/uv/punching/coating/final_cutting/packing/transport)
- Creates `print_job_update_log` table for field-level audit per section
- Seeds `material_ratios` setting with defaults from client's spreadsheet
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "011"
down_revision = "010"
branch_labels = None
depends_on = None


SECTION_STATUS_COLS = [
    "printing_status",
    "uv_status",
    "punching_status",
    "coating_status",
    "final_cutting_status",
    "packing_status",
    "transport_status",
]


def upgrade() -> None:
    # New cutting-related columns on print_jobs
    op.add_column("print_jobs", sa.Column("paper_gsm", sa.String(50), nullable=True))
    op.add_column(
        "print_jobs",
        sa.Column("cards_per_sheet", sa.Integer(), nullable=False, server_default="2"),
    )

    # Per-section status (pending / in_progress / completed)
    for col in SECTION_STATUS_COLS:
        op.add_column(
            "print_jobs",
            sa.Column(col, sa.String(20), nullable=False, server_default="pending"),
        )

    # Update log table
    op.create_table(
        "print_job_update_log",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "print_job_id",
            sa.Integer(),
            sa.ForeignKey("print_jobs.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column("section", sa.String(40), nullable=False, index=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True, index=True),
        sa.Column("user_email", sa.String(255), nullable=True),
        sa.Column("user_role", sa.String(20), nullable=True),
        sa.Column("changes", postgresql.JSONB(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
            index=True,
        ),
    )

    # Seed material_ratios setting with defaults from client's spreadsheet
    op.execute(
        """
        INSERT INTO settings (key, value)
        VALUES ('material_ratios', '{
          "cards_per_sheet": 2,
          "film_sheets_per_kg": 190,
          "gum_sheets_per_kg": 350,
          "chemical_sheets_per_lit": 625,
          "thinner_sheets_per_lit": 215
        }'::jsonb)
        ON CONFLICT (key) DO NOTHING;
        """
    )


def downgrade() -> None:
    op.execute("DELETE FROM settings WHERE key = 'material_ratios'")
    op.drop_table("print_job_update_log")
    for col in reversed(SECTION_STATUS_COLS):
        op.drop_column("print_jobs", col)
    op.drop_column("print_jobs", "cards_per_sheet")
    op.drop_column("print_jobs", "paper_gsm")
