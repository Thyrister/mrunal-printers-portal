"""Seeding that must run once across all worker processes.

It runs inside a transaction holding a Postgres advisory lock; a worker
that cannot take the lock skips the job, so N workers do the work once. The
scheduled notification jobs live in ``app.services.notifier``.
"""
import logging

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import DEFAULT_ADMIN_PASSWORD, settings
from app.database import async_session
from app.models.inventory import InventoryItem
from app.models.user import User, UserRole
from app.services.auth import hash_password

logger = logging.getLogger(__name__)

SEED_LOCK = 7_310_001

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
