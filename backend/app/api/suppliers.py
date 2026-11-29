from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, or_
from app.database import get_db
from app.models.supplier import Supplier, supplier_materials
from app.models.inventory import InventoryItem
from app.models.order import Order
from app.schemas.contacts import SupplierCreate, SupplierUpdate, SupplierOut
from app.api.deps import get_current_user, require_roles
from app.services.audit import log_audit
from app.models.user import User
import math

router = APIRouter(prefix="/suppliers", tags=["Suppliers"])


@router.get("", response_model=dict)
async def list_suppliers(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=1000),
    search: str = Query("", max_length=100),
    material_id: int | None = Query(None),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    query = select(Supplier).where(Supplier.is_active == True)
    count_query = select(func.count(Supplier.id.distinct())).where(Supplier.is_active == True)

    if search:
        filter_cond = or_(
            Supplier.name.ilike(f"%{search}%"),
            Supplier.company_name.ilike(f"%{search}%"),
            Supplier.city.ilike(f"%{search}%"),
            Supplier.phone.ilike(f"%{search}%"),
            Supplier.email.ilike(f"%{search}%"),
        )
        query = query.where(filter_cond)
        count_query = count_query.where(filter_cond)

    if material_id is not None:
        query = query.join(supplier_materials, supplier_materials.c.supplier_id == Supplier.id).where(
            supplier_materials.c.material_id == material_id
        )
        count_query = count_query.join(supplier_materials, supplier_materials.c.supplier_id == Supplier.id).where(
            supplier_materials.c.material_id == material_id
        )

    total = (await db.execute(count_query)).scalar() or 0
    results = await db.execute(
        query.order_by(Supplier.name).offset((page - 1) * page_size).limit(page_size)
    )
    items = results.scalars().unique().all()
    return {
        "items": [SupplierOut.model_validate(s) for s in items],
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": math.ceil(total / page_size) if total else 0,
    }


@router.get("/{supplier_id}", response_model=SupplierOut)
async def get_supplier(supplier_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    result = await db.execute(select(Supplier).where(Supplier.id == supplier_id, Supplier.is_active == True))
    supplier = result.scalar_one_or_none()
    if not supplier:
        raise HTTPException(status_code=404, detail="Supplier not found")
    return supplier


async def _resolve_materials(db: AsyncSession, ids: list[int] | None) -> list[InventoryItem]:
    if not ids:
        return []
    res = await db.execute(select(InventoryItem).where(InventoryItem.id.in_(ids)))
    return list(res.scalars().all())


@router.post("", response_model=SupplierOut, status_code=201)
async def create_supplier(data: SupplierCreate, request: Request, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    payload = data.model_dump()
    material_ids = payload.pop("material_ids", None) or []
    supplier = Supplier(**payload)
    supplier.materials = await _resolve_materials(db, material_ids)
    db.add(supplier)
    await db.commit()
    await db.refresh(supplier)
    await log_audit(db, "suppliers", supplier.id, "CREATE", user=user, request=request, entity_name=supplier.name, new_values=payload, description=f"Created supplier '{supplier.name}'")
    await db.commit()
    return supplier


@router.put("/{supplier_id}", response_model=SupplierOut)
async def update_supplier(supplier_id: int, data: SupplierUpdate, request: Request, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    result = await db.execute(select(Supplier).where(Supplier.id == supplier_id, Supplier.is_active == True))
    supplier = result.scalar_one_or_none()
    if not supplier:
        raise HTTPException(status_code=404, detail="Supplier not found")

    old_values = {c.key: getattr(supplier, c.key) for c in Supplier.__table__.columns if c.key not in ("id", "created_at", "updated_at")}
    update_data = data.model_dump(exclude_unset=True)
    material_ids = update_data.pop("material_ids", None)
    for key, value in update_data.items():
        setattr(supplier, key, value)
    if material_ids is not None:
        supplier.materials = await _resolve_materials(db, material_ids)
    await db.commit()
    await db.refresh(supplier)
    await log_audit(db, "suppliers", supplier.id, "UPDATE", user=user, request=request, entity_name=supplier.name, old_values=old_values, new_values=update_data, description=f"Updated supplier '{supplier.name}'")
    await db.commit()
    return supplier


@router.delete("/{supplier_id}", status_code=204)
async def delete_supplier(supplier_id: int, request: Request, db: AsyncSession = Depends(get_db), user: User = Depends(require_roles("super_admin", "admin"))):
    result = await db.execute(select(Supplier).where(Supplier.id == supplier_id))
    supplier = result.scalar_one_or_none()
    if not supplier:
        raise HTTPException(status_code=404, detail="Supplier not found")
    name = supplier.name
    order_count = await db.execute(select(func.count(Order.id)).where(Order.supplier_id == supplier_id))
    if (order_count.scalar() or 0) > 0:
        supplier.is_active = False
        await log_audit(db, "suppliers", supplier.id, "DELETE", user=user, request=request, entity_name=name, description=f"Soft-deleted supplier '{name}' (has linked orders)")
        await db.commit()
        return
    await log_audit(db, "suppliers", supplier.id, "DELETE", user=user, request=request, entity_name=name, description=f"Deleted supplier '{name}'")
    await db.delete(supplier)
    await db.commit()
