"""Schemas for the department-flow prototype."""
from datetime import date, datetime
from pydantic import BaseModel, Field


# ── Sales ────────────────────────────────────────────────────────────────
class EnquiryCreate(BaseModel):
    # Required by the Sales team.
    customer_name: str = Field(..., min_length=1, max_length=255)
    company_name: str = Field(..., min_length=1, max_length=255)
    job_name: str = Field(..., min_length=1, max_length=255)
    size: str = Field(..., min_length=1, max_length=100)
    quantity: int = Field(..., gt=0)
    # Everything below is optional.
    customer_id: int | None = None
    contact_person: str | None = Field(default=None, max_length=255)
    phone: str | None = Field(default=None, max_length=50)
    email: str | None = Field(default=None, max_length=255)
    city: str | None = Field(default=None, max_length=100)
    paper_type: str | None = Field(default=None, max_length=100)
    gsm: int | None = None
    printing: str | None = Field(default=None, max_length=50)
    cards_per_sheet: int | None = Field(default=None, ge=1, le=100)
    rate: float | None = None
    delivery_date: datetime | None = None
    notes: str | None = Field(default=None, max_length=2000)


class EnquiryUpdate(BaseModel):
    customer_name: str | None = Field(default=None, min_length=1, max_length=255)
    company_name: str | None = Field(default=None, min_length=1, max_length=255)
    job_name: str | None = Field(default=None, min_length=1, max_length=255)
    size: str | None = Field(default=None, min_length=1, max_length=100)
    quantity: int | None = Field(default=None, gt=0)
    customer_id: int | None = None
    contact_person: str | None = Field(default=None, max_length=255)
    phone: str | None = Field(default=None, max_length=50)
    email: str | None = Field(default=None, max_length=255)
    city: str | None = Field(default=None, max_length=100)
    paper_type: str | None = Field(default=None, max_length=100)
    gsm: int | None = None
    printing: str | None = Field(default=None, max_length=50)
    cards_per_sheet: int | None = Field(default=None, ge=1, le=100)
    rate: float | None = None
    delivery_date: datetime | None = None
    notes: str | None = Field(default=None, max_length=2000)


class ReviewAction(BaseModel):
    review_notes: str | None = Field(default=None, max_length=2000)


# ── Production Planning ──────────────────────────────────────────────────
class RequirementCreate(BaseModel):
    material_id: int | None = None
    material_name: str = Field(..., min_length=1, max_length=255)
    unit: str | None = Field(default=None, max_length=20)
    required_quantity: float = Field(..., gt=0)
    notes: str | None = Field(default=None, max_length=1000)


class RequirementUpdate(BaseModel):
    material_id: int | None = None
    material_name: str | None = Field(default=None, min_length=1, max_length=255)
    unit: str | None = Field(default=None, max_length=20)
    required_quantity: float | None = Field(default=None, gt=0)
    notes: str | None = Field(default=None, max_length=1000)


class SubstituteRequest(BaseModel):
    """Swap a requirement onto an alternative material."""
    material_id: int
    keep_quantity: bool = True
    required_quantity: float | None = Field(default=None, gt=0)


class RaiseRequest(BaseModel):
    """Send a shortfall to the Purchasing team."""
    notes: str | None = Field(default=None, max_length=1000)
    supplier_name: str | None = Field(default=None, max_length=255)


# ── Purchasing ───────────────────────────────────────────────────────────
class PurchaseRequestUpdate(BaseModel):
    status: str = Field(..., max_length=30)
    expected_date: date | None = None
    supplier_name: str | None = Field(default=None, max_length=255)
    notes: str | None = Field(default=None, max_length=1000)
