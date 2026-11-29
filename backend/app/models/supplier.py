from datetime import datetime
from sqlalchemy import String, Boolean, DateTime, Text, ForeignKey, Table, Column, Index, Integer, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base


# Association table: supplier <-> consumable_material
supplier_materials = Table(
    "supplier_materials",
    Base.metadata,
    Column("supplier_id", Integer, ForeignKey("suppliers.id", ondelete="CASCADE"), primary_key=True),
    Column("material_id", Integer, ForeignKey("inventory_items.id", ondelete="CASCADE"), primary_key=True),
    Index("ix_supplier_materials_material_id", "material_id"),
)


class Supplier(Base):
    __tablename__ = "suppliers"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    company_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    city: Mapped[str | None] = mapped_column(String(100), nullable=True)
    state: Mapped[str | None] = mapped_column(String(100), nullable=True)
    zip_code: Mapped[str | None] = mapped_column(String(20), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(20), nullable=True, index=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    gst_number: Mapped[str | None] = mapped_column(String(20), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    orders = relationship("Order", back_populates="supplier", lazy="raise_on_sql")
    materials = relationship("InventoryItem", secondary=supplier_materials, lazy="selectin")

