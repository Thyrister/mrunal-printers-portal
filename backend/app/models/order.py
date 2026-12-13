import enum
from datetime import date, datetime
from decimal import Decimal
from sqlalchemy import CheckConstraint, Date, Index, String, DateTime, Numeric, Integer, ForeignKey, Text, event, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, Session, mapped_column, relationship
from app.database import Base

from app.domain.production import current_stage


class OrderType(str, enum.Enum):
    PURCHASE = "purchase"
    SALE = "sale"


class OrderStatus(str, enum.Enum):
    ENQUIRY = "enquiry"      # Sales only: an enquiry, before it is taken forward as an order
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


class Order(Base):
    """Single unified table backing Sales/Purchase Orders, Job Cards, and Production."""

    __tablename__ = "orders"
    __table_args__ = (
        CheckConstraint(
            "(order_type = 'sale' AND customer_id IS NOT NULL) OR (order_type = 'purchase' AND supplier_id IS NOT NULL)",
            name="ck_orders_party",
        ),
        Index("ix_orders_type_status", "order_type", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    order_number: Mapped[int] = mapped_column(Integer, unique=True, nullable=False, index=True)
    order_type: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id"), nullable=True, index=True)
    supplier_id: Mapped[int | None] = mapped_column(ForeignKey("suppliers.id"), nullable=True, index=True)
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
    slitting: Mapped[list] = mapped_column(JSONB, nullable=False, default=list, server_default="[]")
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
    assigned_to: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    # Bumped on every UPDATE; a concurrent writer with an older value fails instead of overwriting.
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")

    # ── Job Card Header & Cutting ──
    job_number: Mapped[int | None] = mapped_column(Integer, unique=True, nullable=True, index=True)
    job_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    job_status: Mapped[str | None] = mapped_column(String(20), nullable=True, index=True)
    # Production stage the job is waiting on (see domain.production.current_stage). Kept in sync on flush.
    current_stage: Mapped[str | None] = mapped_column(String(20), nullable=True, index=True)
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

    # ── Production: Slitting (blister cards) ──
    slitting_qty: Mapped[int | None] = mapped_column(Integer, nullable=True)
    slitting_wastage: Mapped[int | None] = mapped_column(Integer, nullable=True)
    slitting_net_qty: Mapped[int | None] = mapped_column(Integer, nullable=True)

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
    slitting_status: Mapped[str] = mapped_column(String(20), nullable=False, default=SectionStatus.PENDING, server_default="pending")
    coating_status: Mapped[str] = mapped_column(String(20), nullable=False, default=SectionStatus.PENDING, server_default="pending")
    final_cutting_status: Mapped[str] = mapped_column(String(20), nullable=False, default=SectionStatus.PENDING, server_default="pending")
    packing_status: Mapped[str] = mapped_column(String(20), nullable=False, default=SectionStatus.PENDING, server_default="pending")
    transport_status: Mapped[str] = mapped_column(String(20), nullable=False, default=SectionStatus.PENDING, server_default="pending")

    # ── Production: operator remarks, one per stage ──
    printing_remarks: Mapped[str | None] = mapped_column(Text, nullable=True)
    uv_remarks: Mapped[str | None] = mapped_column(Text, nullable=True)
    lamination_remarks: Mapped[str | None] = mapped_column(Text, nullable=True)
    aqua_remarks: Mapped[str | None] = mapped_column(Text, nullable=True)
    punching_remarks: Mapped[str | None] = mapped_column(Text, nullable=True)
    pasting_remarks: Mapped[str | None] = mapped_column(Text, nullable=True)
    slitting_remarks: Mapped[str | None] = mapped_column(Text, nullable=True)
    coating_remarks: Mapped[str | None] = mapped_column(Text, nullable=True)
    final_cutting_remarks: Mapped[str | None] = mapped_column(Text, nullable=True)
    packing_remarks: Mapped[str | None] = mapped_column(Text, nullable=True)
    transport_remarks: Mapped[str | None] = mapped_column(Text, nullable=True)

    customer = relationship("Customer", back_populates="orders", lazy="selectin")
    supplier = relationship("Supplier", back_populates="orders", lazy="selectin")
    assigned_user = relationship("User", foreign_keys=[assigned_to], lazy="selectin")
    items = relationship("OrderItem", back_populates="order", lazy="selectin", cascade="all, delete-orphan")
    payments = relationship(
        "PurchasePayment", back_populates="order", lazy="selectin",
        cascade="all, delete-orphan", order_by="PurchasePayment.paid_on, PurchasePayment.id",
    )

    __mapper_args__ = {"version_id_col": version}


@event.listens_for(Session, "before_flush")
def _sync_current_stage(session: Session, _ctx, _instances) -> None:
    for obj in (*session.new, *session.dirty):
        if isinstance(obj, Order):
            stage = current_stage(obj)
            if obj.current_stage != stage:
                obj.current_stage = stage


class OrderItem(Base):
    __tablename__ = "order_items"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id: Mapped[int | None] = mapped_column(ForeignKey("products.id"), nullable=True)  # legacy lines only
    material_id: Mapped[int | None] = mapped_column(ForeignKey("inventory_items.id"), nullable=True, index=True)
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
    return float(sum((Decimal(str(p.amount)) for p in order.payments or []), Decimal(0)))


def balance_due(order: "Order") -> float:
    due = Decimal(str(order.total or 0)) - Decimal(str(amount_paid(order)))
    return float(max(due, Decimal(0)))
