"""Day-end inputs.

Material consumption (ink, UV, film and gum, chemical, thinner, OGR) is no
longer typed while a stage is worked. At the end of the working day each person
who worked on a production stage is asked for it, against every job card stage
they worked on that day. Each day's amounts are kept per person, job card and
stage (``daily_stage_inputs``); the job card's consumption fields hold the total.

Like the other services, nothing here commits; the router commits once.
"""
from datetime import date, datetime, time, timedelta, timezone
from typing import Any

from sqlalchemy import Date, cast, distinct, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.errors import DomainError, PermissionDenied
from app.domain.production import section_label
from app.domain.work import day_end_materials
from app.models.notification import Notification
from app.models.order import Order
from app.models.settings import Setting
from app.models.user import User
from app.models.work import DailyStageInput, OperatorDay, StageWorkEntry
from app.services.audit import Actor
from app.services.locking import lock_order
from app.services.notifications import notify_user

E = StageWorkEntry
DAY_END_SETTING = "day_end_time"
NOTIFICATION_TITLE = "Day-end inputs"


# ── Days and the closing time ────────────────────────────────────────────────

def local_now(now: datetime | None = None) -> datetime:
    return (now or datetime.now(timezone.utc)).astimezone(settings.business_tz)


def day_bounds(day: date) -> tuple[datetime, datetime]:
    """The working day as a UTC range [start, end)."""
    tz = settings.business_tz
    start = datetime.combine(day, time.min, tzinfo=tz)
    return start.astimezone(timezone.utc), (start + timedelta(days=1)).astimezone(timezone.utc)


def parse_hhmm(value: Any) -> time | None:
    try:
        hours, minutes = str(value).strip().split(":")
        return time(int(hours), int(minutes))
    except (ValueError, TypeError):
        return None


async def day_end_time(db: AsyncSession) -> time:
    """The shop's closing time from Settings, or DEFAULT_DAY_END_TIME."""
    value = await db.scalar(select(Setting.value).where(Setting.key == DAY_END_SETTING))
    configured = parse_hhmm((value or {}).get("time")) if isinstance(value, dict) else None
    return configured or parse_hhmm(settings.DEFAULT_DAY_END_TIME) or time(19, 0)


def day_link(day: date) -> str:
    return f"/day-end?date={day.isoformat()}"


# ── What a person worked on ──────────────────────────────────────────────────

async def _worked(db: AsyncSession, user_id: int, day: date) -> list[tuple[int, str, list[str]]]:
    """(order id, stage, events) for each job card stage the user worked on that day,
    in the order they first touched them. Only their own actions count, not stages
    the system moved on for them."""
    start, end = day_bounds(day)
    rows = await db.execute(
        select(E.order_id, E.stage, func.array_agg(distinct(E.event)), func.min(E.occurred_at).label("first"))
        .where(E.user_id == user_id, E.source == "user", E.occurred_at >= start, E.occurred_at < end)
        .group_by(E.order_id, E.stage)
        .order_by("first")
    )
    return [(order_id, stage, sorted(events)) for order_id, stage, events, _first in rows.all()]


async def _fillable(
    db: AsyncSession, user_id: int, day: date
) -> list[tuple[Order, str, list[str]]]:
    """The job card stages the user worked on that day that take day-end amounts.
    Stages with no material (punching, packing, transport, ...) are left out."""
    worked = await _worked(db, user_id, day)
    if not worked:
        return []
    orders = {
        o.id: o for o in (await db.execute(select(Order).where(Order.id.in_({w[0] for w in worked})))).scalars()
    }
    return [
        (orders[order_id], stage, events)
        for order_id, stage, events in worked
        if order_id in orders and day_end_materials(orders[order_id], stage)
    ]


async def _entries(db: AsyncSession, user_id: int, day: date) -> dict[tuple[int, str], DailyStageInput]:
    rows = await db.execute(
        select(DailyStageInput).where(DailyStageInput.user_id == user_id, DailyStageInput.work_date == day)
    )
    return {(r.order_id, r.stage): r for r in rows.scalars()}


