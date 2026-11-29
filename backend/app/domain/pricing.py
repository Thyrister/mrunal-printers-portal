"""Order quantities and totals, computed with Decimal so paise never drift."""
import math
from collections.abc import Iterable
from decimal import ROUND_HALF_UP, Decimal
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.models.order import Order

PAISE = Decimal("0.01")
NONE_VALUE = "none"


def money(value: object) -> Decimal:
    return Decimal(str(value or 0)).quantize(PAISE, rounding=ROUND_HALF_UP)


def sheets_for(qty: int | None, ups: int | None) -> int | None:
    """Sheets needed to print ``qty`` pieces at ``ups`` per sheet."""
    if (qty or 0) > 0 and (ups or 0) > 0:
        return math.ceil(qty / ups)
    return None


def coating_type_from_hsl(hsl_coating: list[str] | None) -> str | None:
    real = [x for x in (hsl_coating or []) if x and x != NONE_VALUE]
    return ", ".join(real)[:100] if real else None


def _apply_tax(order: "Order", subtotal: Decimal) -> None:
    order.subtotal = subtotal
    order.tax_amount = money(subtotal * Decimal(str(order.tax_rate or 0)) / 100)
    order.total = money(subtotal + order.tax_amount)


def apply_sale_totals(order: "Order") -> None:
    """Sales order: sheet quantity from qty/ups and subtotal = rate x qty."""
    sheets = sheets_for(order.qty, order.ups)
    if sheets is not None:
        order.sheet_quantity = sheets
    _apply_tax(order, money(Decimal(str(order.rate or 0)) * int(order.qty or 0)))


def apply_purchase_totals(order: "Order", line_totals: Iterable[object]) -> None:
    _apply_tax(order, money(sum((Decimal(str(t)) for t in line_totals), Decimal(0))))
