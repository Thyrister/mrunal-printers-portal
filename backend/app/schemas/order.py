from datetime import date, datetime
from typing import Any, Literal
from pydantic import BaseModel, Field, field_validator

# Tick-box options on a sales order. Copied onto the print job when it is created.
SURFACE_FINISHING_OPTIONS = ("uv_drip", "lamination", "aqua", "ogr")

# "None of the above" in the tick-box groups is stored as ["none"], on its own.
# In the Printing field it is stored as this text.
NONE_VALUE = "none"
NONE_PRINTING = "None of the above"


# A job gets one of these, never two. OGR (Food Grade) can go with any of them.
_EXCLUSIVE_FINISHES = ("uv_drip", "lamination", "aqua")


def _check_none_alone(values: list[str]) -> None:
    if NONE_VALUE in values and len(values) > 1:
        raise ValueError("\"None of the above\" cannot be combined with other options")


def _check_finishes(values: list[str]) -> list[str]:
    unknown = [v for v in values if v not in SURFACE_FINISHING_OPTIONS and v != NONE_VALUE]
    if unknown:
        raise ValueError(f"Unknown surface finishing option: {', '.join(unknown)}")
    values = list(dict.fromkeys(values))
    _check_none_alone(values)
    if sum(1 for v in values if v in _EXCLUSIVE_FINISHES) > 1:
        raise ValueError("Choose only one of UV/Drip, Lamination or Aqua")
    return values


def _check_choices(values: list[str]) -> list[str]:
    """Options managed in Settings, so any non-empty label is accepted."""
    cleaned: list[str] = []
    for raw in values:
        text = str(raw).strip()
        if not text or len(text) > 100:
            raise ValueError("Each option must be between 1 and 100 characters")
        cleaned.append(text)
    cleaned = list(dict.fromkeys(cleaned))
    _check_none_alone(cleaned)
    return cleaned


def _check_single(values: list[str], label: str) -> list[str]:
    """A choice where exactly one option may be picked (or "None of the above")."""
    if len(values) > 1:
        raise ValueError(f"Select only one option for {label}")
    return values


# Billing choices on a sales order. "with_gst" bills at the GST percentage
# entered on the order and prints the bank details; "without_gst" bills the
# plain amount.
BILLING_OPTIONS = ("with_gst", "without_gst")


def _check_billing(values: list[str]) -> list[str]:
    unknown = [v for v in values if v not in BILLING_OPTIONS]
    if unknown:
        raise ValueError(f"Unknown billing option: {', '.join(unknown)}")
    return list(dict.fromkeys(values))


def billing_error(billing_options: list[str] | None, gst_rate: float | None) -> str | None:
    """Why a sales order's billing choice is incomplete, or None when it is fine."""
    options = billing_options or []
    if not options:
        return "Select a Billing option: With GST or Without GST."
    if "with_gst" in options and not (gst_rate and gst_rate > 0):
        return "Enter the GST percentage for With GST billing."
    return None


def purchase_billing_error(billing_options: list[str] | None, gst_rate: float | None) -> str | None:
    """A purchase order is either With GST or Without GST, never both."""
    if len(billing_options or []) > 1:
        return "Select either With GST or Without GST for the purchase order."
    return billing_error(billing_options, gst_rate)


def missing_sale_choices(
    printing: str | None,
    surface_finishing: list[str] | None,
    punching: list[str] | None,
    pasting: list[str] | None,
    applicable: tuple[str, ...] = ("surface_finishing", "punching", "pasting"),
    slitting: list[str] | None = None,
) -> list[str]:
    """Names of the choices a sales order still has to make. Each one needs a
    real selection or "None of the above". Choices that do not apply to the job
    (see ``order_choice_fields``) are not asked for."""
    missing: list[str] = []
    if not (printing or "").strip():
        missing.append("Printing")
    for field, label, values in (
        ("surface_finishing", "Surface and Finishing", surface_finishing),
        ("punching", "Punching", punching),
        ("pasting", "Pasting", pasting),
        ("slitting", "Slitting", slitting),
    ):
        if field in applicable and not values:
            missing.append(label)
    return missing


def has_printing(printing: str | None) -> bool:
    """True when the order actually prints (something other than None of the above)."""
    text = (printing or "").strip()
    return bool(text) and text.lower() != NONE_PRINTING.lower()


class OrderItemCreate(BaseModel):
    # The line's unit is always the material's own stock unit, so it isn't accepted here.
    material_id: int
    description: str | None = Field(default=None, max_length=500)
    quantity: float = Field(..., gt=0)
    unit_price: float = Field(..., ge=0)


class PurchasePaymentCreate(BaseModel):
    amount: float = Field(..., gt=0)
    paid_on: date
    method: Literal["cash", "upi", "bank_transfer", "cheque", "other"] | None = None
    reference: str | None = Field(default=None, max_length=100)
    notes: str | None = Field(default=None, max_length=1000)


class OrderItemOut(BaseModel):
    id: int
    material_id: int | None = None
    product_name: str
    description: str | None = None
    unit: str | None = None
    quantity: float
    unit_price: float
    line_total: float

    class Config:
        from_attributes = True


