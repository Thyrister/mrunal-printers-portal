import math
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from app.database import get_db
from app.models.order import (
    JobStatus,
    Order,
    OrderItem,
    OrderStatus,
    OrderType,
    PurchasePayment,
    amount_paid,
    balance_due,
    recompute_production_chain,
)
from app.models.inventory import InventoryItem, JobMaterialAllocation
from app.models.customer import Customer
from app.models.supplier import Supplier
from app.models.user import User
from app.schemas.order import (
    NONE_VALUE,
    OrderCreate,
    OrderUpdate,
    PurchasePaymentCreate,
    billing_error,
    has_printing,
    missing_sale_choices,
    purchase_billing_error,
)
from app.api.deps import get_current_user, require_roles
from app.services.audit import log_audit
from app.services.notifications import notify_user
from app.services.invoice_pdf import generate_invoice_pdf
from app.services.billing_qty import billed_amounts, invoice_with_gst
from app.services.purchase_order_pdf import generate_purchase_order_pdf, purchase_order_email

router = APIRouter(prefix="/orders", tags=["Orders"])


def _require_sale_choices(printing, surface_finishing, punching, pasting) -> None:
    """A sales order cannot be saved until Printing, Surface and Finishing,
    Punching and Pasting each have a selection (or "None of the above")."""
    missing = missing_sale_choices(printing, surface_finishing, punching, pasting)
    if missing:
        raise HTTPException(
            status_code=400,
            detail=f"Select an option, or \"None of the above\", for: {', '.join(missing)}.",
        )


def _require_billing(billing_options: list[str] | None, gst_rate: float | None, purchase: bool = False) -> float:
    """Validate an order's Billing choice and return the GST % to store
    (0 unless the order is billed With GST)."""
    err = (purchase_billing_error if purchase else billing_error)(billing_options, gst_rate)
    if err:
        raise HTTPException(status_code=400, detail=err)
    return float(gst_rate or 0) if "with_gst" in (billing_options or []) else 0.0


def _derive_coating_type(hsl_coating: list[str] | None) -> str | None:
    real = [x for x in (hsl_coating or []) if x and x != NONE_VALUE]
    return ", ".join(real)[:100] if real else None


async def _build_order_items(db: AsyncSession, items_data: list, supplier_id: int | None = None) -> list[OrderItem]:
    """Resolve OrderItemCreate entries (inventory items) into OrderItem rows.

    With `supplier_id` (purchase orders) every material must be one that the
    supplier supplies."""
    supplied: set[int] | None = None
    supplier_name = ""
    if supplier_id is not None and items_data:
        supplier = (await db.execute(select(Supplier).where(Supplier.id == supplier_id))).scalar_one_or_none()
        if not supplier:
            raise HTTPException(status_code=400, detail="Supplier not found")
        supplied = {m.id for m in supplier.materials}
        supplier_name = supplier.name
    out: list[OrderItem] = []
    for item_data in items_data or []:
        material = (await db.execute(select(InventoryItem).where(InventoryItem.id == item_data.material_id))).scalar_one_or_none()
        if not material:
            raise HTTPException(status_code=400, detail=f"Inventory item ID {item_data.material_id} not found")
        if supplied is not None and material.id not in supplied:
            raise HTTPException(
                status_code=400,
                detail=f"{material.name} is not supplied by {supplier_name}. Link it to the supplier first or pick another material.",
            )
        line_total = round(float(item_data.quantity) * float(item_data.unit_price), 2)
        description = (item_data.description or "").strip() or None
        out.append(OrderItem(
            material_id=material.id,
            product_name=material.name,
            description=description,
            unit=material.unit,
            quantity=item_data.quantity,
            unit_price=item_data.unit_price,
            line_total=line_total,
        ))
    return out


