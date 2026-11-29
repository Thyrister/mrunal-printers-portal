import enum
from datetime import datetime
from decimal import Decimal

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, Index, Numeric, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class InventoryItem(Base):
    __tablename__ = "inventory_items"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    unit: Mapped[str] = mapped_column(String(20), nullable=False)  # Kg, Litre, Sheets, Plates
    consumption_rate: Mapped[float] = mapped_column(Numeric(10, 2), nullable=True)  # sheets per unit
    consumption_rate_unit: Mapped[str | None] = mapped_column(String(50), nullable=True)  # e.g. "sheets/Kg"
    low_stock_threshold: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False, default=0)
    current_stock: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False, default=0)
    total_consumed: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    purchases = relationship("MaterialPurchase", back_populates="material", lazy="raise_on_sql")
    consumption_logs = relationship("MaterialConsumptionLog", back_populates="material", lazy="raise_on_sql")


class MaterialPurchase(Base):
    __tablename__ = "material_purchases"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    material_id: Mapped[int] = mapped_column(ForeignKey("inventory_items.id"), nullable=False, index=True)
    purchase_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    invoice_number: Mapped[str | None] = mapped_column(String(100), nullable=True)
    supplier_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    quantity: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    unit_price: Mapped[float] = mapped_column(Numeric(12, 2), nullable=True, default=0)
    size_spec: Mapped[str | None] = mapped_column(String(100), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    material = relationship("InventoryItem", back_populates="purchases")


class MaterialConsumptionLog(Base):
    __tablename__ = "material_consumption_log"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    material_id: Mapped[int] = mapped_column(ForeignKey("inventory_items.id"), nullable=False, index=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), nullable=False, index=True)
    quantity_consumed: Mapped[float] = mapped_column(Numeric(12, 4), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    material = relationship("InventoryItem", back_populates="consumption_logs")


class JobMaterialAllocation(Base):
    """Tracks inventory assigned to an order's job card. Stock is deducted on assignment."""
    __tablename__ = "job_material_allocations"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True)
    material_id: Mapped[int] = mapped_column(ForeignKey("inventory_items.id"), nullable=False, index=True)
    quantity_assigned: Mapped[float] = mapped_column(Numeric(12, 4), nullable=False)
    quantity_used: Mapped[float] = mapped_column(Numeric(12, 4), nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    material = relationship("InventoryItem")
    order = relationship("Order")


class StockMovementKind(str, enum.Enum):
    OPENING = "opening"
    PURCHASE = "purchase"
    PO_RECEIPT = "po_receipt"
    PO_REVERSAL = "po_reversal"
    SALE_ISSUE = "sale_issue"
    SALE_RETURN = "sale_return"
    JOB_ISSUE = "job_issue"
    JOB_RETURN = "job_return"
    ADJUSTMENT = "adjustment"


class StockMovement(Base):
    """Append-only stock ledger. ``inventory_items.current_stock`` equals the sum
    of ``quantity`` per item and is kept as a cached balance."""
    __tablename__ = "stock_movements"
    __table_args__ = (
        CheckConstraint("quantity <> 0", name="ck_stock_movements_quantity_nonzero"),
        CheckConstraint("balance_after >= 0", name="ck_stock_movements_balance_nonneg"),
        CheckConstraint(
            "kind IN (" + ", ".join(f"'{k.value}'" for k in StockMovementKind) + ")",
            name="ck_stock_movements_kind",
        ),
        Index("ix_stock_movements_material_created", "material_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    material_id: Mapped[int] = mapped_column(ForeignKey("inventory_items.id"), nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    balance_after: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    order_id: Mapped[int | None] = mapped_column(ForeignKey("orders.id", ondelete="SET NULL"), nullable=True, index=True)
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