class OrderCreate(BaseModel):
    order_type: str = Field(..., max_length=20)
    customer_id: int | None = None
    supplier_id: int | None = None
    order_date: datetime
    received_date: datetime | None = None
    deliver_by_date: datetime | None = None
    po_number: str | None = Field(default=None, max_length=100)
    job_name: str | None = Field(default=None, max_length=255)
    job_description: str | None = Field(default=None, max_length=100)
    job_size: str | None = Field(default=None, max_length=100)
    printing: str | None = Field(default=None, max_length=50)
    printing_front: int | None = Field(default=None, ge=0, le=99)
    printing_back: int | None = Field(default=None, ge=0, le=99)
    surface_finishing: list[str] = []
    punching: list[str] = []
    pasting: list[str] = []
    slitting: list[str] = []
    hsl_coating: list[str] = []
    billing_options: list[str] = []
    paper_type: str | None = Field(default=None, max_length=100)
    gsm: int | None = Field(default=None, ge=0)
    ups: int | None = Field(default=None, ge=0)
    qty: int | None = Field(default=None, ge=0)
    sheet_quantity: int | None = Field(default=None, ge=0)
    rate: float | None = Field(default=None, ge=0)
    tax_rate: float = Field(default=0, ge=0, le=100)
    notes: str | None = Field(default=None, max_length=2000)
    assigned_to: int | None = None
    items: list[OrderItemCreate] = []
    # A sales enquiry: saved as an enquiry, to be converted to an order later.
    enquiry: bool = False

    @field_validator("surface_finishing")
    @classmethod
    def finishes_known(cls, values: list[str]) -> list[str]:
        return _check_finishes(values)

    @field_validator("punching", "pasting", "slitting", "hsl_coating")
    @classmethod
    def choices_known(cls, values: list[str]) -> list[str]:
        return _check_choices(values)

    @field_validator("pasting")
    @classmethod
    def pasting_single(cls, values: list[str]) -> list[str]:
        return _check_single(values, "Pasting")

    @field_validator("billing_options")
    @classmethod
    def billing_known(cls, values: list[str]) -> list[str]:
        return _check_billing(values)


class OrderUpdate(BaseModel):
    order_date: datetime | None = None
    received_date: datetime | None = None
    deliver_by_date: datetime | None = None
    customer_id: int | None = None
    supplier_id: int | None = None
    po_number: str | None = Field(default=None, max_length=100)
    job_name: str | None = Field(default=None, max_length=255)
    job_description: str | None = Field(default=None, max_length=100)
    job_size: str | None = Field(default=None, max_length=100)
    printing: str | None = Field(default=None, max_length=50)
    printing_front: int | None = Field(default=None, ge=0, le=99)
    printing_back: int | None = Field(default=None, ge=0, le=99)
    surface_finishing: list[str] | None = None
    punching: list[str] | None = None
    pasting: list[str] | None = None
    slitting: list[str] | None = None
    hsl_coating: list[str] | None = None
    billing_options: list[str] | None = None
    paper_type: str | None = Field(default=None, max_length=100)
    gsm: int | None = Field(default=None, ge=0)
    ups: int | None = Field(default=None, ge=0)
    qty: int | None = Field(default=None, ge=0)
    sheet_quantity: int | None = Field(default=None, ge=0)
    rate: float | None = Field(default=None, ge=0)
    tax_rate: float | None = Field(default=None, ge=0, le=100)
    notes: str | None = Field(default=None, max_length=2000)
    assigned_to: int | None = None
    items: list[OrderItemCreate] | None = None
    # Values the client loaded before editing; enables the three-way merge in services.merge.
    base: dict[str, Any] | None = None

    @field_validator("surface_finishing")
    @classmethod
    def finishes_known(cls, values: list[str] | None) -> list[str] | None:
        return None if values is None else _check_finishes(values)

    @field_validator("punching", "pasting", "slitting", "hsl_coating")
    @classmethod
    def choices_known(cls, values: list[str] | None) -> list[str] | None:
        return None if values is None else _check_choices(values)

    @field_validator("pasting")
    @classmethod
    def pasting_single(cls, values: list[str] | None) -> list[str] | None:
        return None if values is None else _check_single(values, "Pasting")

    @field_validator("billing_options")
    @classmethod
    def billing_known(cls, values: list[str] | None) -> list[str] | None:
        return None if values is None else _check_billing(values)


class OrderOut(BaseModel):
    id: int
    order_number: int
    order_type: str
    customer_id: int | None = None
    supplier_id: int | None = None
    customer_name: str | None = None
    supplier_name: str | None = None
    order_date: datetime
    received_date: datetime | None = None
    deliver_by_date: datetime | None = None
    po_number: str | None = None
    job_name: str | None = None
    job_description: str | None = None
    job_size: str | None = None
    printing: str | None = None
    printing_front: int | None = None
    printing_back: int | None = None
    surface_finishing: list[str] = []
    punching: list[str] = []
    pasting: list[str] = []
    slitting: list[str] = []
    hsl_coating: list[str] = []
    billing_options: list[str] = []
    paper_type: str | None = None
    gsm: int | None = None
    ups: int | None = None
    qty: int | None = None
    sheet_quantity: int | None = None
    rate: float | None = None
    subtotal: float
    tax_rate: float
    tax_amount: float
    total: float
    status: str
    notes: str | None = None
    assigned_to: int | None = None
    assigned_to_name: str | None = None
    items: list[OrderItemOut] = []
    created_at: datetime
    print_job_id: int | None = None
    print_job_number: int | None = None
    print_job_status: str | None = None

    class Config:
        from_attributes = True
