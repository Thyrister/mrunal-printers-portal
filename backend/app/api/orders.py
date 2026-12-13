import math

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_permission
from app.core.errors import DomainError, NotFound, PermissionDenied
from app.domain import permissions
from app.database import get_db
from app.models.order import Order, OrderStatus, OrderType
from app.models.user import User
from app.schemas.order import OrderCreate, OrderUpdate, PurchasePaymentCreate
from app.services import billing as billing_service
from app.services import orders as order_service
from app.services.audit import Actor
from app.services.orders import order_out
from app.services.purchase_order_pdf import generate_purchase_order_pdf, purchase_order_email

router = APIRouter(prefix="/orders", tags=["Orders"])

def _money(user: User) -> bool:
    """Whether the user may see order values, prices and payments."""
    return permissions.has(user, "financials.view")


async def _get_order(db: AsyncSession, order_id: int) -> Order:
    order = (await db.execute(select(Order).where(Order.id == order_id))).scalar_one_or_none()
    if not order:
        raise NotFound("Order not found")
    return order


async def _committed(db: AsyncSession, order: Order, user: User) -> dict:
    await db.commit()
    await db.refresh(order)
    return order_out(order, show_money=_money(user))


@router.get("", response_model=dict)
async def list_orders(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=500),
    order_type: str | None = Query(None),
    status: str | None = Query(None),
    customer_id: int | None = Query(None),
    search: str = Query("", max_length=100),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_permission("orders.view")),
):
    query = select(Order)
    count_query = select(func.count(Order.id))
    for column, value in ((Order.order_type, order_type), (Order.status, status), (Order.customer_id, customer_id)):
        if value:
            query = query.where(column == value)
            count_query = count_query.where(column == value)

    if not status:
        # Enquiries have their own list; they are not orders until converted.
        query = query.where(Order.status != OrderStatus.ENQUIRY)
        count_query = count_query.where(Order.status != OrderStatus.ENQUIRY)

    total = (await db.execute(count_query)).scalar() or 0
    # Oldest registration first.
    results = await db.execute(
        query.order_by(Order.order_date.asc(), Order.id.asc()).offset((page - 1) * page_size).limit(page_size)
    )
    return {
        "items": [order_out(o, show_money=_money(user)) for o in results.scalars().unique().all()],
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": math.ceil(total / page_size) if total else 0,
    }


@router.get("/{order_id}")
async def get_order(order_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    order = await _get_order(db, order_id)
    # Someone without order access may still open the order behind a job card they can work on.
    if not permissions.has(user, "orders.view") and not (
        order.job_number is not None and permissions.can_view_job(user, order)
    ):
        raise PermissionDenied("You do not have permission to view this order")
    return order_out(order, show_money=_money(user))


@router.post("", status_code=201)
async def create_order(
    data: OrderCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_permission("orders.manage")),
):
    order = await order_service.create_order(db, Actor.from_request(user, request), data)
    return await _committed(db, order, user)


@router.put("/{order_id}")
async def update_order(
    order_id: int,
    data: OrderUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_permission("orders.manage")),
):
    order = await order_service.update_order(db, Actor.from_request(user, request), order_id, data)
    return await _committed(db, order, user)


@router.post("/{order_id}/convert")
async def convert_enquiry(order_id: int, request: Request, db: AsyncSession = Depends(get_db), user: User = Depends(require_permission("orders.manage"))):
    order = await order_service.convert_enquiry(db, Actor.from_request(user, request), order_id)
    return await _committed(db, order, user)


@router.post("/{order_id}/confirm")
async def confirm_order(order_id: int, request: Request, db: AsyncSession = Depends(get_db), user: User = Depends(require_permission("orders.manage"))):
    order = await order_service.confirm_order(db, Actor.from_request(user, request), order_id)
    return await _committed(db, order, user)


@router.post("/{order_id}/receive")
async def receive_purchase_order(order_id: int, request: Request, db: AsyncSession = Depends(get_db), user: User = Depends(require_permission("orders.manage"))):
    order = await order_service.receive_purchase_order(db, Actor.from_request(user, request), order_id)
    return await _committed(db, order, user)


@router.post("/{order_id}/complete")
async def complete_order(order_id: int, request: Request, db: AsyncSession = Depends(get_db), user: User = Depends(require_permission("orders.manage"))):
    order = await order_service.complete_order(db, Actor.from_request(user, request), order_id)
    return await _committed(db, order, user)


@router.post("/{order_id}/cancel")
async def cancel_order(
    order_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_permission("records.cancel")),
):
    order = await order_service.cancel_order(db, Actor.from_request(user, request), order_id)
    return await _committed(db, order, user)


@router.post("/{order_id}/share")
async def get_or_mint_share_token(
    order_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_permission("orders.manage")),
):
    order = await order_service.mint_share_token(db, order_id)
    await db.commit()
    return {"share_token": order.share_token, "order_number": order.order_number}


@router.get("/{order_id}/invoice")
async def download_invoice(
    order_id: int,
    with_gst: bool | None = Query(None, description="Force the With GST / Without GST version of the bill"),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_permission("billing.view")),
):
    order = await _get_order(db, order_id)
    if order.order_type != OrderType.SALE:
        raise DomainError("Invoices are for sales orders only")
    content, number = await billing_service.order_invoice_pdf(db, order, with_gst)
    return Response(
        content=content,
        media_type="application/pdf",
        headers={"Content-Disposition": f"inline; filename=Invoice_{number.replace('/', '-')}.pdf"},
    )


@router.post("/{order_id}/payments", status_code=201)
async def record_payment(
    order_id: int,
    data: PurchasePaymentCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_permission("financials.manage")),
):
    order = await order_service.record_payment(db, Actor.from_request(user, request), order_id, data)
    return await _committed(db, order, user)


@router.delete("/{order_id}/payments/{payment_id}")
async def delete_payment(
    order_id: int,
    payment_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_permission("records.cancel", "financials.manage")),
):
    order = await order_service.delete_payment(db, Actor.from_request(user, request), order_id, payment_id)
    return await _committed(db, order, user)


async def _get_purchase_order(db: AsyncSession, order_id: int) -> Order:
    order = await _get_order(db, order_id)
    if order.order_type != OrderType.PURCHASE:
        raise DomainError("This is only available for purchase orders")
    return order


@router.get("/{order_id}/purchase-order-pdf")
async def purchase_order_pdf(order_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(require_permission("orders.view"))):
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
async def purchase_order_email_draft(order_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(require_permission("orders.view"))):
    """Draft email to the supplier with the purchase order details."""
    order = await _get_purchase_order(db, order_id)
    return purchase_order_email(order, order.supplier)
