"""Add order_attachments table and extend audit_log with request context fields."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "010"
down_revision = "009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Extend audit_log with richer activity-log fields
    op.add_column("audit_log", sa.Column("user_email", sa.String(255), nullable=True))
    op.add_column("audit_log", sa.Column("user_role", sa.String(20), nullable=True))
    op.add_column("audit_log", sa.Column("entity_name", sa.String(255), nullable=True))
    op.add_column("audit_log", sa.Column("ip_address", sa.String(50), nullable=True))
    op.add_column("audit_log", sa.Column("user_agent", sa.String(500), nullable=True))
    op.add_column("audit_log", sa.Column("description", sa.Text(), nullable=True))
    op.create_index("ix_audit_log_action", "audit_log", ["action"])
    op.create_index("ix_audit_log_user_id", "audit_log", ["user_id"])

    # Order attachments
    op.create_table(
        "order_attachments",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("order_id", sa.Integer(), sa.ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("original_filename", sa.String(500), nullable=False),
        sa.Column("file_path", sa.String(1000), nullable=False),
        sa.Column("file_type", sa.String(20), nullable=False),  # pdf, image
        sa.Column("mime_type", sa.String(100), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("uploaded_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("uploaded_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("order_attachments")
    op.drop_index("ix_audit_log_user_id", table_name="audit_log")
    op.drop_index("ix_audit_log_action", table_name="audit_log")
    op.drop_column("audit_log", "description")
    op.drop_column("audit_log", "user_agent")
    op.drop_column("audit_log", "ip_address")
    op.drop_column("audit_log", "entity_name")
    op.drop_column("audit_log", "user_role")
    op.drop_column("audit_log", "user_email")
