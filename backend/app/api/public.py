"""Public (un-authenticated) endpoints for customer order tracking via share token."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.customer import Customer
from app.domain.production import active_sections
from app.models.order import Order, OrderStatus

router = APIRouter(prefix="/public", tags=["Public Tracking"])


@router.get("/track/{token}")
async def public_track(token: str, db: AsyncSession = Depends(get_db)):
    """Return a sanitized order + pipeline view from the single `orders` entry."""
    if not token or len(token) < 10:
        raise HTTPException(status_code=404, detail="Invalid tracking link")

    result = await db.execute(select(Order).where(Order.share_token == token))
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Tracking link not found")

    customer_name = None
    if order.customer_id:
        cust = (await db.execute(select(Customer).where(Customer.id == order.customer_id))).scalar_one_or_none()
        if cust:
            customer_name = cust.name

    has_job = order.job_number is not None

    pipeline: list[dict] = [
        {
            "key": "placed",
            "label": "Order Received",
            "status": "completed",
        }
    ]

    if order.status == OrderStatus.CANCELLED:
        pipeline.append({"key": "cancelled", "label": "Order Cancelled", "status": "cancelled"})
        return {
            "order_number": order.order_number,
            "customer_name": customer_name,
            "status": order.status,
            "deliver_by_date": order.deliver_by_date.isoformat() if order.deliver_by_date else None,
            "job_name": order.job_name,
            "pipeline": pipeline,
        }

    pipeline.append({
        "key": "confirmed",
        "label": "Order Confirmed",
        "status": "completed" if order.status in (OrderStatus.CONFIRMED, OrderStatus.COMPLETED) else "pending",
    })

    if has_job:
        active = active_sections(order)
        any_started = any(getattr(order, f"{s}_status", "pending") != "pending" for s in active)
        pipeline.append({
            "key": "cutting",
            "label": "Cutting",
            "status": "completed" if any_started else "in_progress",
        })

        labels = {
            "printing": "Printing",
            "uv": "UV / Drip",
            "lamination": "Lamination",
            "aqua": "Aqua",
            "punching": "Punching",
            "pasting": "Pasting",
            "slitting": "Slitting",
            "coating": "Coating",
            "final_cutting": "Final Cutting",
            "packing": "Type of Packing",
            "transport": "Transport / Dispatch",
        }
        for sec in active:
            pipeline.append({
                "key": sec,
                "label": labels.get(sec, sec.title()),
                "status": getattr(order, f"{sec}_status", "pending"),
            })

    pipeline.append({
        "key": "delivered",
        "label": "Delivered",
        "status": "completed" if (order.status == OrderStatus.COMPLETED or order.job_status == "delivered") else "pending",
    })

    return {
        "order_number": order.order_number,
        "customer_name": customer_name,
        "status": order.status,
        "deliver_by_date": order.deliver_by_date.isoformat() if order.deliver_by_date else None,
        "job_name": order.job_name,
        "pipeline": pipeline,
    }