def _build_order_out(order: Order) -> dict:
    customer_name = order.customer.name if order.customer else order.party_name
    return {
        "id": order.id,
        "order_number": order.order_number,
        "order_type": order.order_type,
        "customer_id": order.customer_id,
        "supplier_id": order.supplier_id,
        "customer_name": customer_name,
        "supplier_name": order.supplier.name if order.supplier else None,
        "order_date": order.order_date,
        "received_date": order.received_date,
        "deliver_by_date": order.deliver_by_date,
        "po_number": order.po_number,
        "job_name": order.job_name,
        "job_description": order.job_description,
        "job_size": order.job_size,
        "printing": order.printing,
        "printing_front": order.printing_front,
        "printing_back": order.printing_back,
        "surface_finishing": list(order.surface_finishing or []),
        "punching": list(order.punching or []),
        "pasting": list(order.pasting or []),
        "hsl_coating": list(order.hsl_coating or []),
        "billing_options": list(order.billing_options or []),
        "paper_type": order.paper_type,
        "gsm": order.gsm,
        "ups": order.ups,
        "qty": order.qty,
        "sheet_quantity": order.sheet_quantity,
        "rate": float(order.rate) if order.rate is not None else None,
        "subtotal": float(order.subtotal),
        "tax_rate": float(order.tax_rate),
        "tax_amount": float(order.tax_amount),
        "total": float(order.total),
        "status": order.status,
        "notes": order.notes,
        "assigned_to": order.assigned_to,
        "assigned_to_name": order.assigned_user.full_name if order.assigned_user else None,
        "items": [
            {
                "id": i.id,
                "material_id": i.material_id,
                "product_name": i.product_name,
                "description": i.description,
                "unit": i.unit,
                "quantity": float(i.quantity),
                "unit_price": float(i.unit_price),
                "line_total": float(i.line_total),
            }
            for i in order.items
        ],
        "amount_paid": amount_paid(order),
        "balance_due": balance_due(order),
        "payments": [
            {
                "id": p.id,
                "amount": float(p.amount),
                "paid_on": p.paid_on,
                "method": p.method,
                "reference": p.reference,
                "notes": p.notes,
                "created_at": p.created_at,
            }
            for p in order.payments
        ],
        "created_at": order.created_at,
        # Job Card lives on this exact same `orders` row once initialized.
        "print_job_id": order.id if order.job_number is not None else None,
        "print_job_number": order.job_number,
        "print_job_status": order.job_status,
    }


@router.get("", response_model=dict)
async def list_orders(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=500),
    order_type: str | None = Query(None),
    status: str | None = Query(None),
    customer_id: int | None = Query(None),
    search: str = Query("", max_length=100),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    query = select(Order)
    count_query = select(func.count(Order.id))

    if order_type:
        query = query.where(Order.order_type == order_type)
        count_query = count_query.where(Order.order_type == order_type)
    if status:
        query = query.where(Order.status == status)
        count_query = count_query.where(Order.status == status)
    if customer_id:
        query = query.where(Order.customer_id == customer_id)
        count_query = count_query.where(Order.customer_id == customer_id)

    total = (await db.execute(count_query)).scalar() or 0
    results = await db.execute(
        query.order_by(Order.order_date.desc(), Order.id.desc()).offset((page - 1) * page_size).limit(page_size)
    )
    items = results.scalars().unique().all()
    return {
        "items": [_build_order_out(o) for o in items],
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": math.ceil(total / page_size) if total else 0,
    }


