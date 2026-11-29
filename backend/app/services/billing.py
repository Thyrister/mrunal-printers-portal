"""Invoices: drafting from an order, issuing (numbered and frozen), cancelling.

Services flush only; the router commits once per request.
"""
from datetime import date, datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import exists, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Conflict, DomainError, NotFound
from app.domain.invoicing import (
    LEGACY_CUTOFF_SETTING,
    financial_year,
    invoice_number,
    invoice_totals,
    legacy_invoice_number,
    line_amount,
)
from app.models.customer import Customer
from app.models.invoice import Invoice, InvoiceCounter, InvoiceLine, InvoiceStatus
from app.models.order import Order, OrderStatus, OrderType
from app.models.settings import Setting
from app.schemas.invoice import InvoiceData
from app.services.audit import Actor, log_audit
from app.services.billing_qty import billed_amounts, invoice_with_gst
from app.services.invoice_pdf import COMPANY, generate_invoice_pdf, sale_line_description
from app.services.locking import lock_order

BUSINESS_TZ = ZoneInfo("Asia/Kolkata")
INVOICEABLE = (OrderStatus.CONFIRMED.value, OrderStatus.COMPLETED.value)
DATE_FMT = "%d/%m/%Y"


def _fmt_date(value: datetime | date | None) -> str:
    return value.strftime(DATE_FMT) if value else ""


def _parse_date(text: str | None) -> date | None:
    try:
        return datetime.strptime((text or "").strip(), DATE_FMT).date()
    except ValueError:
        return None


def today() -> date:
    return datetime.now(BUSINESS_TZ).date()


async def issued_invoice(db: AsyncSession, order_id: int) -> Invoice | None:
    return await db.scalar(
        select(Invoice).where(Invoice.order_id == order_id, Invoice.status == InvoiceStatus.ISSUED.value)
    )


async def _legacy_cutoff(db: AsyncSession) -> int | None:
    value = await db.scalar(select(Setting.value).where(Setting.key == LEGACY_CUTOFF_SETTING))
    return int(value["order_number"]) if value and value.get("order_number") is not None else None


async def keeps_legacy_number(db: AsyncSession, order: Order) -> bool:
    """Orders from before stored invoices keep their old number, the first time only."""
    cutoff = await _legacy_cutoff(db)
    if cutoff is None or order.order_number > cutoff:
        return False
    return not await db.scalar(select(exists().where(Invoice.order_id == order.id)))


async def draft_from_order(db: AsyncSession, order: Order, with_gst: bool | None = None) -> dict[str, Any]:
    """The invoice the order would produce now, in the editor's shape."""
    customer = await db.get(Customer, order.customer_id) if order.customer_id else None
    gst = invoice_with_gst(order, with_gst)
    items: list[dict[str, Any]] = []
    if order.qty and order.rate:
        billed = await billed_amounts(db, order, gst)
        items.append({"description": "\n".join(sale_line_description(order)), "hsn": "4901",
                      "qty": int(billed.qty), "rate": float(order.rate)})
    for item in order.items:
        items.append({"description": item.product_name + (f" — {item.description}" if item.description else ""),
                      "hsn": "4901", "qty": float(item.quantity), "rate": float(item.unit_price)})

    address = ", ".join(v for v in (getattr(customer, f, None) for f in ("address", "city", "state", "zip_code")) if v)
    state = (getattr(customer, "state", "") or "") if customer else ""
    legacy = await keeps_legacy_number(db, order)
    number = legacy_invoice_number(order.order_number) if legacy else ""
    # Bills printed before invoices were stored were dated with the order date.
    invoice_date = order.order_date.astimezone(BUSINESS_TZ).date() if legacy and order.order_date else today()
    return {
        "with_gst": gst,
        "billing_options": list(order.billing_options or []),
        "seller": {k: COMPANY[k] for k in ("name", "address", "phone", "gstin", "udyam", "state", "state_code", "email")},
        "buyer": {
            "name": customer.name if customer else (order.party_name or ""),
            "address": address,
            "phone": (customer.phone or "") if customer else "",
            "email": (customer.email or "") if customer else "",
            "gstin": (customer.gst_number or "") if customer else "",
            "state": state,
            "state_code": "27" if state.lower().startswith("maharashtra") else "",
        },
        "meta": {
            "invoice_number": number,
            "invoice_date": _fmt_date(invoice_date),
            "po_number": order.po_number or "",
            "received_date": _fmt_date(order.received_date),
            "deliver_by_date": _fmt_date(order.deliver_by_date),
            "order_number": str(order.order_number),
        },
        "items": items,
        "tax_rate": float(order.tax_rate) if (order.tax_rate and gst) else 0,
        "notes": order.notes or "",
    }


async def _next_number(db: AsyncSession, fy: str) -> tuple[str, int]:
    seq = await db.scalar(
        pg_insert(InvoiceCounter)
        .values(financial_year=fy, last_sequence=1)
        .on_conflict_do_update(
            index_elements=[InvoiceCounter.financial_year],
            set_={"last_sequence": InvoiceCounter.last_sequence + 1},
        )
        .returning(InvoiceCounter.last_sequence)
    )
    return invoice_number(fy, seq), seq


