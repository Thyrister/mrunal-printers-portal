"""Quantity a sales order is billed for.

Once Final Cutting on the unified order row has produced a Ready Sheet count,
the customer is billed for those cards. Until then the ordered quantity is used.
"""
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.order import JobStatus, Order


@dataclass
class BilledAmounts:
    qty: int | None
    ordered_qty: int | None
    from_ready_sheet: bool
    subtotal: float
    tax_amount: float
    total: float


def invoice_with_gst(order: Order, override: bool | None = None) -> bool:
    """Whether the bill for this order is a With GST bill.

    `override` forces one version (used when both Billing options are ticked).
    Otherwise With GST wins when ticked on the order; orders from before the
    Billing choice existed fall back to whether they carry a tax rate."""
    if override is not None:
        return override
    options = order.billing_options or []
    if "with_gst" in options:
        return True
    if "without_gst" in options:
        return False
    return float(order.tax_rate or 0) > 0


async def ready_sheet_qty(_db: AsyncSession, order: Order) -> int | None:
    if (
        order.job_number is not None
        and order.job_status != JobStatus.CANCELLED
        and (order.ready_qty or 0) > 0
    ):
        return int(order.ready_qty)
    return None


async def billed_amounts(db: AsyncSession, order: Order, with_gst: bool | None = None) -> BilledAmounts:
    gst = invoice_with_gst(order, with_gst)
    tax_rate = float(order.tax_rate or 0) if gst else 0.0
    ready = await ready_sheet_qty(db, order) if order.qty and order.rate else None
    if ready is None:
        subtotal = float(order.subtotal)
        tax_amount = round(subtotal * tax_rate / 100, 2) if tax_rate else 0.0
        return BilledAmounts(
            qty=order.qty,
            ordered_qty=order.qty,
            from_ready_sheet=False,
            subtotal=subtotal,
            tax_amount=tax_amount,
            total=round(subtotal + tax_amount, 2),
        )
    items_subtotal = sum(float(i.line_total) for i in order.items)
    subtotal = round(ready * float(order.rate) + items_subtotal, 2)
    tax_amount = round(subtotal * tax_rate / 100, 2)
    return BilledAmounts(
        qty=ready,
        ordered_qty=order.qty,
        from_ready_sheet=True,
        subtotal=subtotal,
        tax_amount=tax_amount,
        total=round(subtotal + tax_amount, 2),
    )