@router.get("/{order_id}")
async def get_order(order_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    result = await db.execute(select(Order).where(Order.id == order_id))
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    return _build_order_out(order)


@router.post("", status_code=201)
async def create_order(
    data: OrderCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_roles("super_admin", "admin", "manager")),
):
    if data.order_type == OrderType.SALE:
        _require_sale_choices(data.printing, data.surface_finishing, data.punching, data.pasting)

    max_num = await db.execute(select(func.max(Order.order_number)))
    next_num = (max_num.scalar() or 0) + 1

    rate = data.rate or 0
    qty = data.qty or 0
    subtotal = round(rate * qty, 2)
    tax_rate = data.tax_rate or 0
    tax_rate = _require_billing(data.billing_options, data.tax_rate, purchase=data.order_type == OrderType.PURCHASE)
    tax_amount = round(subtotal * (tax_rate / 100), 2)
    total = round(subtotal + tax_amount, 2)

    sheet_quantity = data.sheet_quantity
    if data.ups and data.qty and data.ups > 0:
        sheet_quantity = math.ceil(data.qty / data.ups)

    party_name = None
    if data.customer_id:
        cust = (await db.execute(select(Customer).where(Customer.id == data.customer_id))).scalar_one_or_none()
        if cust:
            party_name = cust.name

    order_items = await _build_order_items(
        db, data.items, data.supplier_id if data.order_type == OrderType.PURCHASE else None
    )

    if data.order_type == OrderType.PURCHASE and order_items:
        subtotal = round(sum(float(i.line_total) for i in order_items), 2)
        tax_amount = round(subtotal * (tax_rate / 100), 2)
        total = round(subtotal + tax_amount, 2)

    order = Order(
        order_number=next_num,
        order_type=data.order_type,
        customer_id=data.customer_id,
        supplier_id=data.supplier_id,
        party_name=party_name,
        order_date=data.order_date,
        received_date=data.received_date,
        deliver_by_date=data.deliver_by_date,
        po_number=data.po_number,
        job_name=data.job_name,
        job_description=data.job_description,
        job_size=data.job_size,
        full_size=data.job_size,
        printing=data.printing,
        printing_front=data.printing_front if has_printing(data.printing) else None,
        printing_back=data.printing_back if has_printing(data.printing) else None,
        surface_finishing=data.surface_finishing,
        punching=data.punching,
        pasting=data.pasting,
        hsl_coating=data.hsl_coating,
        billing_options=data.billing_options,
        coating_type=_derive_coating_type(data.hsl_coating),
        paper_type=data.paper_type,
        gsm=data.gsm,
        ups=data.ups,
        qty=data.qty,
        sheet_quantity=sheet_quantity,
        rate=data.rate,
        subtotal=subtotal,
        tax_rate=tax_rate,
        tax_amount=tax_amount,
        total=total,
        status=OrderStatus.DRAFT,
        notes=data.notes,
        assigned_to=data.assigned_to,
        created_by=user.id,
    )
    order.items = order_items
    db.add(order)
    await db.commit()
    await db.refresh(order)
    await log_audit(
        db, "orders", order.id, "CREATE",
        user=user, request=request,
        entity_name=f"Order #{next_num}",
        new_values={"order_number": next_num, "order_type": data.order_type, "customer_id": data.customer_id, "total": float(total)},
        description=f"Created Order #{next_num} ({data.order_type})",
    )
    if data.assigned_to:
        await notify_user(db, data.assigned_to, "Order Assigned", f"Order #{next_num} ({data.order_type}) has been assigned to you.", type="info", link=f"/orders/{order.id}/edit")
    await db.commit()
    return _build_order_out(order)


