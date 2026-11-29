import enum
from datetime import date, datetime
from sqlalchemy import Date, String, DateTime, Numeric, Integer, ForeignKey, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base


class OrderType(str, enum.Enum):
    PURCHASE = "purchase"
    SALE = "sale"


class OrderStatus(str, enum.Enum):
    DRAFT = "draft"
    CONFIRMED = "confirmed"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    PLACED = "placed"        # Purchase orders only
    RECEIVED = "received"    # Purchase orders only


class JobStatus(str, enum.Enum):
    CREATED = "created"
    IN_PRODUCTION = "in_production"
    PRINTED = "printed"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"


class SectionStatus(str, enum.Enum):
    """Per-section workflow status used across post-Cutting steps."""

    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"


PRODUCTION_SECTIONS: tuple[str, ...] = (
    "printing",
    "uv",
    "lamination",
    "aqua",
    "punching",
    "pasting",
    "coating",
    "final_cutting",
    "packing",
    "transport",
)

WASTAGE_SECTIONS: tuple[str, ...] = (
    "printing",
    "uv",
    "lamination",
    "aqua",
    "punching",
    "pasting",
    "coating",
    "final_cutting",
)

STAGE_FIELDS: dict[str, tuple[str | None, str | None, str | None]] = {
    "printing": (None, "printing_wastage", "printing_net_qty"),
    "uv": ("uv_qty", "uv_wastage", "uv_net_qty"),
    "lamination": ("lamination_qty", "lamination_wastage", "lamination_net_qty"),
    "aqua": ("aqua_qty", "aqua_wastage", "aqua_net_qty"),
    "punching": ("punching_qty", "punching_wastage", "punching_net_qty"),
    "pasting": ("pasting_qty", "pasting_wastage", "pasting_net_qty"),
    "coating": ("coating_qty", "coating_wastage", "coating_net_qty"),
    "final_cutting": (None, "final_cutting_wastage", "final_qty"),
    "packing": ("packing_qty", None, None),
}

STAGE_OUTPUT: dict[str, str] = {
    "printing": "printing_net_qty",
    "uv": "uv_net_qty",
    "lamination": "lamination_net_qty",
    "aqua": "aqua_net_qty",
    "punching": "punching_net_qty",
    "pasting": "pasting_net_qty",
    "coating": "coating_net_qty",
    "final_cutting": "ready_qty",
}

DERIVED_QTY_FIELDS: frozenset[str] = frozenset(
    f for qty, _w, net in STAGE_FIELDS.values() for f in (qty, net) if f
) | {"ready_qty"}


def active_sections(order: "Order") -> tuple[str, ...]:
    """Production sections this order's job card goes through.

    UV/Drip, Lamination and Aqua each appear only when ticked on the order;
    Pasting only when pasting options were selected. A section already started
    remains visible."""
    chosen = [v for v in (order.surface_finishing or []) if v != "none"]
    skipped: set[str] = set()
    for section, finish in (("uv", "uv_drip"), ("lamination", "lamination"), ("aqua", "aqua")):
        if finish not in chosen and (getattr(order, f"{section}_status", None) or "pending") == "pending":
            skipped.add(section)
    if not [v for v in (order.pasting or []) if v != "none"] and (order.pasting_status or "pending") == "pending":
        skipped.add("pasting")
    return tuple(s for s in PRODUCTION_SECTIONS if s not in skipped)


def finished_unit(job_description: str | None) -> str:
    """The finished unit named by the sales order's Job Description.

    Blister card → Card, Box Carton → Carton, Job Work (and anything else) → Sheet.
    Final Cutting labels its output with this."""
    text = (job_description or "").strip().lower()
    if text == "blister card":
        return "Card"
    if text == "box carton":
        return "Carton"
    return "Sheet"


def final_ready_qty_label(job_description: str | None) -> str:
    return f"Final Ready {finished_unit(job_description)} Qty"


def ready_qty_label(job_description: str | None) -> str:
    return f"Ready {finished_unit(job_description)} Qty"


