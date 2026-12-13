from datetime import datetime

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_permission
from app.core.errors import NotFound
from app.database import get_db
from app.models.customer import Customer
from app.models.invoice import Invoice, InvoiceStatus
from app.models.order import Order, OrderStatus, OrderType
from app.models.user import User
from app.schemas.invoice import CancelInvoiceRequest, InvoiceData, IssueInvoiceRequest
from app.services import billing as billing_service
from app.services.audit import Actor
from app.services.billing_qty import billed_amounts, invoice_with_gst
from app.services.invoice_pdf import generate_invoice_pdf

router = APIRouter(prefix="/billing", tags=["Billing"], dependencies=[Depends(require_permission("billing.view"))])


def _pdf(content: bytes, number: str) -> Response:
    filename = "Invoice_" + number.replace("/", "-")
    return Response(content=content, media_type="application/pdf",
                    headers={"Content-Disposition": f"inline; filename={filename}.pdf"})


async def _sale_order(db: AsyncSession, order_id: int) -> Order:
    order = await db.get(Order, order_id)
    if order is None or order.order_type != OrderType.SALE:
        raise NotFound("Order not found")
    return order


@router.get("/invoices")
async def search_invoices(
    search: str = Query(None, description="Search by customer name, PO number, order or invoice number"),
    customer_id: int = Query(None),
    status: str = Query(None),
    date_from: str = Query(None),
    date_to: str = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_permission("billing.view")),
):
    """Sales orders with their issued invoice, if any."""
    live = and_(Invoice.order_id == Order.id, Invoice.status == InvoiceStatus.ISSUED.value)
    filters = [Order.order_type == OrderType.SALE, Order.status != OrderStatus.ENQUIRY]
    if status:
        filters.append(Order.status == status)
    if customer_id:
        filters.append(Order.customer_id == customer_id)
    if date_from:
        filters.append(Order.order_date >= datetime.fromisoformat(date_from))
    if date_to:
        filters.append(Order.order_date <= datetime.fromisoformat(date_to))
    if search:
        term = f"%{search.strip()}%"
        matches = [Customer.name.ilike(term), Order.po_number.ilike(term), Invoice.invoice_number.ilike(term)]
        if search.strip().isdigit():
            matches.append(Order.order_number == int(search.strip()))
        filters.append(or_(*matches))

    base = (
        select(Order, Customer.name, Invoice)
        .outerjoin(Customer, Customer.id == Order.customer_id)
        .outerjoin(Invoice, live)
        .where(*filters)
    )
    total = await db.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = (await db.execute(
        base.order_by(Order.order_date.desc(), Order.id.desc()).offset((page - 1) * page_size).limit(page_size)
    )).all()

    items = []
    for order, customer_name, invoice in rows:
        billed = await billed_amounts(db, order)
        gst = invoice.with_gst if invoice else invoice_with_gst(order)
        items.append({
            "id": order.id,
            "order_number": order.order_number,
            "invoice_id": invoice.id if invoice else None,
            "invoice_number": invoice.invoice_number if invoice else None,
            "invoice_date": invoice.invoice_date.isoformat() if invoice else None,
            "customer_id": order.customer_id,
            "customer_name": customer_name or order.party_name,
            "order_date": order.order_date.isoformat() if order.order_date else None,
            "received_date": order.received_date.isoformat() if order.received_date else None,
            "deliver_by_date": order.deliver_by_date.isoformat() if order.deliver_by_date else None,
            "po_number": order.po_number,
            "ordered_qty": billed.ordered_qty,
            "billed_qty": billed.qty,
            "billed_from_ready_sheet": billed.from_ready_sheet,
            "with_gst": gst,
            "billing_options": list(order.billing_options or []),
            "subtotal": float(invoice.subtotal) if invoice else billed.subtotal,
            "tax_rate": float(invoice.tax_rate) if invoice else (float(order.tax_rate) if gst else 0.0),
            "tax_amount": float(invoice.tax_amount) if invoice else billed.tax_amount,
            "total": float(invoice.total) if invoice else billed.total,
            "status": order.status,
            "notes": order.notes,
        })
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.get("/invoices/{order_id}/pdf")
async def download_invoice_pdf(
    order_id: int,
    with_gst: bool | None = Query(None, description="Version of a not-yet-issued bill: With GST / Without GST"),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_permission("billing.view")),
):
    """The issued invoice, or a proforma preview when none is issued."""
    order = await _sale_order(db, order_id)
    return _pdf(*await billing_service.order_invoice_pdf(db, order, with_gst))


@router.get("/invoices/{order_id}/prefill")
async def get_invoice_prefill(
    order_id: int,
    with_gst: bool | None = Query(None, description="Prefill the With GST / Without GST version"),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_permission("billing.view")),
):
    """Editor data: the frozen copy once issued, otherwise a draft from the order."""
    order = await _sale_order(db, order_id)
    invoice = await billing_service.issued_invoice(db, order.id)
    if invoice is not None:
        return {**billing_service.invoice_document(invoice), "billing_options": list(order.billing_options or []),
                "invoice": billing_service.invoice_out(invoice)}
    return {**await billing_service.draft_from_order(db, order, with_gst), "invoice": None}


@router.post("/invoices/{order_id}/issue", status_code=201)
async def issue_invoice(
    order_id: int,
    data: IssueInvoiceRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_permission("billing.manage")),
):
    """Number and freeze the invoice. Later order edits do not change it."""
    invoice = await billing_service.issue_invoice(
        db, Actor.from_request(user, request), order_id, data.data, data.with_gst,
    )
    await db.commit()
    return billing_service.invoice_out(invoice)


@router.get("/issued")
async def list_issued_invoices(
    order_id: int = Query(None),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_permission("billing.view")),
):
    """Every invoice issued (including cancelled ones) for an order."""
    stmt = select(Invoice).order_by(Invoice.created_at.desc())
    if order_id:
        stmt = stmt.where(Invoice.order_id == order_id)
    return [billing_service.invoice_out(i) for i in (await db.scalars(stmt.limit(200))).all()]


@router.get("/issued/{invoice_id}/pdf")
async def issued_invoice_pdf(
    invoice_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_permission("billing.view")),
):
    invoice = await billing_service.get_invoice(db, invoice_id)
    return _pdf(generate_invoice_pdf(billing_service.invoice_document(invoice)), invoice.invoice_number)


@router.post("/issued/{invoice_id}/cancel")
async def cancel_invoice(
    invoice_id: int,
    data: CancelInvoiceRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_permission("records.cancel", "billing.manage")),
):
    """Cancel an issued invoice. Its number stays used; re-issuing gives a new one."""
    invoice = await billing_service.cancel_invoice(db, Actor.from_request(user, request), invoice_id, data.reason)
    await db.commit()
    return billing_service.invoice_out(invoice)


@router.post("/invoices/generate-pdf")
async def preview_invoice_pdf(
    data: InvoiceData,
    user: User = Depends(require_permission("billing.view")),
):
    """Preview the editor's invoice. Nothing is saved, so it is always marked proforma."""
    doc = {**data.model_dump(), "proforma": True}
    return _pdf(generate_invoice_pdf(doc), "Proforma-" + (doc["meta"].get("order_number") or "draft"))
