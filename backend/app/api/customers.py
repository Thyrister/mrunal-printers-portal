from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, or_
from app.database import get_db
from app.models.customer import Customer
from app.schemas.contacts import CustomerCreate, CustomerUpdate, CustomerOut
from app.api.deps import require_permission
from app.services.audit import log_audit
from app.models.user import User
import math

router = APIRouter(prefix="/customers", tags=["Customers"])


@router.get("", response_model=dict)
async def list_customers(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=1000),
    search: str = Query("", max_length=100),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_permission("customers.view")),
):
    query = select(Customer).where(Customer.is_active == True)
    count_query = select(func.count(Customer.id)).where(Customer.is_active == True)

    if search:
        filter_cond = or_(
            Customer.name.ilike(f"%{search}%"),
            Customer.company_name.ilike(f"%{search}%"),
            Customer.contact_person.ilike(f"%{search}%"),
            Customer.city.ilike(f"%{search}%"),
            Customer.phone.ilike(f"%{search}%"),
            Customer.email.ilike(f"%{search}%"),
        )
        query = query.where(filter_cond)
        count_query = count_query.where(filter_cond)

    total = (await db.execute(count_query)).scalar() or 0
    results = await db.execute(
        query.order_by(Customer.name).offset((page - 1) * page_size).limit(page_size)
    )
    items = results.scalars().all()
    return {
        "items": [CustomerOut.model_validate(c) for c in items],
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": math.ceil(total / page_size) if total else 0,
    }


@router.get("/{customer_id}", response_model=CustomerOut)
async def get_customer(customer_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(require_permission("customers.view"))):
    result = await db.execute(select(Customer).where(Customer.id == customer_id, Customer.is_active == True))
    customer = result.scalar_one_or_none()
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")
    return customer


@router.post("", response_model=CustomerOut, status_code=201)
async def create_customer(data: CustomerCreate, request: Request, db: AsyncSession = Depends(get_db), user: User = Depends(require_permission("customers.manage"))):
    customer = Customer(**data.model_dump())
    db.add(customer)
    await db.flush()
    await log_audit(
        db, "customers", customer.id, "CREATE",
        user=user, request=request,
        entity_name=customer.name,
        new_values=data.model_dump(),
        description=f"Created customer '{customer.name}'",
    )
    await db.commit()
    await db.refresh(customer)
    return customer


@router.put("/{customer_id}", response_model=CustomerOut)
async def update_customer(customer_id: int, data: CustomerUpdate, request: Request, db: AsyncSession = Depends(get_db), user: User = Depends(require_permission("customers.manage"))):
    result = await db.execute(select(Customer).where(Customer.id == customer_id, Customer.is_active == True))
    customer = result.scalar_one_or_none()
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")

    old_values = {c.key: getattr(customer, c.key) for c in Customer.__table__.columns if c.key not in ("id", "created_at", "updated_at")}
    update_data = data.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(customer, key, value)
    await db.flush()
    await log_audit(
        db, "customers", customer.id, "UPDATE",
        user=user, request=request,
        entity_name=customer.name,
        old_values=old_values, new_values=update_data,
        description=f"Updated customer '{customer.name}'",
    )
    await db.commit()
    await db.refresh(customer)
    return customer


@router.delete("/{customer_id}", status_code=204)
async def delete_customer(customer_id: int, request: Request, db: AsyncSession = Depends(get_db), user: User = Depends(require_permission("records.cancel"))):
    """Soft delete: the customer disappears from lists, its orders keep pointing at it."""
    customer = (await db.execute(select(Customer).where(Customer.id == customer_id, Customer.is_active == True))).scalar_one_or_none()  # noqa: E712
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")
    customer.is_active = False
    await log_audit(
        db, "customers", customer.id, "DELETE", user=user, request=request, entity_name=customer.name,
        description=f"Deleted customer '{customer.name}'",
    )
    await db.commit()
