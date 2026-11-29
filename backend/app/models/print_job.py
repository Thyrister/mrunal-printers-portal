from datetime import datetime
from sqlalchemy import String, DateTime, ForeignKey, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base
from app.models.order import (
    DERIVED_QTY_FIELDS,
    PRODUCTION_SECTIONS,
    STAGE_FIELDS,
    STAGE_OUTPUT,
    WASTAGE_SECTIONS,
    JobStatus,
    Order,
    SectionStatus,
    active_sections,
    allowance_trail,
    recompute_production_chain,
    sync_ready_qty,
)

# Backwards-compatible alias: Job Cards and Production live on the `orders` table.
PrintJob = Order


class PrintJobUpdateLog(Base):
    """Per-section field-level change log for an order's job card / production."""

    __tablename__ = "print_job_update_log"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    order_id: Mapped[int] = mapped_column(
        ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    section: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    user_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    user_role: Mapped[str | None] = mapped_column(String(20), nullable=True)
    changes: Mapped[dict] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )


__all__ = [
    "DERIVED_QTY_FIELDS",
    "PRODUCTION_SECTIONS",
    "STAGE_FIELDS",
    "STAGE_OUTPUT",
    "WASTAGE_SECTIONS",
    "JobStatus",
    "PrintJob",
    "PrintJobUpdateLog",
    "SectionStatus",
    "active_sections",
    "allowance_trail",
    "recompute_production_chain",
    "sync_ready_qty",
]
