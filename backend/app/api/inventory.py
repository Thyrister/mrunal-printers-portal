from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, case
from app.database import get_db
from app.models.inventory import InventoryItem, MaterialPurchase, JobMaterialAllocation
from app.models.order import Order
from app.models.settings import StockAdjustment
from app.schemas.material import MaterialOut, MaterialCreate, MaterialPurchaseCreate, MaterialPurchaseOut, MaterialAdjust, MaterialDetailOut
from app.api.deps import get_current_user, require_roles
from app.services.audit import log_audit
from app.models.user import User

router = APIRouter(prefix="/inventory", tags=["Inventory"])


def _mat_out(m: InventoryItem) -> dict:
    data = MaterialOut.model_validate(m).model_dump()
    data["is_low_stock"] = float(m.current_stock) <= float(m.low_stock_threshold) if m.low_stock_threshold else False
    return data


@router.get("", response_model=list[dict])
async def list_materials(db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    result = await db.execute(select(InventoryItem).order_by(InventoryItem.name))
    return [_mat_out(m) for m in result.scalars().all()]


@router.post("", status_code=201)
async def create_material(data: MaterialCreate, request: Request, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    existing = await db.execute(select(InventoryItem).where(InventoryItem.name == data.name))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail=f"Material '{data.name}' already exists")
    mat = InventoryItem(**data.model_dump())
    db.add(mat)
    await db.commit()
    await db.refresh(mat)
    await log_audit(db, "inventory_items", mat.id, "CREATE", user=user, request=request, entity_name=mat.name, new_values=data.model_dump(), description=f"Created inventory item '{mat.name}'")
    await db.commit()
    return _mat_out(mat)


@router.get("/distribution")
async def material_distribution(db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    """Return per-material breakdown: available, assigned (active jobs), used (completed jobs)."""
    materials = await db.execute(select(InventoryItem).order_by(InventoryItem.name))
    result = []
    for m in materials.scalars().all():
        # Assigned = allocated to jobs that are created or in_production
        assigned_q = await db.execute(
            select(func.coalesce(func.sum(JobMaterialAllocation.quantity_assigned), 0)).where(
                JobMaterialAllocation.material_id == m.id,
                JobMaterialAllocation.order_id == Order.id,
                Order.job_status.in_(["created", "in_production"]),
            )
        )
        assigned = float(assigned_q.scalar() or 0)

        # Used = sum of quantity_used across all allocations
        used_q = await db.execute(
            select(func.coalesce(func.sum(JobMaterialAllocation.quantity_used), 0)).where(
                JobMaterialAllocation.material_id == m.id,
            )
        )
        used = float(used_q.scalar() or 0)

        result.append({
            "id": m.id,
            "name": m.name,
            "unit": m.unit,
            "current_stock": float(m.current_stock),
            "assigned": round(assigned, 2),
            "used": round(used, 2),
            "total_consumed": float(m.total_consumed),
            "low_stock_threshold": float(m.low_stock_threshold),
            "is_low_stock": float(m.current_stock) <= float(m.low_stock_threshold) if m.low_stock_threshold else False,
        })
    return result


@router.get("/overview")
async def materials_overview(db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    result = await db.execute(select(InventoryItem).order_by(InventoryItem.name))
    materials = result.scalars().all()
    return [_mat_out(m) for m in materials]


def _purchase_out(p: MaterialPurchase) -> dict:
    d = MaterialPurchaseOut.model_validate(p).model_dump()
    d["unit_cost"] = float(p.unit_price or 0)
    d["total_cost"] = round(float(p.quantity) * float(p.unit_price or 0), 2)
    return d


@router.get("/{material_id}")
async def get_material(material_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    result = await db.execute(select(InventoryItem).where(InventoryItem.id == material_id))
    material = result.scalar_one_or_none()
    if not material:
        raise HTTPException(status_code=404, detail="Material not found")

    purchases = await db.execute(
        select(MaterialPurchase).where(MaterialPurchase.material_id == material_id).order_by(MaterialPurchase.purchase_date.desc())
    )
    data = _mat_out(material)
    data["purchases"] = [_purchase_out(p) for p in purchases.scalars().all()]
    return data


@router.post("/{material_id}/purchase", status_code=201)
async def record_purchase(material_id: int, data: MaterialPurchaseCreate, request: Request, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    result = await db.execute(select(InventoryItem).where(InventoryItem.id == material_id))
    material = result.scalar_one_or_none()
    if not material:
        raise HTTPException(status_code=404, detail="Material not found")

    dump = data.model_dump(exclude={"unit_cost", "total_cost"})
    dump["unit_price"] = data.unit_cost
    purchase = MaterialPurchase(
        material_id=material_id,
        created_by=user.id,
        **dump,
    )
    db.add(purchase)
    material.current_stock = float(material.current_stock) + data.quantity
    await db.commit()
    await db.refresh(purchase)
    await log_audit(db, "material_purchases", purchase.id, "CREATE", user=user, request=request, entity_name=f"{material.name} purchase", new_values=data.model_dump(mode="json"), description=f"Recorded purchase of {data.quantity} {material.unit} of '{material.name}'")
    await db.commit()
    return _purchase_out(purchase)


@router.post("/{material_id}/adjust")
async def adjust_stock(material_id: int, data: MaterialAdjust, request: Request, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    result = await db.execute(select(InventoryItem).where(InventoryItem.id == material_id))
    material = result.scalar_one_or_none()
    if not material:
        raise HTTPException(status_code=404, detail="Material not found")

    if data.adjustment_type == "+":
        material.current_stock = float(material.current_stock) + data.quantity
    elif data.adjustment_type == "-":
        material.current_stock = float(material.current_stock) - data.quantity
    else:
        raise HTTPException(status_code=400, detail="adjustment_type must be '+' or '-'")

    adj = StockAdjustment(
        material_id=material_id,
        adjustment_type=data.adjustment_type,
        quantity=data.quantity,
        reason=data.reason,
        created_by=user.id,
    )
    db.add(adj)
    await db.commit()
    await log_audit(db, "inventory_items", material.id, "UPDATE", user=user, request=request, entity_name=material.name, new_values={"adjustment": f"{data.adjustment_type}{data.quantity}", "reason": data.reason}, description=f"Adjusted stock of '{material.name}' by {data.adjustment_type}{data.quantity} {material.unit} ({data.reason or 'no reason'})")
    await db.commit()
    return _mat_out(material)


# The same endpoints under the old /materials path, so existing links and
# clients keep working. Hidden from the API docs.
legacy_router = APIRouter(prefix="/materials", include_in_schema=False)
for _route in router.routes:
    legacy_router.add_api_route(
        _route.path[len(router.prefix):] or "",
        _route.endpoint,
        methods=list(_route.methods),
        status_code=_route.status_code,
        response_model=_route.response_model,
    )
