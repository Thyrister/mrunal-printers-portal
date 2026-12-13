from datetime import date, datetime

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, String, UniqueConstraint, func, text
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


class DailyStageInput(Base):
    """Material an operator used on one stage of one job card on one working day,
    entered at the end of that day. The job card's consumption fields hold the
    total of these rows."""

    __tablename__ = "daily_stage_inputs"
    __table_args__ = (
        UniqueConstraint("user_id", "work_date", "order_id", "stage", name="uq_daily_stage_input"),
        Index("ix_daily_stage_inputs_order_stage", "order_id", "stage"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    user_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    work_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), nullable=False)
    stage: Mapped[str] = mapped_column(String(40), nullable=False)
    # {field: amount}, e.g. {"ink_c": 1.5, "ink_k": 0.75}. Units are the material's own (domain.work).
    materials: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class OperatorDay(Base):
    """One user's working day: when they were asked for their day-end inputs and
    when they handed them in."""

    __tablename__ = "operator_days"
    __table_args__ = (UniqueConstraint("user_id", "work_date", name="uq_operator_day"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    work_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