async def day_sheet(db: AsyncSession, user: User, day: date) -> dict[str, Any]:
    """The day-end form: each job card stage the user worked on that day, with what
    to enter for it and what was already entered."""
    worked = await _fillable(db, user.id, day)
    entered = await _entries(db, user.id, day)
    record = await db.scalar(select(OperatorDay).where(OperatorDay.user_id == user.id, OperatorDay.work_date == day))
    closing = await day_end_time(db)

    rows = []
    for order, stage, events in worked:
        order_id = order.id
        mine = entered.get((order_id, stage))
        rows.append({
            "order_id": order_id,
            "job_number": order.job_number,
            "order_number": order.order_number,
            "job_name": order.job_name,
            "party_name": order.customer.name if order.customer else order.party_name,
            "job_status": order.job_status,
            "stage": stage,
            "stage_label": section_label(stage),
            "stage_status": getattr(order, f"{stage}_status", None),
            "events": events,
            "materials": [
                {
                    "field": m.field,
                    "label": m.label,
                    "unit": m.unit,
                    "value": (mine.materials or {}).get(m.field) if mine else None,
                    "job_total": getattr(order, m.field, None),
                }
                for m in day_end_materials(order, stage)
            ],
        })
    today = local_now().date()
    return {
        "date": day.isoformat(),
        "is_today": day == today,
        "closing_time": closing.strftime("%H:%M"),
        "notified_at": record.notified_at if record else None,
        "submitted_at": record.submitted_at if record else None,
        "rows": rows,
    }


PENDING_LOOKBACK_DAYS = 14


async def pending_days(db: AsyncSession, user: User) -> list[dict[str, Any]]:
    """Days (oldest first) on which the user worked on a stage that takes day-end
    amounts and has not handed the day in. Empty when there is nothing to do."""
    today = local_now().date()
    first = today - timedelta(days=PENDING_LOOKBACK_DAYS)
    start, _ = day_bounds(first)
    local_day = cast(func.timezone(settings.BUSINESS_TIMEZONE, E.occurred_at), Date)
    candidates = sorted((await db.execute(
        select(local_day).where(E.user_id == user.id, E.source == "user", E.occurred_at >= start).distinct()
    )).scalars().all())
    if not candidates:
        return []
    handed_in = set((await db.execute(
        select(OperatorDay.work_date).where(
            OperatorDay.user_id == user.id, OperatorDay.work_date.in_(candidates), OperatorDay.submitted_at.is_not(None),
        )
    )).scalars())
    pending = []
    for day in candidates:
        if day in handed_in or day > today:
            continue
        stages = len(await _fillable(db, user.id, day))
        if stages:
            pending.append({"date": day.isoformat(), "stages": stages})
    return pending


# ── Handing in the day ───────────────────────────────────────────────────────

def _format_total(total: float) -> str:
    return f"{round(total, 3):g}"


async def _recompute_totals(db: AsyncSession, order: Order, fields: set[str]) -> dict[str, dict[str, Any]]:
    """Set each consumption field of the job card to the total of every day's
    entries. Returns {field: {"old": ..., "new": ...}} for the fields that changed."""
    rows = (await db.execute(select(DailyStageInput.materials).where(DailyStageInput.order_id == order.id))).scalars()
    totals: dict[str, float] = {}
    for materials in rows:
        for field, amount in (materials or {}).items():
            if field in fields and amount is not None:
                totals[field] = totals.get(field, 0.0) + float(amount)
    changes: dict[str, dict[str, Any]] = {}
    for field in fields:
        new = _format_total(totals[field]) if field in totals else None
        old = getattr(order, field, None)
        if old != new:
            setattr(order, field, new)
            changes[field] = {"old": old, "new": new}
    return changes


