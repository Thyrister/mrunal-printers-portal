"""Inventory workflows: master data, purchases, adjustments and job allocations.

Stock itself only changes through ``stock.move_stock``; like the other
services these functions flush but never commit.
"""
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import DomainError, NotFound
from app.models.inventory import (
    InventoryItem,
    JobMaterialAllocation,
    MaterialConsumptionLog,
    MaterialPurchase,
    StockMovement,
    StockMovementKind,
)
from app.models.order import JobStatus, Order
from app.models.settings import StockAdjustment
from app.models.user import User
from app.schemas.material import MaterialAdjust, MaterialCreate, MaterialPurchaseCreate
from app.services import stock
from app.services.audit import Actor, log_audit

ACTIVE_JOB_STATUSES = (JobStatus.CREATED.value, JobStatus.IN_PRODUCTION.value)


def _dec(value: Any) -> Decimal:
    return value if isinstance(value, Decimal) else Decimal(str(value))


def is_low_stock(item: InventoryItem) -> bool:
    return bool(item.low_stock_threshold) and item.current_stock <= item.low_stock_threshold


async def get_item(db: AsyncSession, material_id: int) -> InventoryItem:
    item = await db.get(InventoryItem, material_id)
    if item is None:
        raise NotFound("Material not found")
    return item


async def create_item(db: AsyncSession, actor: Actor, data: MaterialCreate) -> InventoryItem:
    if await db.scalar(select(InventoryItem.id).where(InventoryItem.name == data.name)):
        raise DomainError(f"Material '{data.name}' already exists")
    item = InventoryItem(**data.model_dump(exclude={"current_stock"}), current_stock=0, total_consumed=0)
    db.add(item)
    await db.flush()
    if data.current_stock:
        await stock.move_stock(db, item.id, data.current_stock, kind=StockMovementKind.OPENING,
                               user_id=actor.user.id, note="Opening stock")
    await log_audit(db, "inventory_items", item.id, "CREATE", actor=actor, entity_name=item.name,
                    new_values=data.model_dump(), description=f"Created inventory item '{item.name}'")
    return item


async def record_purchase(
    db: AsyncSession, actor: Actor, material_id: int, data: MaterialPurchaseCreate,
) -> MaterialPurchase:
    item = await get_item(db, material_id)
    dump = data.model_dump(exclude={"unit_cost", "total_cost"})
    purchase = MaterialPurchase(material_id=material_id, created_by=actor.user.id, unit_price=data.unit_cost, **dump)
    db.add(purchase)
    await db.flush()
    note = f"Purchase #{purchase.id}" + (f", invoice {data.invoice_number}" if data.invoice_number else "")
    await stock.move_stock(db, material_id, data.quantity, kind=StockMovementKind.PURCHASE,
                           user_id=actor.user.id, note=note)
    await log_audit(db, "material_purchases", purchase.id, "CREATE", actor=actor,
                    entity_name=f"{item.name} purchase", new_values=data.model_dump(mode="json"),
                    description=f"Recorded purchase of {data.quantity} {item.unit} of '{item.name}'")
    return purchase


async def adjust_stock(db: AsyncSession, actor: Actor, material_id: int, data: MaterialAdjust) -> InventoryItem:
    item = await get_item(db, material_id)
    delta = data.quantity if data.adjustment_type == "+" else -data.quantity
    await stock.move_stock(db, material_id, delta, kind=StockMovementKind.ADJUSTMENT,
                           user_id=actor.user.id, note=data.reason)
    db.add(StockAdjustment(material_id=material_id, adjustment_type=data.adjustment_type,
                           quantity=data.quantity, reason=data.reason, created_by=actor.user.id))
    await log_audit(db, "inventory_items", item.id, "UPDATE", actor=actor, entity_name=item.name,
                    new_values={"adjustment": f"{data.adjustment_type}{data.quantity}", "reason": data.reason},
                    description=f"Adjusted stock of '{item.name}' by {data.adjustment_type}{data.quantity} "
                                f"{item.unit} ({data.reason})")
    return item