@router.put("/{order_id}")
async def update_order(
    order_id: int,
    data: OrderUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_roles("super_admin", "admin", "manager")),
):
    result = await db.execute(select(Order).where(Order.id == order_id))
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    if order.order_type == OrderType.PURCHASE:
        if order.status != OrderStatus.DRAFT:
            raise HTTPException(status_code=400, detail="Only draft purchase orders can be edited")
    else:
        if order.status in (OrderStatus.COMPLETED, OrderStatus.CANCELLED) or order.job_status in (JobStatus.DELIVERED, JobStatus.CANCELLED):
            raise HTTPException(status_code=400, detail="Completed or cancelled orders cannot be edited")

    old_job_size = order.job_size

    if data.po_number is not None or "po_number" in data.model_fields_set:
        order.po_number = data.po_number
    if data.job_name is not None:
        order.job_name = data.job_name
    if data.job_description is not None or "job_description" in data.model_fields_set:
        order.job_description = data.job_description
    if data.job_size is not None or "job_size" in data.model_fields_set:
        order.job_size = data.job_size
        if not order.full_size or order.full_size == old_job_size:
            order.full_size = data.job_size
    if data.printing is not None:
        order.printing = data.printing
    if "printing_front" in data.model_fields_set:
        order.printing_front = data.printing_front
    if "printing_back" in data.model_fields_set:
        order.printing_back = data.printing_back
    if not has_printing(order.printing):
        order.printing_front = None
        order.printing_back = None
    if data.surface_finishing is not None:
        order.surface_finishing = data.surface_finishing
    if data.punching is not None:
        order.punching = data.punching
    if data.pasting is not None:
        order.pasting = data.pasting
    if data.hsl_coating is not None:
        order.hsl_coating = data.hsl_coating
        derived = _derive_coating_type(data.hsl_coating)
        if derived is not None or not order.coating_type:
            order.coating_type = derived

    if order.order_type == OrderType.SALE:
        _require_sale_choices(order.printing, order.surface_finishing, order.punching, order.pasting)

    if data.paper_type is not None or "paper_type" in data.model_fields_set:
        order.paper_type = data.paper_type
    if "gsm" in data.model_fields_set:
        order.gsm = data.gsm
    if "ups" in data.model_fields_set:
        order.ups = data.ups
    if "qty" in data.model_fields_set:
        order.qty = data.qty
    if "sheet_quantity" in data.model_fields_set and data.sheet_quantity is not None:
        order.sheet_quantity = data.sheet_quantity
    if "rate" in data.model_fields_set:
        order.rate = data.rate

    if order.ups and order.qty and order.ups > 0:
        order.sheet_quantity = math.ceil(order.qty / order.ups)

    current_rate = float(order.rate or 0)
    current_qty_val = order.qty or 0
    subtotal = round(current_rate * current_qty_val, 2)
    order.subtotal = subtotal
    tax_rate = data.tax_rate if data.tax_rate is not None else float(order.tax_rate)
    billing = data.billing_options if data.billing_options is not None else list(order.billing_options or [])
    tax_rate = _require_billing(billing, tax_rate, purchase=order.order_type == OrderType.PURCHASE)
    order.billing_options = billing
    order.tax_rate = tax_rate
    order.tax_amount = round(subtotal * (tax_rate / 100), 2)
    order.total = round(subtotal + float(order.tax_amount), 2)

    if data.items is not None and order.status == OrderStatus.DRAFT:
        for item in order.items:
            await db.delete(item)
        supplier_id = data.supplier_id if data.supplier_id is not None else order.supplier_id
        new_items = await _build_order_items(
            db, data.items, supplier_id if order.order_type == OrderType.PURCHASE else None
        )
        for it in new_items:
            it.order_id = order.id
        order.items = new_items
    if order.order_type == OrderType.PURCHASE:
        order.subtotal = round(sum(float(i.line_total) for i in order.items), 2)
        order.tax_amount = round(order.subtotal * (float(order.tax_rate) / 100), 2)
        order.total = round(order.subtotal + float(order.tax_amount), 2)

    if data.order_date:
        order.order_date = data.order_date
    if "received_date" in data.model_fields_set:
        order.received_date = data.received_date
    if "deliver_by_date" in data.model_fields_set:
        order.deliver_by_date = data.deliver_by_date
    if data.customer_id is not None:
        order.customer_id = data.customer_id
        cust = (await db.execute(select(Customer).where(Customer.id == data.customer_id))).scalar_one_or_none()
        if cust:
            order.party_name = cust.name
    if data.supplier_id is not None:
        order.supplier_id = data.supplier_id
    if "notes" in data.model_fields_set:
        order.notes = data.notes
    if "assigned_to" in data.model_fields_set:
        order.assigned_to = data.assigned_to

    # Keep any initialized Job Card & Production stages on this same row in sync!
    if order.job_number is not None:
        recompute_production_chain(order)

    await db.commit()
    await db.refresh(order)
    await log_audit(
        db, "orders", order.id, "UPDATE",
        user=user, request=request,
        entity_name=f"Order #{order.order_number}",
        new_values=data.model_dump(exclude_unset=True, mode="json"),
        description=f"Updated Order #{order.order_number}",
    )
    await db.commit()
    return _build_order_out(order)


