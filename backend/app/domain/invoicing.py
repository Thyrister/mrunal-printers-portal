"""Invoice numbering and totals (Indian financial year: April to March)."""
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from app.domain.pricing import money

INVOICE_PREFIX = "MP"
LEGACY_CUTOFF_SETTING = "legacy_invoice_max_order_number"


def financial_year(d: date) -> str:
    """'2026-27' for any date from 1 April 2026 to 31 March 2027."""
    start = d.year if d.month >= 4 else d.year - 1
    return f"{start}-{str(start + 1)[-2:]}"


def invoice_number(fy: str, seq: int) -> str:
    return f"{INVOICE_PREFIX}/{fy}/{seq:04d}"


def legacy_invoice_number(order_number: int) -> str:
    """The number bills carried before invoices were stored."""
    return f"MP-INV-{order_number:04d}"


@dataclass(frozen=True)
class InvoiceTotals:
    subtotal: Decimal
    tax_rate: Decimal
    tax_amount: Decimal
    total: Decimal


def line_amount(qty: object, rate: object) -> Decimal:
    return money(Decimal(str(qty)) * Decimal(str(rate)))


def invoice_totals(lines: Iterable[tuple[object, object]], tax_rate: object, with_gst: bool) -> InvoiceTotals:
    subtotal = money(sum((line_amount(q, r) for q, r in lines), Decimal(0)))
    rate = Decimal(str(tax_rate or 0)) if with_gst else Decimal(0)
    tax = money(subtotal * rate / 100)
    return InvoiceTotals(subtotal, rate, tax, subtotal + tax)