async def distribution(db: AsyncSession) -> list[dict]:
    """Per item: available, assigned to active jobs, and used."""
    assigned = dict((await db.execute(
        select(JobMaterialAllocation.material_id, func.sum(JobMaterialAllocation.quantity_assigned))
        .join(Order, Order.id == JobMaterialAllocation.order_id)
        .where(Order.job_status.in_(ACTIVE_JOB_STATUSES))
        .group_by(JobMaterialAllocation.material_id)
    )).all())
    used = dict((await db.execute(
        select(JobMaterialAllocation.material_id, func.sum(JobMaterialAllocation.quantity_used))
        .group_by(JobMaterialAllocation.material_id)
    )).all())
    items = (await db.execute(select(InventoryItem).order_by(InventoryItem.name))).scalars().all()
    return [
        {
            "id": m.id,
            "name": m.name,
            "unit": m.unit,
            "current_stock": float(m.current_stock),
            "assigned": round(float(assigned.get(m.id) or 0), 2),
            "used": round(float(used.get(m.id) or 0), 2),
            "total_consumed": float(m.total_consumed),
            "low_stock_threshold": float(m.low_stock_threshold),
            "is_low_stock": is_low_stock(m),
        }
        for m in items
    ]


async def movements(db: AsyncSession, material_id: int, *, limit: int, offset: int) -> tuple[int, list[dict]]:
    await get_item(db, material_id)
    total = await db.scalar(select(func.count(StockMovement.id)).where(StockMovement.material_id == material_id))
    rows = (await db.execute(
        select(StockMovement, User.full_name, Order.order_number)
        .outerjoin(User, User.id == StockMovement.created_by)
        .outerjoin(Order, Order.id == StockMovement.order_id)
        .where(StockMovement.material_id == material_id)
        .order_by(StockMovement.id.desc())
        .offset(offset).limit(limit)
    )).all()
    return total or 0, [
        {
            "id": m.id,
            "kind": m.kind,
            "quantity": float(m.quantity),
            "balance_after": float(m.balance_after),
            "order_id": m.order_id,
            "order_number": order_number,
            "note": m.note,
            "created_by_name": name,
            "created_at": m.created_at,
        }
        for m, name, order_number in rows
    ]


# ── Job card allocations ────────────────────────────────────────────────

async def assign_to_job(db: AsyncSession, actor: Actor, order: Order, items: list) -> None:
    """Allocate inventory to the job card, taking it out of stock."""
    for item in items:
        await stock.move_stock(db, item.material_id, -_dec(item.quantity_assigned), kind=StockMovementKind.JOB_ISSUE,
                               order_id=order.id, user_id=actor.user.id, note=f"Job #{order.job_number}")
        db.add(JobMaterialAllocation(order_id=order.id, material_id=item.material_id,
                                     quantity_assigned=item.quantity_assigned, quantity_used=0))


async def return_from_job(db: AsyncSession, actor: Actor, order: Order) -> None:
    """Put the job card's allocations back into stock and remove them."""
    allocs = await db.execute(select(JobMaterialAllocation).where(JobMaterialAllocation.order_id == order.id))
    for a in allocs.scalars().all():
        await stock.move_stock(db, a.material_id, _dec(a.quantity_assigned), kind=StockMovementKind.JOB_RETURN,
                               order_id=order.id, user_id=actor.user.id, note=f"Job #{order.job_number}")
        await db.delete(a)


async def consume_job_allocations(db: AsyncSession, order: Order) -> None:
    """Mark everything allocated to a finished job card as used."""
    allocs = await db.execute(select(JobMaterialAllocation).where(JobMaterialAllocation.order_id == order.id))
    for a in allocs.scalars().all():
        if a.quantity_used == 0:
            a.quantity_used = a.quantity_assigned
            await stock.add_consumed(db, a.material_id, a.quantity_assigned)
            db.add(MaterialConsumptionLog(material_id=a.material_id, order_id=order.id,
                                          quantity_consumed=a.quantity_assigned))
