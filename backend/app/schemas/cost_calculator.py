from datetime import datetime
from typing import Optional, Any, Dict
from pydantic import BaseModel, Field


# ── Inputs ──
class CostCalculationInputs(BaseModel):
    carton_name: str = Field(..., min_length=1, max_length=255)
    no_of_cartons: int = Field(0, ge=0)
    no_of_colours: int = Field(0, ge=0)
    gsm_of_duplex: float = Field(0, ge=0)
    sheet_length: float = Field(0, ge=0)
    sheet_width: float = Field(0, ge=0)
    fitting_per_sheet: int = Field(1, ge=1)
    wastage_pct: float = Field(0, ge=0)
    cost_of_duplex: float = Field(0, ge=0)
    plate_cost: float = Field(0, ge=0)
    printing_cost_per_col_per_1000: float = Field(0, ge=0)
    lam_film_length: float = Field(0, ge=0)
    lam_film_width: float = Field(0, ge=0)
    lam_cost: float = Field(0, ge=0)
    punching_cost_per_1000: float = Field(0, ge=0)
    pasting_cost_per_1000: float = Field(0, ge=0)
    e_flute_per_sheet: float = Field(0, ge=0)
    margin_pct: float = Field(0, ge=0)
    packing_forwarding: float = Field(0, ge=0)
    punch_cost: float = Field(0, ge=0)
    transport: float = Field(0, ge=0)
    box_rate: float = Field(0, ge=0)
    notes: Optional[str] = None


class CostCalculationCreate(CostCalculationInputs):
    pass


class CostCalculationOut(CostCalculationInputs):
    id: int
    results: Dict[str, Any]
    created_by: Optional[int] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# ── Rates ──
class RateBase(BaseModel):
    category: str = Field(..., min_length=1, max_length=50)
    name: str = Field(..., min_length=1, max_length=120)
    length: Optional[float] = None
    width: Optional[float] = None
    qty: Optional[float] = None
    unit: Optional[str] = None
    rate: float = 0
    notes: Optional[str] = None


class RateCreate(RateBase):
    pass


class RateUpdate(BaseModel):
    category: Optional[str] = None
    name: Optional[str] = None
    length: Optional[float] = None
    width: Optional[float] = None
    qty: Optional[float] = None
    unit: Optional[str] = None
    rate: Optional[float] = None
    notes: Optional[str] = None


class RateOut(RateBase):
    id: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True
