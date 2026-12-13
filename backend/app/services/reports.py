"""Work reports: what each person did in a day, week, month or quarter.

Read-only. Production work comes from the stage work ledger
(``stage_work_entries``) and office work from the audit log; nothing here
reads or locks the live job cards, so reports never slow down or block the
shop floor, and the job card code knows nothing about reporting.

Counting rules:
- A completed stage counts in the period it was completed, and only while it
  stands: if the stage is reopened later, that completion is counted as
  rework instead and the sheets and materials come from the completion that
  replaced it. Reports for past periods can therefore change when old work
  is redone.
- Sheets and wastage are the stage's figures at completion. Materials are what
  people entered at the end of each working day (``daily_stage_inputs``), counted
  on that day; stages worked before day-end inputs existed use the figures
  typed in at completion.
- "Updates" and active days count saves made by the person; changes the
  system made for them (the next stage starting) are left out.
"""
import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from sqlalchemy import Date, and_, cast, distinct, exists, func, literal_column, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.config import settings
from app.domain import periods
from app.domain.production import PRODUCTION_SECTIONS
from app.domain.work import COMPLETED, REOPENED, day_end_snapshot, efficiency, sum_materials
from app.models.order import Order
from app.models.settings import AuditLog
from app.models.user import User
from app.models.work import DailyStageInput, StageWorkEntry

E = StageWorkEntry
OFFICE_ACTIONS = ("CREATE", "UPDATE", "DELETE")
DETAIL_ENTRY_LIMIT = 500


@dataclass(frozen=True)
class Window:
    period: periods.Period
    start: datetime
    end: datetime

    @classmethod
    def of(cls, kind: str, on: date) -> "Window":
        period = periods.resolve(kind, on)
        start, end = period.bounds(settings.business_tz)
        return cls(period, start, end)

    def info(self) -> dict[str, Any]:
        p = self.period
        prev = periods.previous(p)
        return {
            "kind": p.kind, "label": p.label, "start": p.start, "end": p.end,
            "previous": prev.start, "next": p.end, "timezone": settings.BUSINESS_TIMEZONE,
        }


def _in(window: Window, column):
    return and_(column >= window.start, column < window.end)


def _standing():
    """The completion was not reopened afterwards."""
    later = aliased(StageWorkEntry)
    return ~exists().where(
        later.order_id == E.order_id, later.stage == E.stage, later.event == REOPENED, later.id > E.id,
    )


def _completions(window: Window, *, standing: bool = True):
    return and_(E.event == COMPLETED, _in(window, E.occurred_at), _standing() if standing else ~_standing())


# Sheets in are counted only at stages that also report their output (not
# packing or transport), so wastage and yield percentages compare like with like.
_has_output = E.net_qty.isnot(None)


def _by_person():
    return (E.source != "auto",)


def _local_day(column):
    # Inlined rather than bound: GROUP BY only matches the selected expression
    # when both carry the same literal. The setting is checked to be a real
    # time zone name at startup.
    tz = settings.BUSINESS_TIMEZONE
    if not re.fullmatch(r"[A-Za-z0-9_+\-/]+", tz):
        raise ValueError(f"Unexpected time zone name: {tz!r}")
    return cast(func.timezone(literal_column(f"'{tz}'"), column), Date)


async def _completion_totals(db: AsyncSession, window: Window, *filters) -> dict[int | None, dict[str, Any]]:
    timed = E.duration_seconds.isnot(None)
    rows = await db.execute(
        select(
            E.user_id,
            func.count().label("completed"),
            func.coalesce(func.sum(E.qty_in).filter(_has_output), 0).label("qty_in"),
            func.coalesce(func.sum(E.wastage), 0).label("wastage"),
            func.coalesce(func.sum(E.net_qty), 0).label("net"),
            func.count(E.duration_seconds).label("timed_stages"),
            func.coalesce(func.sum(E.duration_seconds), 0).label("timed_seconds"),
            func.coalesce(func.sum(E.net_qty).filter(timed), 0).label("timed_net"),
        )
        .where(_completions(window), *filters)
        .group_by(E.user_id)
    )
    return {r.user_id: dict(r._mapping) for r in rows}