def coating_needs_thinner(hsl_coating: list[str] | None) -> bool:
    """Thinner is only used for solvent based coating. Water based coating (or
    "None of the above") has no thinner. With no HSL Coating choice at all the
    section keeps its original behaviour, so Thinner stays available."""
    values = [v for v in (hsl_coating or []) if v]
    if not values:
        return True
    return any("solvent" in v.lower() for v in values if v != "none")


def allowance_trail(order: "Order", active: tuple[str, ...] | None = None) -> dict[str, dict[str, int]]:
    """How the Wastage Allowance is consumed section by section."""
    left = int(order.wastage_allowance or 0)
    trail: dict[str, dict[str, int]] = {}
    for sec in active if active is not None else active_sections(order):
        available = left
        wastage = int(getattr(order, f"{sec}_wastage", 0) or 0) if sec in WASTAGE_SECTIONS else 0
        deducted = max(0, wastage - max(available, 0))
        left = available - wastage
        trail[sec] = {"available": available, "left": left, "deducted": deducted}
    return trail


def sync_ready_qty(order: "Order") -> None:
    """Ready Sheet = Final Cutting sheets x cards per sheet (ups)."""
    sheets = order.final_qty or 0
    ups = order.ups or 0
    order.ready_qty = sheets * ups if sheets > 0 and ups > 0 else None


def recompute_production_chain(
    order: "Order",
    active: tuple[str, ...] | None = None,
    closed: set[str] | None = None,
) -> None:
    """Carry sheet quantity through active production stages on the single order row."""
    secs = active if active is not None else active_sections(order)
    sync_ready_qty(order)
    trail = allowance_trail(order, secs)
    carried = order.sheet_quantity
    for sec in secs:
        qty_f, _wastage_f, net_f = STAGE_FIELDS.get(sec, (None, None, None))
        if closed is not None:
            locked = sec in closed
        else:
            locked = (getattr(order, f"{sec}_status", None) or "pending") == "completed"
        if qty_f and not locked and carried not in (None, 0):
            setattr(order, qty_f, carried)
        qty_in = getattr(order, qty_f, None) if qty_f else carried
        if net_f and not locked and qty_in:
            setattr(order, net_f, max(0, int(qty_in) - trail[sec]["deducted"]))
        if sec == "final_cutting":
            sync_ready_qty(order)
        out_f = STAGE_OUTPUT.get(sec)
        if out_f:
            carried = getattr(order, out_f, None)