async def save_day(db: AsyncSession, actor: Actor, day: date, entries: list[dict[str, Any]]) -> None:
    """Store what the user used on each job card stage that day and hand the day in.
    Only stages they worked on that day are accepted, and only that stage's materials."""
    from app.services.jobs import _write_update_log

    user = actor.user
    if day > local_now().date():
        raise DomainError("You cannot enter inputs for a day that has not happened yet.")
    worked = {(order_id, stage) for order_id, stage, _events in await _worked(db, user.id, day)}
    existing = await _entries(db, user.id, day)

    by_order: dict[int, list[dict[str, Any]]] = {}
    for entry in entries:
        key = (entry["order_id"], entry["stage"])
        if key not in worked:
            raise PermissionDenied(
                f"You did not work on {section_label(entry['stage'])} of this job card on {day:%d %b %Y}."
            )
        by_order.setdefault(entry["order_id"], []).append(entry)

    for order_id in sorted(by_order):  # lock in id order, like everywhere else
        order = await lock_order(db, order_id)
        touched: set[str] = set()
        for entry in by_order[order_id]:
            stage = entry["stage"]
            allowed = {m.field for m in day_end_materials(order, stage)}
            unknown = sorted(set(entry["materials"]) - allowed)
            if unknown:
                raise DomainError(f"{section_label(stage)} does not record: {', '.join(unknown)}")
            amounts = {f: float(v) for f, v in entry["materials"].items() if v is not None}
            row = existing.get((order_id, stage))
            if row is None and amounts:
                db.add(DailyStageInput(
                    user_id=user.id, user_name=user.full_name, work_date=day,
                    order_id=order_id, stage=stage, materials=amounts,
                ))
            elif row is not None and amounts:
                row.materials = amounts
            elif row is not None:
                await db.delete(row)
            touched |= allowed | set((row.materials or {}) if row else {})
        await db.flush()
        changes = await _recompute_totals(db, order, touched)
        if changes:
            _write_update_log(db, order.id, actor, changes)

    record = await db.scalar(select(OperatorDay).where(OperatorDay.user_id == user.id, OperatorDay.work_date == day))
    now = datetime.now(timezone.utc)
    if record is None:
        db.add(OperatorDay(user_id=user.id, work_date=day, submitted_at=now))
    else:
        record.submitted_at = now
    # The reminder for that day has been dealt with.
    await db.execute(
        update(Notification)
        .where(Notification.user_id == user.id, Notification.link == day_link(day), Notification.is_read.is_(False))
        .values(is_read=True)
    )
    await db.flush()


# ── The end-of-day reminder (run by the notification service) ───────────────

async def send_day_end_reminders(db: AsyncSession, now: datetime) -> int:
    """Once the day has ended, ask everyone who worked on a production stage today
    for their day-end inputs. Each person is asked once per day. Returns how many
    were asked."""
    local = local_now(now)
    if local.time() < await day_end_time(db):
        return 0
    day = local.date()
    start, end = day_bounds(day)
    candidates = (await db.execute(
        select(distinct(E.user_id))
        .join(User, User.id == E.user_id)
        .where(E.source == "user", E.occurred_at >= start, E.occurred_at < end, User.is_active.is_(True))
    )).scalars().all()
    worked = {uid: len(rows) for uid in candidates if (rows := await _fillable(db, uid, day))}
    if not worked:
        return 0
    days = {
        d.user_id: d for d in (await db.execute(
            select(OperatorDay).where(OperatorDay.work_date == day, OperatorDay.user_id.in_(worked))
        )).scalars()
    }
    asked = 0
    for user_id, stages in worked.items():
        record = days.get(user_id)
        if record is not None and (record.notified_at or record.submitted_at):
            continue
        if record is None:
            record = OperatorDay(user_id=user_id, work_date=day)
            db.add(record)
        record.notified_at = now
        await notify_user(
            db, user_id, NOTIFICATION_TITLE,
            f"Your day has ended. You worked on {stages} job card stage{'s' if stages != 1 else ''} today: "
            "enter the material you used on each and hand in your day.",
            type="warning", link=day_link(day),
        )
        asked += 1
    return asked

