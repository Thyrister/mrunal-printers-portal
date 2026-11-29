"""Every change to inventory stock goes through here.

Stock is changed with a single ``UPDATE ... SET current_stock = current_stock + :delta``
guarded by ``current_stock + :delta >= 0``, so concurrent movements never
lose each other's updates and stock can never go below zero.
"""
from decimal import Decimal

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import set_committed_value
from sqlalchemy.orm.util import identity_key

from app.core.errors import InsufficientStock, NotFound
from app.models.inventory import InventoryItem


def _dec(value: float | Decimal) -> Decimal:
    return value if isinstance(value, Decimal) else Decimal(str(value))


def _fmt(value: Decimal | float) -> str:
    return f"{float(value):g}"


def _sync_loaded(db: AsyncSession, material_id: int, **values: Decimal) -> None:
    obj = db.sync_session.identity_map.get(identity_key(InventoryItem, material_id))
    if obj is not None:
        for attr, val in values.items():
            set_committed_value(obj, attr, val)


async def move_stock(db: AsyncSession, material_id: int, delta: float | Decimal) -> Decimal:
    """Add ``delta`` (negative to take stock out) and return the new stock.

    Raises InsufficientStock when taking out more than is available."""
    d = _dec(delta)
    col = InventoryItem.current_stock
    stmt = (
        update(InventoryItem)
        .where(InventoryItem.id == material_id, col + d >= 0)
        .values(current_stock=col + d)
        .returning(InventoryItem.current_stock)
        .execution_options(synchronize_session=False)
    )
    new_stock = (await db.execute(stmt)).scalar_one_or_none()
    if new_stock is None:
        item = (
            await db.execute(select(InventoryItem.name, InventoryItem.unit, col).where(InventoryItem.id == material_id))
        ).one_or_none()
        if item is None:
            raise NotFound(f"Inventory item ID {material_id} not found")
        name, unit, stock = item
        raise InsufficientStock(
            f"Not enough {name} in stock: {_fmt(stock)} {unit} available, {_fmt(-d)} {unit} needed.",
            material_id=material_id,
            available=float(stock),
            required=float(-d),
        )
    _sync_loaded(db, material_id, current_stock=new_stock)
    return new_stock


async def add_consumed(db: AsyncSession, material_id: int, qty: float | Decimal) -> None:
    col = InventoryItem.total_consumed
    stmt = (
        update(InventoryItem)
        .where(InventoryItem.id == material_id)
        .values(total_consumed=col + _dec(qty))
        .returning(col)
        .execution_options(synchronize_session=False)
    )
    total = (await db.execute(stmt)).scalar_one_or_none()
    if total is not None:
        _sync_loaded(db, material_id, total_consumed=total)
