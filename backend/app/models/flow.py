"""Department-flow prototype models.

Backs the Sales -> Production Planning -> Purchasing workflow that runs
alongside the existing portal. These are separate tables so the prototype can
be reshaped without touching live data; the only places it reaches into the
existing system are `inventory_items` (real stock), and the `orders` /
`print_jobs` rows it creates once an enquiry is approved and fully sourced.
"""
import enum
from datetime import datetime, date
from sqlalchemy import String, Integer, DateTime, Date, Numeric, ForeignKey, Text, Boolean, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base


class EnquiryStatus(str, enum.Enum):
    SUBMITTED = "submitted"          # Sales raised it
    UNDER_REVIEW = "under_review"    # Production Planning picked it up
    APPROVED = "approved"            # PP approved -> a real Order exists
    REJECTED = "rejected"


class RequirementStatus(str, enum.Enum):
    PENDING = "pending"        # added, stock not yet evaluated
    IN_STOCK = "in_stock"      # covered by material stock on hand
    SHORTFALL = "shortfall"    # not enough stock, not raised to Purchasing yet
    REQUESTED = "requested"    # raised to Purchasing, awaiting their response
    ORDERED = "ordered"        # Purchasing placed the order (see available_at)
    RECEIVED = "received"      # material arrived and is on the shelf
    NOT_FOUND = "not_found"    # Purchasing could not source it


class PurchaseRequestStatus(str, enum.Enum):
    PENDING = "pending"
    ORDER_PLACED = "order_placed"
    NOT_FOUND_YET = "not_found_yet"
    MATERIAL_RECEIVED = "material_received"
    CANCELLED = "cancelled"


# Purchasing status -> the requirement status it drives. Keeps the two sides
# of the handoff from drifting apart.
PR_STATUS_TO_REQUIREMENT: dict[str, str] = {
    PurchaseRequestStatus.PENDING.value: RequirementStatus.REQUESTED.value,
    PurchaseRequestStatus.ORDER_PLACED.value: RequirementStatus.ORDERED.value,
    PurchaseRequestStatus.NOT_FOUND_YET.value: RequirementStatus.NOT_FOUND.value,
    PurchaseRequestStatus.MATERIAL_RECEIVED.value: RequirementStatus.RECEIVED.value,
    PurchaseRequestStatus.CANCELLED.value: RequirementStatus.SHORTFALL.value,
}


class SalesEnquiry(Base):
    """What the Sales team fills in. Name / Company / Job / Size / Quantity are
    mandatory; everything else is optional detail Production Planning may use."""

    __tablename__ = "sales_enquiries"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    enquiry_number: Mapped[int] = mapped_column(Integer, unique=True, nullable=False, index=True)

    # ── Required ──
    customer_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    company_name: Mapped[str] = mapped_column(String(255), nullable=False)
    job_name: Mapped[str] = mapped_column(String(255), nullable=False)
    size: Mapped[str] = mapped_column(String(100), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)

    # ── Optional ──
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id"), nullable=True)
    contact_person: Mapped[str | None] = mapped_column(String(255), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(50), nullable=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    city: Mapped[str | None] = mapped_column(String(100), nullable=True)
    paper_type: Mapped[str | None] = mapped_column(String(100), nullable=True)
    gsm: Mapped[int | None] = mapped_column(Integer, nullable=True)
    printing: Mapped[str | None] = mapped_column(String(50), nullable=True)
    cards_per_sheet: Mapped[int | None] = mapped_column(Integer, nullable=True)
    rate: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)
    delivery_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    # ── Workflow ──
    status: Mapped[str] = mapped_column(String(20), nullable=False, default=EnquiryStatus.SUBMITTED, index=True)
    review_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    order_id: Mapped[int | None] = mapped_column(ForeignKey("orders.id"), nullable=True)
    print_job_id: Mapped[int | None] = mapped_column(ForeignKey("orders.id"), nullable=True)
    created_by_role: Mapped[str | None] = mapped_column(String(30), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    requirements = relationship(
        "MaterialRequirement", back_populates="enquiry",
        lazy="selectin", cascade="all, delete-orphan",
    )


class MaterialRequirement(Base):
    """An inventory line Production Planning needs for an enquiry."""

    __tablename__ = "material_requirements"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    enquiry_id: Mapped[int] = mapped_column(
        ForeignKey("sales_enquiries.id", ondelete="CASCADE"), nullable=False, index=True
    )
    material_id: Mapped[int | None] = mapped_column(
        ForeignKey("inventory_items.id"), nullable=True, index=True
    )
    material_name: Mapped[str] = mapped_column(String(255), nullable=False)
    unit: Mapped[str | None] = mapped_column(String(20), nullable=True)
    required_quantity: Mapped[float] = mapped_column(Numeric(12, 3), nullable=False, default=0)

    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=RequirementStatus.PENDING, index=True
    )
    available_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Set when this line was picked as a substitute for an out-of-stock material.
    substitute_for_material_id: Mapped[int | None] = mapped_column(
        ForeignKey("inventory_items.id"), nullable=True
    )
    substitute_for_name: Mapped[str | None] = mapped_column(String(255), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    enquiry = relationship("SalesEnquiry", back_populates="requirements")
    material = relationship("InventoryItem", foreign_keys=[material_id], lazy="selectin")
    purchase_request = relationship(
        "PurchaseRequest", back_populates="requirement",
        lazy="selectin", uselist=False, cascade="all, delete-orphan",
    )


class PurchaseRequest(Base):
    """A shortfall handed to the Purchasing team."""

    __tablename__ = "purchase_requests"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    requirement_id: Mapped[int] = mapped_column(
        ForeignKey("material_requirements.id", ondelete="CASCADE"),
        nullable=False, unique=True, index=True,
    )
    enquiry_id: Mapped[int] = mapped_column(
        ForeignKey("sales_enquiries.id", ondelete="CASCADE"), nullable=False, index=True
    )

    status: Mapped[str] = mapped_column(
        String(30), nullable=False, default=PurchaseRequestStatus.PENDING, index=True
    )
    # How much was actually short when the request was raised — this is the
    # quantity added back to stock when Purchasing marks it received.
    requested_quantity: Mapped[float] = mapped_column(Numeric(12, 3), nullable=False, default=0)
    expected_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    supplier_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    requirement = relationship("MaterialRequirement", back_populates="purchase_request")
    events = relationship(
        "PurchaseRequestEvent", back_populates="request",
        lazy="selectin", cascade="all, delete-orphan",
        order_by="PurchaseRequestEvent.created_at.desc()",
    )


class PurchaseRequestEvent(Base):
    """Status-change trail so Production Planning can see how a request moved."""

    __tablename__ = "purchase_request_events"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    purchase_request_id: Mapped[int] = mapped_column(
        ForeignKey("purchase_requests.id", ondelete="CASCADE"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    expected_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    actor_role: Mapped[str | None] = mapped_column(String(30), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )

    request = relationship("PurchaseRequest", back_populates="events")
