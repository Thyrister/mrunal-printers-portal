"""The notification service: scheduled jobs that send notifications.

One loop per worker process wakes every NOTIFIER_INTERVAL_MINUTES and runs the
jobs that are due. Each run happens in its own transaction holding the job's
Postgres advisory lock, so with several workers only one of them does the work;
the jobs themselves never notify the same person about the same thing twice.

To add a notification, write ``async def job(db, now) -> int`` (returning how
many notifications it sent or things it found) and add a ``ScheduledJob``.
"""
import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import async_session
from app.models.notification import Notification
from app.models.order import Order, OrderStatus
from app.models.user import User
from app.services import day_end
from app.services.startup import _try_lock

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ScheduledJob:
    name: str
    lock_key: int
    every_minutes: int
    run: Callable[[AsyncSession, datetime], Awaitable[int]]


async def notify_overdue_orders(db: AsyncSession, now: datetime) -> int:
    """Notify admins about orders past their delivery date. Returns the number overdue."""
    overdue = (await db.execute(
        select(Order.id, Order.order_number, Order.deliver_by_date).where(
            Order.deliver_by_date < now,
            Order.status.in_([OrderStatus.DRAFT, OrderStatus.CONFIRMED]),
        )
    )).all()
    if not overdue:
        return 0
    admin_ids = (await db.execute(
        select(User.id).where(User.role.in_(["admin", "super_admin"]), User.is_active.is_(True))
    )).scalars().all()
    already = set((await db.execute(
        select(Notification.user_id, Notification.link).where(
            Notification.title == "Order Overdue", Notification.is_read.is_(False),
        )
    )).all())
    for order_id, order_number, due in overdue:
        link = f"/orders/{order_id}/edit"
        due_utc = due if due.tzinfo else due.replace(tzinfo=timezone.utc)
        days = (now - due_utc).days
        for admin_id in admin_ids:
            if (admin_id, link) not in already:
                db.add(Notification(
                    user_id=admin_id,
                    title="Order Overdue",
                    message=f"Order #{order_number} is {days} day(s) overdue for delivery.",
                    type="error",
                    link=link,
                ))
    logger.info("Checked overdue orders: %d overdue", len(overdue))
    return len(overdue)


OVERDUE_ORDERS = ScheduledJob(
    "overdue orders", 7_310_002, settings.OVERDUE_CHECK_INTERVAL_MINUTES, notify_overdue_orders,
)
DAY_END_INPUTS = ScheduledJob(
    "day-end inputs", 7_310_003, settings.NOTIFIER_INTERVAL_MINUTES, day_end.send_day_end_reminders,
)
JOBS = (OVERDUE_ORDERS, DAY_END_INPUTS)


async def run_job(job: ScheduledJob, now: datetime | None = None) -> int:
    """Run one job now, unless another worker is running it."""
    async with async_session() as db, db.begin():
        if not await _try_lock(db, job.lock_key):
            return 0
        return await job.run(db, now or datetime.now(timezone.utc))


async def check_overdue_orders() -> int:
    return await run_job(OVERDUE_ORDERS)


async def notifier_loop() -> None:
    tick = max(1, settings.NOTIFIER_INTERVAL_MINUTES) * 60
    last_run: dict[str, float] = {}
    while True:
        for job in JOBS:
            if time.monotonic() - last_run.get(job.name, float("-inf")) < max(1, job.every_minutes) * 60:
                continue
            last_run[job.name] = time.monotonic()
            try:
                await run_job(job)
            except Exception:
                logger.exception("Scheduled notification job %r failed", job.name)
        await asyncio.sleep(tick)
