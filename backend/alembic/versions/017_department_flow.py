"""Department flow prototype: sales enquiries, material requirements, purchase requests.

Revision ID: 017
Revises: 016
"""
from alembic import op
import sqlalchemy as sa


revision = "017"
down_revision = "016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "sales_enquiries",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("enquiry_number", sa.Integer(), nullable=False),
        sa.Column("customer_name", sa.String(255), nullable=False),
        sa.Column("company_name", sa.String(255), nullable=False),
        sa.Column("job_name", sa.String(255), nullable=False),
        sa.Column("size", sa.String(100), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("customer_id", sa.Integer(), sa.ForeignKey("customers.id"), nullable=True),
        sa.Column("contact_person", sa.String(255), nullable=True),
        sa.Column("phone", sa.String(50), nullable=True),
        sa.Column("email", sa.String(255), nullable=True),
        sa.Column("city", sa.String(100), nullable=True),
        sa.Column("paper_type", sa.String(100), nullable=True),
        sa.Column("gsm", sa.Integer(), nullable=True),
        sa.Column("colour", sa.String(50), nullable=True),
        sa.Column("cards_per_sheet", sa.Integer(), nullable=True),
        sa.Column("rate", sa.Numeric(12, 2), nullable=True),
        sa.Column("delivery_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="submitted"),
        sa.Column("review_notes", sa.Text(), nullable=True),
        sa.Column("order_id", sa.Integer(), sa.ForeignKey("orders.id"), nullable=True),
        sa.Column("print_job_id", sa.Integer(), sa.ForeignKey("print_jobs.id"), nullable=True),
        sa.Column("created_by_role", sa.String(30), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_sales_enquiries_enquiry_number", "sales_enquiries", ["enquiry_number"], unique=True)
    op.create_index("ix_sales_enquiries_customer_name", "sales_enquiries", ["customer_name"])
    op.create_index("ix_sales_enquiries_status", "sales_enquiries", ["status"])

    op.create_table(
        "material_requirements",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("enquiry_id", sa.Integer(), sa.ForeignKey("sales_enquiries.id", ondelete="CASCADE"), nullable=False),
        sa.Column("material_id", sa.Integer(), sa.ForeignKey("consumable_materials.id"), nullable=True),
        sa.Column("material_name", sa.String(255), nullable=False),
        sa.Column("unit", sa.String(20), nullable=True),
        sa.Column("required_quantity", sa.Numeric(12, 3), nullable=False, server_default="0"),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("available_at", sa.Date(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("substitute_for_material_id", sa.Integer(), sa.ForeignKey("consumable_materials.id"), nullable=True),
        sa.Column("substitute_for_name", sa.String(255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_material_requirements_enquiry_id", "material_requirements", ["enquiry_id"])
    op.create_index("ix_material_requirements_material_id", "material_requirements", ["material_id"])
    op.create_index("ix_material_requirements_status", "material_requirements", ["status"])

    op.create_table(
        "purchase_requests",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("requirement_id", sa.Integer(), sa.ForeignKey("material_requirements.id", ondelete="CASCADE"), nullable=False),
        sa.Column("enquiry_id", sa.Integer(), sa.ForeignKey("sales_enquiries.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(30), nullable=False, server_default="pending"),
        sa.Column("requested_quantity", sa.Numeric(12, 3), nullable=False, server_default="0"),
        sa.Column("expected_date", sa.Date(), nullable=True),
        sa.Column("supplier_name", sa.String(255), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_purchase_requests_requirement_id", "purchase_requests", ["requirement_id"], unique=True)
    op.create_index("ix_purchase_requests_enquiry_id", "purchase_requests", ["enquiry_id"])
    op.create_index("ix_purchase_requests_status", "purchase_requests", ["status"])

    op.create_table(
        "purchase_request_events",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("purchase_request_id", sa.Integer(), sa.ForeignKey("purchase_requests.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("expected_date", sa.Date(), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("actor_role", sa.String(30), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_purchase_request_events_request_id", "purchase_request_events", ["purchase_request_id"])
    op.create_index("ix_purchase_request_events_created_at", "purchase_request_events", ["created_at"])


def downgrade() -> None:
    op.drop_table("purchase_request_events")
    op.drop_table("purchase_requests")
    op.drop_table("material_requirements")
    op.drop_table("sales_enquiries")
