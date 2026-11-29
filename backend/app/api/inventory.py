from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_permission
from app.domain import permissions
from app.database import get_db
from app.models.inventory import InventoryItem, MaterialPurchase
from app.models.user import User
from app.schemas.material import MaterialAdjust, MaterialCreate, MaterialOut, MaterialPurchaseCreate, MaterialPurchaseOut
from app.services import inventory as inventory_service
from app.services.audit import Actor

router = APIRouter(prefix="/inventory", tags=["Inventory"])


def _mat_out(m: InventoryItem) -> dict:
    data = MaterialOut.model_validate(m).model_dump()
    data["is_low_stock"] = inventory_service.is_low_stock(m)
    return data


def _purchase_out(p: MaterialPurchase, show_money: bool = True) -> dict:
    d = MaterialPurchaseOut.model_validate(p).model_dump()
    # What the stock cost is a financial figure.
    d["unit_cost"] = float(p.unit_price or 0) if show_money else None
    d["total_cost"] = round(float(p.quantity) * float(p.unit_price or 0), 2) if show_money else None
    return d


async def _list(db: AsyncSession) -> list[dict]:
    result = await db.execute(select(InventoryItem).order_by(InventoryItem.name))
    return [_mat_out(m) for m in result.scalars().all()]


@router.get("", response_model=list[dict])
async def list_materials(db: AsyncSession = Depends(get_db), user: User = Depends(require_permission("inventory.view"))):
    return await _list(db)


@router.post("", status_code=201)
async def create_material(data: MaterialCreate, request: Request, db: AsyncSession = Depends(get_db), user: User = Depends(require_permission("inventory.manage"))):
    item = await inventory_service.create_item(db, Actor.from_request(user, request), data)
    await db.commit()
    await db.refresh(item)
    return _mat_out(item)


@router.get("/distribution")
async def material_distribution(db: AsyncSession = Depends(get_db), user: User = Depends(require_permission("inventory.view"))):
    return await inventory_service.distribution(db)


@router.get("/overview")
async def materials_overview(db: AsyncSession = Depends(get_db), user: User = Depends(require_permission("inventory.view"))):
    return await _list(db)


@router.get("/{material_id}")
async def get_material(material_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(require_permission("inventory.view"))):
    item = await inventory_service.get_item(db, material_id)
    purchases = await db.execute(
        select(MaterialPurchase).where(MaterialPurchase.material_id == material_id)
        .order_by(MaterialPurchase.purchase_date.desc())
    )
    data = _mat_out(item)
    show_money = permissions.has(user, "financials.view")
    data["purchases"] = [_purchase_out(p, show_money) for p in purchases.scalars().all()]
    return data


@router.get("/{material_id}/movements")
async def list_movements(
    material_id: int,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_permission("inventory.view")),
):
    total, items = await inventory_service.movements(db, material_id, limit=page_size, offset=(page - 1) * page_size)
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.post("/{material_id}/purchase", status_code=201)
async def record_purchase(material_id: int, data: MaterialPurchaseCreate, request: Request, db: AsyncSession = Depends(get_db), user: User = Depends(require_permission("inventory.manage"))):
    if not permissions.has(user, "financials.manage"):
        # Entering what the stock cost is a financial change; record the receipt without it.
        data = data.model_copy(update={"unit_cost": 0, "total_cost": None})
    purchase = await inventory_service.record_purchase(db, Actor.from_request(user, request), material_id, data)
    await db.commit()
    await db.refresh(purchase)
    return _purchase_out(purchase, permissions.has(user, "financials.view"))


@router.post("/{material_id}/adjust")
async def adjust_stock(material_id: int, data: MaterialAdjust, request: Request, db: AsyncSession = Depends(get_db), user: User = Depends(require_permission("inventory.manage"))):
    item = await inventory_service.adjust_stock(db, Actor.from_request(user, request), material_id, data)
    await db.commit()
    return _mat_out(item)