@router.post("/{order_id}/confirm")
async def confirm_order(order_id: int, request: Request, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    result = await db.execute(select(Order).where(Order.id == order_id))
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.status != OrderStatus.DRAFT:
        raise HTTPException(status_code=400, detail="Only draft orders can be confirmed")

    is_purchase = order.order_type == OrderType.PURCHASE

    if not is_purchase:
        for item in order.items:
            if item.material_id:
                material = await db.execute(select(InventoryItem).where(InventoryItem.id == item.material_id))
                material = material.scalar_one_or_none()
                if material:
                    material.current_stock = float(material.current_stock or 0) - float(item.quantity)

    order.status = OrderStatus.PLACED if is_purchase else OrderStatus.CONFIRMED
    new_status_label = "placed" if is_purchase else "confirmed"
    await db.commit()
    await db.refresh(order)
    await log_audit(db, "orders", order.id, "UPDATE", user=user, request=request, entity_name=f"Order #{order.order_number}", new_values={"status": new_status_label}, description=f"{'Placed' if is_purchase else 'Confirmed'} Order #{order.order_number}")
    if order.assigned_to:
        await notify_user(db, order.assigned_to, f"Order {new_status_label.title()}", f"Order #{order.order_number} has been {new_status_label}.", type="success", link="/orders")
    await db.commit()
    return _build_order_out(order)


@router.post("/{order_id}/receive")
async def receive_purchase_order(order_id: int, request: Request, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    result = await db.execute(select(Order).where(Order.id == order_id))
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.order_type != OrderType.PURCHASE:
        raise HTTPException(status_code=400, detail="Only purchase orders can be received")
    if order.status != OrderStatus.PLACED:
        raise HTTPException(status_code=400, detail="Only placed purchase orders can be marked as received")

    for item in order.items:
        if item.material_id:
            material = await db.execute(select(InventoryItem).where(InventoryItem.id == item.material_id))
            material = material.scalar_one_or_none()
            if material:
                material.current_stock = float(material.current_stock or 0) + float(item.quantity)

    order.status = OrderStatus.RECEIVED
    if not order.received_date:
        order.received_date = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(order)
    await log_audit(db, "orders", order.id, "UPDATE", user=user, request=request, entity_name=f"Order #{order.order_number}", new_values={"status": "received"}, description=f"Received Order #{order.order_number} (stock updated)")
    if order.assigned_to:
        await notify_user(db, order.assigned_to, "Order Received", f"Order #{order.order_number} has been received and stock updated.", type="success", link="/orders")
    await db.commit()
    return _build_order_out(order)


@router.post("/{order_id}/complete")
async def complete_order(order_id: int, request: Request, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    result = await db.execute(select(Order).where(Order.id == order_id))
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.order_type == OrderType.PURCHASE:
        if order.status != OrderStatus.RECEIVED:
            raise HTTPException(status_code=400, detail="Only received purchase orders can be completed")
        if balance_due(order) > 0:
            raise HTTPException(
                status_code=400,
                detail=f"Record the full payment first. Balance due: Rs.{balance_due(order):,.2f}",
            )
    elif order.status != OrderStatus.CONFIRMED:
        raise HTTPException(status_code=400, detail="Only confirmed orders can be completed")
    order.status = OrderStatus.COMPLETED
    label = "Completed and paid" if order.order_type == OrderType.PURCHASE else "Completed"
    await log_audit(db, "orders", order.id, "UPDATE", user=user, request=request, entity_name=f"Order #{order.order_number}", new_values={"status": "completed"}, description=f"{label} Order #{order.order_number}")
    if order.assigned_to:
        await notify_user(db, order.assigned_to, "Order Completed", f"Order #{order.order_number} has been marked as completed.", type="success", link="/orders")
    await db.commit()
    return _build_order_out(order)


@router.post("/{order_id}/cancel")
async def cancel_order(order_id: int, request: Request, db: AsyncSession = Depends(get_db), user: User = Depends(require_roles("super_admin", "admin"))):
    result = await db.execute(select(Order).where(Order.id == order_id))
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.status in (OrderStatus.COMPLETED, OrderStatus.CANCELLED):
        raise HTTPException(status_code=400, detail=f"A {order.status} order cannot be cancelled")
    if order.payments:
        raise HTTPException(status_code=400, detail="Payments are recorded on this purchase order, so it cannot be cancelled")

    if order.status == OrderStatus.CONFIRMED:
        for item in order.items:
            if item.material_id:
                material = await db.execute(select(InventoryItem).where(InventoryItem.id == item.material_id))
                material = material.scalar_one_or_none()
                if material:
                    material.current_stock = float(material.current_stock or 0) + float(item.quantity)
    elif order.status == OrderStatus.RECEIVED:
        for item in order.items:
            if item.material_id:
                material = await db.execute(select(InventoryItem).where(InventoryItem.id == item.material_id))
                material = material.scalar_one_or_none()
                if material:
                    material.current_stock = float(material.current_stock or 0) - float(item.quantity)

    # If a Job Card was active on this row and materials had not yet been marked used, return allocations.
    if order.job_number is not None and order.job_status in (JobStatus.CREATED, JobStatus.IN_PRODUCTION):
        allocs = await db.execute(select(JobMaterialAllocation).where(JobMaterialAllocation.order_id == order.id))
        for a in allocs.scalars().all():
            mat = (await db.execute(select(InventoryItem).where(InventoryItem.id == a.material_id))).scalar_one_or_none()
            if mat:
                mat.current_stock = float(mat.current_stock) + float(a.quantity_assigned)
            await db.delete(a)
        order.job_status = JobStatus.CANCELLED

    order.status = OrderStatus.CANCELLED
    await log_audit(db, "orders", order.id, "UPDATE", user=user, request=request, entity_name=f"Order #{order.order_number}", new_values={"status": "cancelled"}, description=f"Cancelled Order #{order.order_number}")
    if order.assigned_to:
        await notify_user(db, order.assigned_to, "Order Cancelled", f"Order #{order.order_number} has been cancelled.", type="warning", link="/orders")
    await db.commit()
    return _build_order_out(order)


@router.post("/{order_id}/share")
async def get_or_mint_share_token(
    order_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_roles("super_admin", "admin", "manager")),
):
    import secrets
    result = await db.execute(select(Order).where(Order.id == order_id))
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if not order.share_token:
        order.share_token = secrets.token_urlsafe(24)
        await db.commit()
        await db.refresh(order)
    return {"share_token": order.share_token, "order_number": order.order_number}


@router.get("/{order_id}/invoice")
async def download_invoice(
    order_id: int,
    with_gst: bool | None = Query(None, description="Force the With GST / Without GST version of the bill"),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    result = await db.execute(select(Order).where(Order.id == order_id))
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    customer = None
    if order.customer_id:
        cust_result = await db.execute(select(Customer).where(Customer.id == order.customer_id))
        customer = cust_result.scalar_one_or_none()

    gst = invoice_with_gst(order, with_gst)
    pdf_bytes = generate_invoice_pdf(order, customer, await billed_amounts(db, order, gst), with_gst=gst)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f"inline; filename=Invoice_MP-INV-{order.order_number:04d}.pdf"},
    )


async def _get_purchase_order(db: AsyncSession, order_id: int) -> Order:
    order = (await db.execute(select(Order).where(Order.id == order_id))).scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.order_type != OrderType.PURCHASE:
        raise HTTPException(status_code=400, detail="This is only available for purchase orders")
    return order


@router.post("/{order_id}/payments", status_code=201)
async def record_payment(
    order_id: int,
    data: PurchasePaymentCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_roles("super_admin", "admin", "manager")),
):
    """Record a (full or part) payment made to the supplier for a received purchase order."""
    order = await _get_purchase_order(db, order_id)
    if order.status != OrderStatus.RECEIVED:
        raise HTTPException(status_code=400, detail="Payments can be recorded once the purchase order is received")
    due = balance_due(order)
    if due <= 0:
        raise HTTPException(status_code=400, detail="This purchase order is already fully paid")
    amount = round(data.amount, 2)
    if amount > due:
        raise HTTPException(status_code=400, detail=f"Amount is more than the balance due (Rs.{due:,.2f})")

    order.payments.append(PurchasePayment(
        amount=amount,
        paid_on=data.paid_on,
        method=data.method,
        reference=(data.reference or "").strip() or None,
        notes=(data.notes or "").strip() or None,
        created_by=user.id,
    ))
    await db.commit()
    await db.refresh(order)
    await log_audit(
        db, "orders", order.id, "UPDATE", user=user, request=request,
        entity_name=f"Order #{order.order_number}",
        new_values={"payment": amount, "amount_paid": amount_paid(order), "balance_due": balance_due(order)},
        description=f"Recorded payment of Rs.{amount:,.2f} on Purchase Order #{order.order_number}",
    )
    await db.commit()
    return _build_order_out(order)