async def issue_invoice(
    db: AsyncSession, actor: Actor, order_id: int, data: InvoiceData | None, with_gst: bool | None = None,
) -> Invoice:
    order = await lock_order(db, order_id)
    if order.order_type != OrderType.SALE:
        raise DomainError("Invoices are issued for sales orders only")
    if order.status not in INVOICEABLE:
        raise DomainError("Confirm the order before issuing its invoice")
    current = await issued_invoice(db, order.id)
    if current is not None:
        raise Conflict(f"Invoice {current.invoice_number} is already issued for this order",
                       invoice_id=current.id, invoice_number=current.invoice_number)

    doc = data.model_dump() if data else await draft_from_order(db, order, with_gst)
    if not doc["items"]:
        raise DomainError("The invoice has no lines to bill")
    invoice_date = _parse_date(doc["meta"].get("invoice_date")) or today()
    fy = financial_year(invoice_date)
    if await keeps_legacy_number(db, order):
        number, seq = legacy_invoice_number(order.order_number), None
    else:
        number, seq = await _next_number(db, fy)

    with_gst_final = bool(doc["with_gst"])
    totals = invoice_totals(((i["qty"], i["rate"]) for i in doc["items"]), doc["tax_rate"], with_gst_final)
    meta = {**doc["meta"], "invoice_number": number, "invoice_date": _fmt_date(invoice_date),
            "order_number": str(order.order_number)}
    invoice = Invoice(
        invoice_number=number,
        financial_year=fy,
        sequence=seq,
        order_id=order.id,
        invoice_date=invoice_date,
        with_gst=with_gst_final,
        seller=doc["seller"],
        buyer=doc["buyer"],
        meta=meta,
        subtotal=totals.subtotal,
        tax_rate=totals.tax_rate,
        tax_amount=totals.tax_amount,
        total=totals.total,
        notes=doc.get("notes") or None,
        status=InvoiceStatus.ISSUED.value,
        created_by=actor.user.id,
        lines=[
            InvoiceLine(position=i, description=it["description"], hsn=it.get("hsn") or None,
                        qty=it["qty"], rate=it["rate"], amount=line_amount(it["qty"], it["rate"]))
            for i, it in enumerate(doc["items"], start=1)
        ],
    )
    db.add(invoice)
    await db.flush()
    await log_audit(
        db, "invoices", invoice.id, "CREATE", actor=actor, entity_name=f"Invoice {number}",
        new_values={"order_number": order.order_number, "total": str(totals.total), "with_gst": with_gst_final},
        description=f"Issued invoice {number} for Order #{order.order_number} (Rs.{totals.total:,.2f})",
    )
    return invoice


async def get_invoice(db: AsyncSession, invoice_id: int, *, lock: bool = False) -> Invoice:
    stmt = select(Invoice).where(Invoice.id == invoice_id)
    if lock:
        stmt = stmt.with_for_update()
    invoice = await db.scalar(stmt)
    if invoice is None:
        raise NotFound("Invoice not found")
    return invoice


async def cancel_invoice(db: AsyncSession, actor: Actor, invoice_id: int, reason: str) -> Invoice:
    invoice = await get_invoice(db, invoice_id, lock=True)
    if invoice.status != InvoiceStatus.ISSUED.value:
        raise DomainError(f"Invoice {invoice.invoice_number} is already cancelled")
    invoice.status = InvoiceStatus.CANCELLED.value
    invoice.cancelled_by = actor.user.id
    invoice.cancelled_at = datetime.now(timezone.utc)
    invoice.cancel_reason = reason
    await log_audit(
        db, "invoices", invoice.id, "UPDATE", actor=actor, entity_name=f"Invoice {invoice.invoice_number}",
        old_values={"status": "issued"}, new_values={"status": "cancelled", "reason": reason},
        description=f"Cancelled invoice {invoice.invoice_number}: {reason}",
    )
    return invoice


def invoice_document(invoice: Invoice) -> dict[str, Any]:
    return {
        "seller": invoice.seller,
        "buyer": invoice.buyer,
        "meta": invoice.meta,
        "items": [{"description": ln.description, "hsn": ln.hsn or "", "qty": float(ln.qty), "rate": float(ln.rate)}
                  for ln in invoice.lines],
        "tax_rate": float(invoice.tax_rate),
        "with_gst": invoice.with_gst,
        "notes": invoice.notes or "",
        "cancelled": invoice.status == InvoiceStatus.CANCELLED.value,
    }


def invoice_out(invoice: Invoice) -> dict[str, Any]:
    return {
        "id": invoice.id,
        "invoice_number": invoice.invoice_number,
        "financial_year": invoice.financial_year,
        "order_id": invoice.order_id,
        "invoice_date": invoice.invoice_date.isoformat(),
        "with_gst": invoice.with_gst,
        "subtotal": float(invoice.subtotal),
        "tax_rate": float(invoice.tax_rate),
        "tax_amount": float(invoice.tax_amount),
        "total": float(invoice.total),
        "status": invoice.status,
        "cancel_reason": invoice.cancel_reason,
        "created_at": invoice.created_at,
    }


async def order_invoice_pdf(db: AsyncSession, order: Order, with_gst: bool | None = None) -> tuple[bytes, str]:
    """The issued invoice for the order, or a proforma draft when none is issued yet."""
    invoice = await issued_invoice(db, order.id)
    if invoice is not None:
        return generate_invoice_pdf(invoice_document(invoice)), invoice.invoice_number
    draft = {**await draft_from_order(db, order, with_gst), "proforma": True}
    draft["meta"]["invoice_number"] = draft["meta"]["invoice_number"] or "Not issued"
    return generate_invoice_pdf(draft), f"Proforma-{order.order_number:04d}"
