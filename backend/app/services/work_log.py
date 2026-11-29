"""Writes the stage work ledger (``stage_work_entries``).

``capture`` takes a picture of every production stage before and after a job
card change; ``record`` turns the difference into ledger entries. The job card
service calls both inside its own transaction while holding the order's row
lock, so an entry exists exactly when the change it describes was saved, and
entries for one job card are written one save at a time, in order.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.production import DERIVED_QTY_FIELDS, PRODUCTION_SECTIONS, section_status
from app.domain.work import COMPLETED, REOPENED, STARTED, UPDATED, materials_snapshot, sheet_counts, stage_inputs
from app.models.order import Order
from app.models.work import StageWorkEntry
from app.schemas.print_job import SECTION_FIELDS
from app.services.audit import Actor


@dataclass(frozen=True)
class StageState:
    status: str
    inputs: dict[str, Any]


def capture(order: Order) -> dict[str, StageState]:
    return {
        stage: StageState(
            section_status(order, stage),
            {f: getattr(order, f, None) for f in stage_inputs(stage, SECTION_FIELDS, DERIVED_QTY_FIELDS)},
        )
        for stage in PRODUCTION_SECTIONS
    }


def _events(before: StageState, after: StageState) -> tuple[str | None, list[str]]:
    changed = sorted(f for f, v in after.inputs.items() if before.inputs.get(f) != v)
    if before.status != "completed" and after.status == "completed":
        return COMPLETED, changed
    if before.status == "completed" and after.status != "completed":
        return REOPENED, changed
    if before.status == "pending" and after.status == "in_progress":
        return STARTED, changed
    if changed:
        return UPDATED, changed
    return None, changed


async def _last_starts(db: AsyncSession, order_id: int, stages: list[str]) -> dict[str, datetime]:
    if not stages:
        return {}
    rows = await db.execute(
        select(StageWorkEntry.stage, func.max(StageWorkEntry.occurred_at))
        .where(
            StageWorkEntry.order_id == order_id,
            StageWorkEntry.stage.in_(stages),
            StageWorkEntry.event.in_((STARTED, REOPENED)),
        )
        .group_by(StageWorkEntry.stage)
    )
    return {stage: at for stage, at in rows.all()}


async def record(
    db: AsyncSession,
    actor: Actor,
    order: Order,
    before: dict[str, StageState],
    after: dict[str, StageState],
    requested: set[str],
) -> list[StageWorkEntry]:
    """Add one entry per stage that changed. ``requested`` names the stages whose
    status the user set; other status changes were made by the system for them."""
    planned: list[tuple[str, str, list[str]]] = []
    for stage in PRODUCTION_SECTIONS:
        event, changed = _events(before[stage], after[stage])
        if event:
            planned.append((stage, event, changed))
    if not planned:
        return []

    starts = await _last_starts(db, order.id, [s for s, e, _ in planned if e == COMPLETED])
    now = datetime.now(timezone.utc)
    user = actor.user
    entries: list[StageWorkEntry] = []
    for stage, event, changed in planned:
        qty_in, wastage, net = sheet_counts(order, stage)
        started = starts.get(stage)
        status_by_user = stage in requested or event == UPDATED
        entries.append(StageWorkEntry(
            order_id=order.id,
            job_number=order.job_number,
            stage=stage,
            event=event,
            source="user" if status_by_user else "auto",
            user_id=user.id,
            user_name=user.full_name,
            user_role=user.role,
            qty_in=qty_in,
            wastage=wastage,
            net_qty=net,
            materials=materials_snapshot(order, stage),
            changed_fields=changed,
            duration_seconds=max(0, int((now - started).total_seconds())) if event == COMPLETED and started else None,
        ))
    db.add_all(entries)
    return entries