async def _activity_totals(db: AsyncSession, window: Window, *filters) -> dict[int | None, dict[str, Any]]:
    rows = await db.execute(
        select(
            E.user_id,
            func.max(E.user_name).label("user_name"),
            func.max(E.user_role).label("user_role"),
            func.count().label("updates"),
            func.count(distinct(E.order_id)).label("jobs"),
            func.count(distinct(_local_day(E.occurred_at))).label("active_days"),
            func.min(E.occurred_at).label("first_at"),
            func.max(E.occurred_at).label("last_at"),
        )
        .where(_in(window, E.occurred_at), *_by_person(), *filters)
        .group_by(E.user_id)
    )
    return {r.user_id: dict(r._mapping) for r in rows}


async def _rework_totals(db: AsyncSession, window: Window, *filters) -> dict[int | None, int]:
    rows = await db.execute(
        select(E.user_id, func.count()).where(_completions(window, standing=False), *filters).group_by(E.user_id)
    )
    return dict(rows.all())


async def _office_totals(db: AsyncSession, window: Window, *filters) -> dict[int | None, int]:
    rows = await db.execute(
        select(AuditLog.user_id, func.count())
        .where(_in(window, AuditLog.created_at), AuditLog.action.in_(OFFICE_ACTIONS), *filters)
        .group_by(AuditLog.user_id)
    )
    return dict(rows.all())


async def _materials_by_user(db: AsyncSession, window: Window, user_id: int | None = None) -> dict[int | None, list[dict[str, Any]]]:
    """Consumption per person. What people enter at the end of the day counts on
    the day it was used; for job card stages without day-end entries (work from
    before day-end inputs) the figures typed into the stage at completion count."""
    D = DailyStageInput
    day_rows = select(D.user_id, D.stage, D.materials).where(
        D.work_date >= window.period.start, D.work_date < window.period.end, D.materials != {},
    )
    has_day_entries = exists().where(D.order_id == E.order_id, D.stage == E.stage)
    snapshots = select(E.user_id, E.stage, E.materials).where(
        _completions(window), E.materials != {}, ~has_day_entries,
    )
    if user_id is not None:
        day_rows = day_rows.where(D.user_id == user_id)
        snapshots = snapshots.where(E.user_id == user_id)

    grouped: dict[int | None, list[tuple[str, dict]]] = defaultdict(list)
    for uid, stage, materials in (await db.execute(day_rows)).all():
        grouped[uid].append((stage, day_end_snapshot(materials)))
    for uid, stage, materials in (await db.execute(snapshots)).all():
        grouped[uid].append((stage, materials))
    return {uid: sum_materials(pairs) for uid, pairs in grouped.items()}


def _person_row(user: User | None, user_id: int | None, done: dict, act: dict, reworked: int,
                office: int, materials: list) -> dict[str, Any]:
    completed = int(done.get("completed", 0))
    totals = {k: int(done.get(k, 0)) for k in ("qty_in", "wastage", "net", "timed_stages", "timed_seconds", "timed_net")}
    return {
        "user_id": user_id,
        "name": user.full_name if user else (act.get("user_name") or "Removed user"),
        "role": user.role if user else act.get("user_role"),
        "active": bool(user and user.is_active),
        "production_stages": list(user.production_stages or []) if user else [],
        "jobs_worked": int(act.get("jobs", 0)),
        "stages_completed": completed,
        "reworked": reworked,
        "updates": int(act.get("updates", 0)),
        "active_days": int(act.get("active_days", 0)),
        "first_at": act.get("first_at"),
        "last_at": act.get("last_at"),
        "sheets_in": totals["qty_in"],
        "wastage": totals["wastage"],
        "net_output": totals["net"],
        "timed_stages": totals["timed_stages"],
        "work_seconds": totals["timed_seconds"],
        "office_actions": office,
        "materials": materials,
        **efficiency(completed=completed, reworked=reworked, qty_in=totals["qty_in"], wastage=totals["wastage"],
                     net=totals["net"], timed_stages=totals["timed_stages"],
                     timed_seconds=totals["timed_seconds"], timed_net=totals["timed_net"]),
    }


