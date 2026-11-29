"""Document numbers from Postgres sequences: unique under concurrency, never reused."""
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


async def next_order_number(db: AsyncSession) -> int:
    return int(await db.scalar(text("SELECT nextval('order_number_seq')")))


async def next_job_number(db: AsyncSession) -> int:
    return int(await db.scalar(text("SELECT nextval('job_number_seq')")))
