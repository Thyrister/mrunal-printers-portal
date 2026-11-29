from datetime import datetime
from sqlalchemy import String, DateTime, Numeric, Integer, ForeignKey, Text, JSON, func
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base


class CostCalculation(Base):
    """Saved Cost Calculator runs (history per user)."""
    __tablename__ = "cost_calculations"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    carton_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)

    # ── Inputs (yellow cells in spreadsheet) ──
    no_of_cartons: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    no_of_colours: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    gsm_of_duplex: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False, default=0)
    sheet_length: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False, default=0)
    sheet_width: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False, default=0)
    fitting_per_sheet: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    wastage_pct: Mapped[float] = mapped_column(Numeric(8, 2), nullable=False, default=0)
    cost_of_duplex: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False, default=0)
    plate_cost: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False, default=0)
    printing_cost_per_col_per_1000: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False, default=0)
    lam_film_length: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False, default=0)
    lam_film_width: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False, default=0)
    lam_cost: Mapped[float] = mapped_column(Numeric(12, 6), nullable=False, default=0)
    punching_cost_per_1000: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False, default=0)
    pasting_cost_per_1000: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False, default=0)
    e_flute_per_sheet: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False, default=0)
    margin_pct: Mapped[float] = mapped_column(Numeric(8, 2), nullable=False, default=0)
    packing_forwarding: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False, default=0)
    punch_cost: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False, default=0)
    transport: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False, default=0)
    box_rate: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False, default=0)

    # Snapshot of computed outputs (so historical view shows the same numbers)
    results: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class CostCalculatorRate(Base):
    """Editable reference rate tables (UV, Drip Off, Gold Foiling, E-Flute corrugation, Coating, Thinner, etc.).
    Free-form: each row is `category > name` with size/qty + per-unit rate.
    """
    __tablename__ = "cost_calculator_rates"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    category: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    # e.g.: uv, drip_off, aquas_varnish, gold_foiling, gold_foiling_die,
    #       silver_lam, plate, e_flute_corrugation, coating, thinner, printing_ink

    name: Mapped[str] = mapped_column(String(120), nullable=False)
    length: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)
    width: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)
    qty: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)
    unit: Mapped[str | None] = mapped_column(String(40), nullable=True)
    rate: Mapped[float] = mapped_column(Numeric(12, 4), nullable=False, default=0)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