async def work_summary(db: AsyncSession, window: Window) -> dict[str, Any]:
    """One row per person: every active user, plus anyone else with work in the period."""
    done = await _completion_totals(db, window)
    act = await _activity_totals(db, window)
    rework = await _rework_totals(db, window)
    office = await _office_totals(db, window)
    materials = await _materials_by_user(db, window)

    users = {u.id: u for u in (await db.scalars(select(User))).all()}
    ids = {uid for uid, u in users.items() if u.is_active} | set(done) | set(act) | set(rework) | set(office)
    rows = [
        _person_row(users.get(uid) if uid is not None else None, uid, done.get(uid, {}), act.get(uid, {}),
                    rework.get(uid, 0), office.get(uid, 0), materials.get(uid, []))
        for uid in ids
    ]
    role_order = {"operator": 0, "manager": 1, "admin": 2, "super_admin": 3}
    rows.sort(key=lambda r: (role_order.get(r["role"] or "", 9), -r["stages_completed"], r["name"].lower()))

    team = {k: sum(r[k] for r in rows) for k in
            ("stages_completed", "reworked", "updates", "sheets_in", "wastage", "net_output", "office_actions")}
    team["people_active"] = sum(1 for r in rows if r["updates"] or r["office_actions"])
    team["jobs_worked"] = int(await db.scalar(
        select(func.count(distinct(E.order_id))).where(_in(window, E.occurred_at), *_by_person())
    ) or 0)
    team["wastage_pct"] = round(team["wastage"] * 100 / team["sheets_in"], 2) if team["sheets_in"] else None
    return {"period": window.info(), "team": team, "people": rows}


async def work_detail(db: AsyncSession, window: Window, user_id: int) -> dict[str, Any] | None:
    user = await db.get(User, user_id)
    mine = E.user_id == user_id
    done = (await _completion_totals(db, window, mine)).get(user_id, {})
    act = (await _activity_totals(db, window, mine)).get(user_id, {})
    if user is None and not act:
        return None
    person = _person_row(
        user, user_id, done, act,
        (await _rework_totals(db, window, mine)).get(user_id, 0),
        (await _office_totals(db, window, AuditLog.user_id == user_id)).get(user_id, 0),
        (await _materials_by_user(db, window, user_id)).get(user_id, []),
    )
    return {
        "period": window.info(),
        "person": person,
        "by_stage": await _by_stage(db, window, user_id),
        "by_day": await _by_day(db, window, user_id),
        "jobs": await _jobs(db, window, user_id),
        "office": await _office_breakdown(db, window, user_id),
        "entries": await _entries(db, window, user_id),
        "entry_limit": DETAIL_ENTRY_LIMIT,
    }


async def _by_stage(db: AsyncSession, window: Window, user_id: int) -> list[dict[str, Any]]:
    mine = E.user_id == user_id
    done = await db.execute(
        select(
            E.stage, func.count().label("completed"),
            func.coalesce(func.sum(E.qty_in).filter(_has_output), 0).label("sheets_in"),
            func.coalesce(func.sum(E.wastage), 0).label("wastage"),
            func.coalesce(func.sum(E.net_qty), 0).label("net_output"),
            func.count(E.duration_seconds).label("timed_stages"),
            func.coalesce(func.sum(E.duration_seconds), 0).label("work_seconds"),
            func.coalesce(func.sum(E.net_qty).filter(E.duration_seconds.isnot(None)), 0).label("timed_net"),
        ).where(_completions(window), mine).group_by(E.stage)
    )
    updates = dict((await db.execute(
        select(E.stage, func.count()).where(_in(window, E.occurred_at), *_by_person(), mine).group_by(E.stage)
    )).all())
    reworked = dict((await db.execute(
        select(E.stage, func.count()).where(_completions(window, standing=False), mine).group_by(E.stage)
    )).all())
    rows = {r.stage: dict(r._mapping) for r in done}
    out = []
    for stage in PRODUCTION_SECTIONS:
        if stage not in rows and stage not in updates and stage not in reworked:
            continue
        r = rows.get(stage, {})
        completed, redo = int(r.get("completed", 0)), int(reworked.get(stage, 0))
        out.append({
            "stage": stage, "completed": completed, "reworked": redo, "updates": int(updates.get(stage, 0)),
            "sheets_in": int(r.get("sheets_in", 0)), "wastage": int(r.get("wastage", 0)),
            "net_output": int(r.get("net_output", 0)), "work_seconds": int(r.get("work_seconds", 0)),
            **efficiency(completed=completed, reworked=redo, qty_in=int(r.get("sheets_in", 0)),
                         wastage=int(r.get("wastage", 0)), net=int(r.get("net_output", 0)),
                         timed_stages=int(r.get("timed_stages", 0)), timed_seconds=int(r.get("work_seconds", 0)),
                         timed_net=int(r.get("timed_net", 0))),
        })
    return out