@router.delete("/{order_id}/payments/{payment_id}")
async def delete_payment(
    order_id: int,
    payment_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_roles("super_admin", "admin")),
):
    """Remove a wrongly recorded payment. Not allowed once the order is completed."""
    order = await _get_purchase_order(db, order_id)
    if order.status != OrderStatus.RECEIVED:
        raise HTTPException(status_code=400, detail="Payments can only be changed while the order is received and not yet completed")
    payment = next((p for p in order.payments if p.id == payment_id), None)
    if not payment:
        raise HTTPException(status_code=404, detail="Payment not found")
    amount = float(payment.amount)
    order.payments.remove(payment)
    await db.commit()
    await db.refresh(order)
    await log_audit(
        db, "orders", order.id, "UPDATE", user=user, request=request,
        entity_name=f"Order #{order.order_number}",
        new_values={"removed_payment": amount, "amount_paid": amount_paid(order)},
        description=f"Removed payment of Rs.{amount:,.2f} from Purchase Order #{order.order_number}",
    )
    await db.commit()
    return _build_order_out(order)


@router.get("/{order_id}/purchase-order-pdf")
async def purchase_order_pdf(order_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    """Purchase order PDF for the supplier, built from the order as it is now
    (no rates or totals)."""
    order = await _get_purchase_order(db, order_id)
    pdf_bytes = generate_purchase_order_pdf(order, order.supplier)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f"inline; filename=Purchase_Order_MP-PO-{order.order_number:04d}.pdf"},
    )


@router.get("/{order_id}/purchase-order-email")
async def purchase_order_email_draft(order_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    """Draft email to the supplier with the purchase order details."""
    order = await _get_purchase_order(db, order_id)
    return purchase_order_email(order, order.supplier)
