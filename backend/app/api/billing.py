from datetime import datetime, timezone
from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from pydantic import BaseModel
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, or_
from app.database import get_db
from app.models.order import Order, OrderStatus, OrderType
from app.models.customer import Customer
from app.api.deps import get_current_user
from app.services.invoice_pdf import generate_invoice_pdf, generate_custom_invoice_pdf, sale_line_description, COMPANY
from app.services.billing_qty import billed_amounts, invoice_with_gst
from app.models.user import User

router = APIRouter(prefix="/billing", tags=["Billing"])


@router.get("/invoices")
async def search_invoices(
    search: str = Query(None, description="Search by customer name, PO number, or order number"),
    customer_id: int = Query(None),
    status: str = Query(None),
    date_from: str = Query(None),
    date_to: str = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Search and list invoices (orders with sale type)."""
    query = select(Order).where(Order.order_type == OrderType.SALE)
    count_query = select(func.count(Order.id)).where(Order.order_type == OrderType.SALE)

    if status:
        query = query.where(Order.status == status)
        count_query = count_query.where(Order.status == status)

    if customer_id:
        query = query.where(Order.customer_id == customer_id)
        count_query = count_query.where(Order.customer_id == customer_id)

    if date_from:
        dt_from = datetime.fromisoformat(date_from)
        query = query.where(Order.order_date >= dt_from)
        count_query = count_query.where(Order.order_date >= dt_from)

    if date_to:
        dt_to = datetime.fromisoformat(date_to)
        query = query.where(Order.order_date <= dt_to)
        count_query = count_query.where(Order.order_date <= dt_to)

    if search:
        search_term = f"%{search}%"
        # Sub-query for customer name search
        customer_ids_q = select(Customer.id).where(Customer.name.ilike(search_term))
        try:
            order_num = int(search)
            search_filter = or_(
                Order.customer_id.in_(customer_ids_q),
                Order.po_number.ilike(search_term),
                Order.order_number == order_num,
            )
        except ValueError:
            search_filter = or_(
                Order.customer_id.in_(customer_ids_q),
                Order.po_number.ilike(search_term),
            )
        query = query.where(search_filter)
        count_query = count_query.where(search_filter)

    total = (await db.execute(count_query)).scalar() or 0

    result = await db.execute(
        query.order_by(Order.order_date.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    orders = result.scalars().all()

    # Build response with customer names
    items = []
    for o in orders:
        customer_name = None
        if o.customer_id:
            cust = (await db.execute(select(Customer).where(Customer.id == o.customer_id))).scalar_one_or_none()
            customer_name = cust.name if cust else None
        billed = await billed_amounts(db, o)
        gst = invoice_with_gst(o)

        items.append({
            "id": o.id,
            "order_number": o.order_number,
            "invoice_number": f"MP-INV-{o.order_number:04d}",
            "customer_id": o.customer_id,
            "customer_name": customer_name,
            "order_date": o.order_date.isoformat() if o.order_date else None,
            "received_date": o.received_date.isoformat() if o.received_date else None,
            "deliver_by_date": o.deliver_by_date.isoformat() if o.deliver_by_date else None,
            "po_number": o.po_number,
            "ordered_qty": billed.ordered_qty,
            "billed_qty": billed.qty,
            "billed_from_ready_sheet": billed.from_ready_sheet,
            "subtotal": billed.subtotal,
            "with_gst": gst,
            "billing_options": list(o.billing_options or []),
            "tax_rate": float(o.tax_rate) if gst else 0.0,
            "tax_amount": billed.tax_amount,
            "total": billed.total,
            "status": o.status,
            "notes": o.notes,
        })

    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.get("/invoices/{order_id}/pdf")
async def download_invoice_pdf(
    order_id: int,
    with_gst: bool | None = Query(None, description="Force the With GST / Without GST version of the bill"),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Generate and download invoice PDF for an order."""
    from fastapi import HTTPException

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


@router.get("/invoices/{order_id}/prefill")
async def get_invoice_prefill(
    order_id: int,
    with_gst: bool | None = Query(None, description="Prefill the With GST / Without GST version"),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Get prefilled invoice data for editing before PDF generation."""
    from fastapi import HTTPException

    result = await db.execute(select(Order).where(Order.id == order_id))
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    customer = None
    if order.customer_id:
        cust_result = await db.execute(select(Customer).where(Customer.id == order.customer_id))
        customer = cust_result.scalar_one_or_none()

    # Build items list
    line_items = []
    if order.qty and order.rate:
        description = "\n".join(sale_line_description(order))
        billed = await billed_amounts(db, order, with_gst)
        line_items.append({
            "description": description,
            "hsn": "4901",
            "qty": int(billed.qty),
            "rate": float(order.rate),
        })
    for item in order.items:
        line_items.append({
            "description": item.product_name + (f" — {item.description}" if item.description else ""),
            "hsn": "4901",
            "qty": item.quantity,
            "rate": float(item.unit_price),
        })

    buyer_addr_parts = []
    if customer:
        for f in ["address", "city", "state", "zip_code"]:
            v = getattr(customer, f, None)
            if v:
                buyer_addr_parts.append(v)

    gst = invoice_with_gst(order, with_gst)
    return {
        "with_gst": gst,
        "billing_options": list(order.billing_options or []),
        "seller": {
            "name": COMPANY["name"],
            "address": COMPANY["address"],
            "phone": COMPANY["phone"],
            "gstin": COMPANY["gstin"],
            "state": COMPANY["state"],
            "state_code": COMPANY["state_code"],
            "email": COMPANY["email"],
        },
        "buyer": {
            "name": customer.name if customer else "",
            "address": ", ".join(buyer_addr_parts) if buyer_addr_parts else "",
            "phone": getattr(customer, "phone", "") or "" if customer else "",
            "email": getattr(customer, "email", "") or "" if customer else "",
            "gstin": getattr(customer, "gst_number", "") or "" if customer else "",
            "state": getattr(customer, "state", "") or "" if customer else "",
            "state_code": "27" if customer and (customer.state or "").lower().startswith("maharashtra") else "",
        },
        "meta": {
            "invoice_number": f"MP-INV-{order.order_number:04d}",
            "invoice_date": order.order_date.strftime("%d/%m/%Y") if order.order_date else "",
            "po_number": order.po_number or "",
            "received_date": order.received_date.strftime("%d/%m/%Y") if order.received_date else "",
            "deliver_by_date": order.deliver_by_date.strftime("%d/%m/%Y") if order.deliver_by_date else "",
            "order_number": str(order.order_number),
        },
        "items": line_items,
        "tax_rate": float(order.tax_rate) if (order.tax_rate and gst) else 0,
        "notes": order.notes or "",
    }


class InvoiceItem(BaseModel):
    description: str
    hsn: str = "4901"
    qty: int
    rate: float

class CustomInvoiceRequest(BaseModel):
    seller: dict
    buyer: dict
    meta: dict
    items: list[InvoiceItem]
    tax_rate: float = 0
    with_gst: bool = True
    notes: Optional[str] = ""


@router.post("/invoices/generate-pdf")
async def generate_custom_pdf(
    data: CustomInvoiceRequest,
    user: User = Depends(get_current_user),
):
    """Generate invoice PDF from user-edited data."""
    pdf_bytes = generate_custom_invoice_pdf(data.model_dump())
    inv_no = data.meta.get("invoice_number", "Invoice")
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f"inline; filename={inv_no}.pdf"},
    )