async def _by_day(db: AsyncSession, window: Window, user_id: int) -> list[dict[str, Any]]:
    day = _local_day(E.occurred_at).label("day")
    mine = E.user_id == user_id
    done = dict((await db.execute(
        select(day, func.count()).where(_completions(window), mine).group_by(day)
    )).all())
    sheets = dict((await db.execute(
        select(day, func.coalesce(func.sum(E.net_qty), 0)).where(_completions(window), mine).group_by(day)
    )).all())
    updates = dict((await db.execute(
        select(day, func.count()).where(_in(window, E.occurred_at), *_by_person(), mine).group_by(day)
    )).all())
    return [
        {"day": d, "stages_completed": int(done.get(d, 0)), "net_output": int(sheets.get(d, 0)),
         "updates": int(updates.get(d, 0))}
        for d in sorted(set(done) | set(updates))
    ]


async def _jobs(db: AsyncSession, window: Window, user_id: int) -> list[dict[str, Any]]:
    standing = and_(E.event == COMPLETED, _standing())
    rows = await db.execute(
        select(
            E.order_id, Order.job_number, Order.job_name, Order.party_name, Order.job_status,
            func.array_agg(distinct(E.stage)).label("stages"),
            func.array_agg(distinct(E.stage)).filter(standing).label("completed_stages"),
            func.count().label("updates"),
            func.coalesce(func.sum(E.net_qty).filter(standing), 0).label("net_output"),
            func.coalesce(func.sum(E.wastage).filter(standing), 0).label("wastage"),
            func.max(E.occurred_at).label("last_at"),
        )
        .join(Order, Order.id == E.order_id)
        .where(_in(window, E.occurred_at), *_by_person(), E.user_id == user_id)
        .group_by(E.order_id, Order.job_number, Order.job_name, Order.party_name, Order.job_status)
        .order_by(func.max(E.occurred_at).desc())
    )
    order = {s: i for i, s in enumerate(PRODUCTION_SECTIONS)}
    out = []
    for r in rows:
        item = dict(r._mapping)
        item["stages"] = sorted(item["stages"] or [], key=lambda s: order.get(s, 99))
        item["completed_stages"] = sorted([s for s in item["completed_stages"] or [] if s], key=lambda s: order.get(s, 99))
        out.append(item)
    return out


async def _office_breakdown(db: AsyncSession, window: Window, user_id: int) -> list[dict[str, Any]]:
    rows = await db.execute(
        select(AuditLog.table_name, AuditLog.action, func.count())
        .where(_in(window, AuditLog.created_at), AuditLog.action.in_(OFFICE_ACTIONS), AuditLog.user_id == user_id)
        .group_by(AuditLog.table_name, AuditLog.action)
        .order_by(func.count().desc())
    )
    return [{"table": t, "action": a, "count": c} for t, a, c in rows.all()]


async def _entries(db: AsyncSession, window: Window, user_id: int) -> list[dict[str, Any]]:
    later = aliased(StageWorkEntry)
    reopened_later = exists().where(
        later.order_id == E.order_id, later.stage == E.stage, later.event == REOPENED, later.id > E.id,
    )
    rows = await db.execute(
        select(E, Order.job_name, reopened_later.label("reopened_later"))
        .join(Order, Order.id == E.order_id)
        .where(_in(window, E.occurred_at), E.user_id == user_id)
        .order_by(E.id.desc())
        .limit(DETAIL_ENTRY_LIMIT)
    )
    return [
        {
            "id": e.id, "order_id": e.order_id, "job_number": e.job_number, "job_name": job_name,
            "stage": e.stage, "event": e.event, "source": e.source,
            "qty_in": e.qty_in, "wastage": e.wastage, "net_qty": e.net_qty,
            "materials": e.materials, "changed_fields": e.changed_fields,
            "duration_seconds": e.duration_seconds, "occurred_at": e.occurred_at,
            "standing": not reopened if e.event == COMPLETED else None,
        }
        for e, job_name, reopened in rows.all()
    ]
