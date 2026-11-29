"""Row locks for read-modify-write workflows.

Loading a row ``FOR UPDATE`` makes a second request on the same row wait until
the first commits, then see its result, so status checks such as "only a draft
can be confirmed" hold even when two users click at the same moment.
"""
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFound
from app.models.order import Order


async def lock_order(db: AsyncSession, order_id: int, *, job_only: bool = False) -> Order:
    stmt = select(Order).where(Order.id == order_id)
    if job_only:
        stmt = stmt.where(Order.job_number.is_not(None))
    stmt = stmt.with_for_update(of=Order).execution_options(populate_existing=True)
    order = (await db.execute(stmt)).scalar_one_or_none()
    if order is None:
        raise NotFound("Job not found" if job_only else "Order not found")
    return order