class Order(Base):
    """Single unified table backing Sales/Purchase Orders, Job Cards, and Production."""

    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    order_number: Mapped[int] = mapped_column(Integer, unique=True, nullable=False, index=True)
    order_type: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id"), nullable=True)
    supplier_id: Mapped[int | None] = mapped_column(ForeignKey("suppliers.id"), nullable=True)
    party_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    order_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    received_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deliver_by_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # ── Shared Order & Job Card Specification ──
    po_number: Mapped[str | None] = mapped_column(String(100), nullable=True)
    job_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    job_description: Mapped[str | None] = mapped_column(String(100), nullable=True)
    job_size: Mapped[str | None] = mapped_column(String(100), nullable=True)
    printing: Mapped[str | None] = mapped_column(String(100), nullable=True)
    printing_front: Mapped[int | None] = mapped_column(Integer, nullable=True)
    printing_back: Mapped[int | None] = mapped_column(Integer, nullable=True)
    surface_finishing: Mapped[list] = mapped_column(JSONB, nullable=False, default=list, server_default="[]")
    punching: Mapped[list] = mapped_column(JSONB, nullable=False, default=list, server_default="[]")
    pasting: Mapped[list] = mapped_column(JSONB, nullable=False, default=list, server_default="[]")
    hsl_coating: Mapped[list] = mapped_column(JSONB, nullable=False, default=list, server_default="[]")
    paper_type: Mapped[str | None] = mapped_column(String(100), nullable=True)
    gsm: Mapped[int | None] = mapped_column(Integer, nullable=True)
    ups: Mapped[int | None] = mapped_column(Integer, nullable=True)
    qty: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sheet_quantity: Mapped[int | None] = mapped_column(Integer, nullable=True)
    rate: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)

    # "with_gst" and/or "without_gst". Billing only: not shown on the job card.
    billing_options: Mapped[list] = mapped_column(JSONB, nullable=False, default=list, server_default="[]")

    subtotal: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False, default=0)
    tax_rate: Mapped[float] = mapped_column(Numeric(5, 2), nullable=False, default=0)
    tax_amount: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False, default=0)
    total: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default=OrderStatus.DRAFT, index=True)
    share_token: Mapped[str | None] = mapped_column(String(64), nullable=True, unique=True, index=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    assigned_to: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    # ── Job Card Header & Cutting ──
    job_number: Mapped[int | None] = mapped_column(Integer, unique=True, nullable=True, index=True)
    job_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    job_status: Mapped[str | None] = mapped_column(String(20), nullable=True, index=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    printing_size: Mapped[str | None] = mapped_column(String(100), nullable=True)
    full_size: Mapped[str | None] = mapped_column(String(100), nullable=True)
    wastage_allowance: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    ctp_plate_type: Mapped[str | None] = mapped_column(String(100), nullable=True)
    plate_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")

    # ── Production: Printing ──
    printing_net_qty: Mapped[int | None] = mapped_column(Integer, nullable=True)
    printing_wastage: Mapped[int | None] = mapped_column(Integer, nullable=True)
    ink_c: Mapped[str | None] = mapped_column(String(50), nullable=True)
    ink_m: Mapped[str | None] = mapped_column(String(50), nullable=True)
    ink_y: Mapped[str | None] = mapped_column(String(50), nullable=True)
    ink_k: Mapped[str | None] = mapped_column(String(50), nullable=True)
    ink_sp1: Mapped[str | None] = mapped_column(String(50), nullable=True)
    ink_sp2: Mapped[str | None] = mapped_column(String(50), nullable=True)
    ink_sp3: Mapped[str | None] = mapped_column(String(50), nullable=True)
    ink_sp4: Mapped[str | None] = mapped_column(String(50), nullable=True)

    # ── Production: UV / Lamination / Aqua ──
    uv_qty: Mapped[int | None] = mapped_column(Integer, nullable=True)
    uv_wastage: Mapped[int | None] = mapped_column(Integer, nullable=True)
    uv_net_qty: Mapped[int | None] = mapped_column(Integer, nullable=True)
    uv_film: Mapped[str | None] = mapped_column(String(100), nullable=True)
    uv_gum: Mapped[str | None] = mapped_column(String(100), nullable=True)
    gloss_uv: Mapped[str | None] = mapped_column(String(50), nullable=True)
    matt_uv: Mapped[str | None] = mapped_column(String(50), nullable=True)
    aqua: Mapped[str | None] = mapped_column(String(50), nullable=True)
    drip: Mapped[str | None] = mapped_column(String(50), nullable=True)

    lamination_qty: Mapped[int | None] = mapped_column(Integer, nullable=True)
    lamination_wastage: Mapped[int | None] = mapped_column(Integer, nullable=True)
    lamination_net_qty: Mapped[int | None] = mapped_column(Integer, nullable=True)

    aqua_qty: Mapped[int | None] = mapped_column(Integer, nullable=True)
    aqua_wastage: Mapped[int | None] = mapped_column(Integer, nullable=True)
    aqua_net_qty: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # ── Production: Punching & Pasting ──
    punching_qty: Mapped[int | None] = mapped_column(Integer, nullable=True)
    punching_wastage: Mapped[int | None] = mapped_column(Integer, nullable=True)
    punching_net_qty: Mapped[int | None] = mapped_column(Integer, nullable=True)

    pasting_qty: Mapped[int | None] = mapped_column(Integer, nullable=True)
    pasting_wastage: Mapped[int | None] = mapped_column(Integer, nullable=True)
    pasting_net_qty: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # ── Production: Coating ──
    coating_qty: Mapped[int | None] = mapped_column(Integer, nullable=True)
    coating_wastage: Mapped[int | None] = mapped_column(Integer, nullable=True)
    coating_net_qty: Mapped[int | None] = mapped_column(Integer, nullable=True)
    coating_type: Mapped[str | None] = mapped_column(String(100), nullable=True)
    food_grade: Mapped[str | None] = mapped_column(String(100), nullable=True)
    thinner: Mapped[str | None] = mapped_column(String(100), nullable=True)

    # ── Production: Final Cutting, Packing, Transport ──
    final_cutting_wastage: Mapped[int | None] = mapped_column(Integer, nullable=True)
    final_qty: Mapped[int | None] = mapped_column(Integer, nullable=True)
    ready_qty: Mapped[int | None] = mapped_column(Integer, nullable=True)

    packing_qty: Mapped[int | None] = mapped_column(Integer, nullable=True)
    packing_bundles: Mapped[str | None] = mapped_column(String(50), nullable=True)
    packing_boxes: Mapped[str | None] = mapped_column(String(50), nullable=True)

    transporter: Mapped[str | None] = mapped_column(String(255), nullable=True)
    tempo: Mapped[str | None] = mapped_column(String(100), nullable=True)
    transport_address: Mapped[str | None] = mapped_column(Text, nullable=True)

    # ── Per-Section Statuses ──
    printing_status: Mapped[str] = mapped_column(String(20), nullable=False, default=SectionStatus.PENDING, server_default="pending")
    uv_status: Mapped[str] = mapped_column(String(20), nullable=False, default=SectionStatus.PENDING, server_default="pending")
    lamination_status: Mapped[str] = mapped_column(String(20), nullable=False, default=SectionStatus.PENDING, server_default="pending")
    aqua_status: Mapped[str] = mapped_column(String(20), nullable=False, default=SectionStatus.PENDING, server_default="pending")
    punching_status: Mapped[str] = mapped_column(String(20), nullable=False, default=SectionStatus.PENDING, server_default="pending")
    pasting_status: Mapped[str] = mapped_column(String(20), nullable=False, default=SectionStatus.PENDING, server_default="pending")
    coating_status: Mapped[str] = mapped_column(String(20), nullable=False, default=SectionStatus.PENDING, server_default="pending")
    final_cutting_status: Mapped[str] = mapped_column(String(20), nullable=False, default=SectionStatus.PENDING, server_default="pending")
    packing_status: Mapped[str] = mapped_column(String(20), nullable=False, default=SectionStatus.PENDING, server_default="pending")
    transport_status: Mapped[str] = mapped_column(String(20), nullable=False, default=SectionStatus.PENDING, server_default="pending")

    customer = relationship("Customer", back_populates="orders", lazy="selectin")
    supplier = relationship("Supplier", back_populates="orders", lazy="selectin")
    assigned_user = relationship("User", foreign_keys=[assigned_to], lazy="selectin")
    items = relationship("OrderItem", back_populates="order", lazy="selectin", cascade="all, delete-orphan")
    payments = relationship(
        "PurchasePayment", back_populates="order", lazy="selectin",
        cascade="all, delete-orphan", order_by="PurchasePayment.paid_on, PurchasePayment.id",
    )


class OrderItem(Base):
    __tablename__ = "order_items"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id: Mapped[int | None] = mapped_column(ForeignKey("products.id"), nullable=True)  # legacy lines only
    material_id: Mapped[int | None] = mapped_column(ForeignKey("inventory_items.id"), nullable=True)
    product_name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    unit: Mapped[str | None] = mapped_column(String(20), nullable=True)
    quantity: Mapped[float] = mapped_column(Numeric(12, 3), nullable=False)
    unit_price: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    line_total: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)

    order = relationship("Order", back_populates="items")


class PurchasePayment(Base):
    """A payment made to the supplier against a purchase order. A purchase
    order may be paid in parts; it is fully paid once the payments add up to
    its total."""

    __tablename__ = "purchase_payments"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True)
    amount: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    paid_on: Mapped[date] = mapped_column(Date, nullable=False)
    method: Mapped[str | None] = mapped_column(String(30), nullable=True)
    reference: Mapped[str | None] = mapped_column(String(100), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    order = relationship("Order", back_populates="payments")


def amount_paid(order: "Order") -> float:
    return round(sum(float(p.amount) for p in order.payments or []), 2)


def balance_due(order: "Order") -> float:
    return round(max(float(order.total or 0) - amount_paid(order), 0), 2)
