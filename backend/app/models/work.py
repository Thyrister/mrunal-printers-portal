from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class StageWorkEntry(Base):
    """Append-only record of work on a production stage: who started, updated,
    completed or reopened which stage of which job card, with the sheet counts
    and raw material consumption as they stood at that moment.

    Rows are written in the same transaction as the job card change, never
    updated, and carry a copy of the user's name and role so reports stay right
    after a user is renamed, changes role or is removed.
    """

    __tablename__ = "stage_work_entries"
    __table_args__ = (
        CheckConstraint("event IN ('started', 'updated', 'completed', 'reopened')", name="ck_stage_work_event"),
        CheckConstraint("source IN ('user', 'auto', 'backfill')", name="ck_stage_work_source"),
        Index("ix_stage_work_user_time", "user_id", "occurred_at"),
        Index("ix_stage_work_order_stage", "order_id", "stage", "id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), nullable=False)
    job_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    stage: Mapped[str] = mapped_column(String(40), nullable=False)
    event: Mapped[str] = mapped_column(String(20), nullable=False)
    source: Mapped[str] = mapped_column(String(20), nullable=False, server_default=text("'user'"))
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    user_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    user_role: Mapped[str | None] = mapped_column(String(20), nullable=True)
    qty_in: Mapped[int | None] = mapped_column(Integer, nullable=True)
    wastage: Mapped[int | None] = mapped_column(Integer, nullable=True)
    net_qty: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # {field: {"raw": "2.5 kg", "value": 2.5, "unit": "kg"}} — see domain.work.materials_snapshot.
    materials: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    changed_fields: Mapped[list[str]] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    # Completed entries: seconds since the stage was last started, when known.
    duration_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )
