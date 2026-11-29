"""Seeding and periodic jobs that must run once across all worker processes.

Each job runs inside a transaction holding a Postgres advisory lock; a worker
that cannot take the lock skips the job, so N workers do the work once.
"""
import asyncio
import logging
from datetime import datetime, timezone

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import DEFAULT_ADMIN_PASSWORD, settings
from app.database import async_session
from app.models.inventory import InventoryItem
from app.models.notification import Notification
from app.models.order import Order, OrderStatus
from app.models.user import User, UserRole
from app.services.auth import hash_password

logger = logging.getLogger(__name__)

SEED_LOCK = 7_310_001
OVERDUE_LOCK = 7_310_002

DEFAULT_MATERIALS = [
    {"name": "CTP Plate 770mm", "unit": "Pcs", "consumption_rate": 1, "low_stock_threshold": 10},
    {"name": "CTP Plate 800mm", "unit": "Pcs", "consumption_rate": 1, "low_stock_threshold": 10},
    {"name": "Duplex", "unit": "Sheets", "consumption_rate": 1, "low_stock_threshold": 500},
    {"name": "Film", "unit": "Kg", "consumption_rate": 190, "low_stock_threshold": 2},
    {"name": "Gum", "unit": "Kg", "consumption_rate": 350, "low_stock_threshold": 1},
    {"name": "Chemical", "unit": "Litre", "consumption_rate": 625, "low_stock_threshold": 1},
    {"name": "Thinner", "unit": "Kg", "consumption_rate": 215, "low_stock_threshold": 1},
]


async def _try_lock(db: AsyncSession, key: int) -> bool:
    return bool(await db.scalar(text("SELECT pg_try_advisory_xact_lock(:k)"), {"k": key}))


async def _seed_admin(db: AsyncSession) -> None:
    if await db.scalar(select(User.id).where(User.email == settings.FIRST_ADMIN_EMAIL)):
        return
    password = settings.FIRST_ADMIN_PASSWORD
    if not password or (settings.is_production and password == DEFAULT_ADMIN_PASSWORD):
        logger.error("FIRST_ADMIN_PASSWORD is empty or the default; not creating the first admin user")
        return
    db.add(User(
        email=settings.FIRST_ADMIN_EMAIL,
        hashed_password=hash_password(password),
        full_name="Admin",
        role=UserRole.ADMIN,
    ))
    logger.info("Default admin user created: %s", settings.FIRST_ADMIN_EMAIL)


async def _seed_materials(db: AsyncSession) -> None:
    existing = set((await db.execute(select(InventoryItem.name))).scalars())
    for mat in DEFAULT_MATERIALS:
        if mat["name"] not in existing:
            db.add(InventoryItem(**mat, current_stock=0, total_consumed=0))


async def seed() -> None:
    async with async_session() as db, db.begin():
        if not await _try_lock(db, SEED_LOCK):
            return
        await _seed_admin(db)
        await _seed_materials(db)


async def check_overdue_orders() -> int:
    """Notify admins about orders past their delivery date. Returns the number overdue."""
    now = datetime.now(timezone.utc)
    async with async_session() as db, db.begin():
        if not await _try_lock(db, OVERDUE_LOCK):
            return 0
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


async def overdue_loop() -> None:
    interval = max(1, settings.OVERDUE_CHECK_INTERVAL_MINUTES) * 60
    while True:
        try:
            await check_overdue_orders()
        except Exception:
            logger.exception("Overdue order check failed")
        await asyncio.sleep(interval)
