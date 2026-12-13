from datetime import datetime
from typing import Any
from pydantic import BaseModel, Field, field_validator
from app.schemas.material import JobMaterialAllocationCreate, JobMaterialAllocationOut
from app.schemas.order import _check_choices, _check_finishes, _check_single

# Section -> list of fields that belong to it (used for diff & audit logging)
SECTION_FIELDS: dict[str, tuple[str, ...]] = {
    "information": (
        "date",
        "party_name",
        "customer_id",
        "job_name",
        "quantity",
        "delivery_date",
        "order_id",
        "job_description",
        "printing",
        "printing_front",
        "printing_back",
        "card_size",
        "surface_finishing",
        "punching",
        "pasting",
        "slitting",
        "hsl_coating",
        "instructions",
    ),
    "cutting": (
        "paper_type",
        "paper_gsm",
        "cards_per_sheet",
        "printing_size",
        "full_size",
        "sheet_quantity",
        "wastage_allowance",
        "ctp_plate_type",
        "plate_quantity",
    ),
    "printing": (
        "printing_net_qty",
        "printing_wastage",
        "ink_c",
        "ink_m",
        "ink_y",
        "ink_k",
        "ink_sp1",
        "ink_sp2",
        "ink_sp3",
        "ink_sp4",
        "printing_status",
        "printing_remarks",
    ),
    "uv": ("uv_qty", "uv_wastage", "uv_net_qty", "gloss_uv", "matt_uv", "drip", "food_grade", "uv_status", "uv_remarks"),
    "lamination": ("lamination_qty", "lamination_wastage", "lamination_net_qty", "uv_film", "uv_gum", "lamination_status", "lamination_remarks"),
    "aqua": ("aqua_qty", "aqua_wastage", "aqua_net_qty", "aqua", "aqua_status", "aqua_remarks"),
    "punching": ("punching_qty", "punching_wastage", "punching_net_qty", "punching_status", "punching_remarks"),
    "pasting": ("pasting_qty", "pasting_wastage", "pasting_net_qty", "pasting_status", "pasting_remarks"),
    "slitting": ("slitting_qty", "slitting_wastage", "slitting_net_qty", "slitting_status", "slitting_remarks"),
    "coating": ("coating_qty", "coating_wastage", "coating_net_qty", "coating_type", "thinner", "coating_status", "coating_remarks"),
    "final_cutting": ("final_cutting_wastage", "final_qty", "ready_qty", "final_cutting_status", "final_cutting_remarks"),
    "packing": ("packing_qty", "packing_bundles", "packing_boxes", "packing_status", "packing_remarks"),
    "transport": ("transporter", "tempo", "transport_address", "transport_status", "transport_remarks"),
}


class PrintJobCreate(BaseModel):
    order_id: int | None = None
    date: datetime
    party_name: str | None = Field(default=None, max_length=255)
    customer_id: int | None = None
    job_name: str | None = Field(default=None, max_length=255)
    job_description: str | None = Field(default=None, max_length=100)
    quantity: int | None = Field(default=None, gt=0)
    delivery_date: datetime | None = None
    # Cutting & Shared Spec
    paper_type: str | None = Field(default=None, max_length=100)
    paper_gsm: str | int | None = None
    cards_per_sheet: int | None = Field(default=None, ge=1, le=100)
    printing_size: str | None = Field(default=None, max_length=100)
    full_size: str | None = Field(default=None, max_length=100)
    sheet_quantity: int | None = None
    wastage_allowance: int = Field(default=0, ge=0)
    card_size: str | None = Field(default=None, max_length=100)
    printing: str | None = Field(default=None, max_length=100)
    printing_front: int | None = Field(default=None, ge=0, le=99)
    printing_back: int | None = Field(default=None, ge=0, le=99)
    surface_finishing: list[str] | None = None
    punching: list[str] | None = None
    pasting: list[str] | None = None
    slitting: list[str] | None = None
    hsl_coating: list[str] | None = None
    ctp_plate_type: str | None = Field(default=None, max_length=100)
    plate_quantity: int = Field(default=0, ge=0)
    # Printing
    printing_net_qty: int | None = None
    printing_wastage: int | None = None
    ink_c: str | None = Field(default=None, max_length=50)
    ink_m: str | None = Field(default=None, max_length=50)
    ink_y: str | None = Field(default=None, max_length=50)
    ink_k: str | None = Field(default=None, max_length=50)
    ink_sp1: str | None = Field(default=None, max_length=50)
    ink_sp2: str | None = Field(default=None, max_length=50)
    ink_sp3: str | None = Field(default=None, max_length=50)
    ink_sp4: str | None = Field(default=None, max_length=50)
    # UV / Lamination / Aqua
    uv_qty: int | None = None
    uv_wastage: int | None = None
    uv_net_qty: int | None = None
    uv_film: str | None = Field(default=None, max_length=100)
    uv_gum: str | None = Field(default=None, max_length=100)
    gloss_uv: str | None = Field(default=None, max_length=50)
    matt_uv: str | None = Field(default=None, max_length=50)
    aqua: str | None = Field(default=None, max_length=50)
    drip: str | None = Field(default=None, max_length=50)
    lamination_qty: int | None = None
    lamination_wastage: int | None = None
    lamination_net_qty: int | None = None
    aqua_qty: int | None = None
    aqua_wastage: int | None = None
    aqua_net_qty: int | None = None
    # Punching & Pasting
    punching_qty: int | None = None
    punching_wastage: int | None = None
    punching_net_qty: int | None = None
    pasting_qty: int | None = None
    pasting_wastage: int | None = None
    pasting_net_qty: int | None = None
    slitting_qty: int | None = None
    slitting_wastage: int | None = None
    slitting_net_qty: int | None = None
    # Coating
    coating_qty: int | None = None
    coating_wastage: int | None = None
    coating_net_qty: int | None = None
    coating_type: str | None = Field(default=None, max_length=100)
    food_grade: str | None = Field(default=None, max_length=100)
    thinner: str | None = Field(default=None, max_length=100)
    # Final Cutting
    final_cutting_wastage: int | None = None
    final_qty: int | None = None
    # Packing
    packing_qty: int | None = None
    packing_bundles: str | None = Field(default=None, max_length=50)
    packing_boxes: str | None = Field(default=None, max_length=50)
    # Transport
    transporter: str | None = Field(default=None, max_length=255)
    tempo: str | None = Field(default=None, max_length=100)
    transport_address: str | None = Field(default=None, max_length=2000)
    # Misc
    instructions: str | None = Field(default=None, max_length=2000)
    materials: list[JobMaterialAllocationCreate] = []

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


class PrintJobUpdate(BaseModel):
    order_id: int | None = None
    date: datetime | None = None
    party_name: str | None = Field(default=None, max_length=255)
    customer_id: int | None = None
    job_name: str | None = Field(default=None, max_length=255)
    job_description: str | None = Field(default=None, max_length=100)
    quantity: int | None = Field(default=None, gt=0)
    delivery_date: datetime | None = None
    paper_type: str | None = Field(default=None, max_length=100)
    paper_gsm: str | int | None = None
    cards_per_sheet: int | None = Field(default=None, ge=1, le=100)
    printing_size: str | None = Field(default=None, max_length=100)
    full_size: str | None = Field(default=None, max_length=100)
    sheet_quantity: int | None = None
    wastage_allowance: int | None = Field(default=None, ge=0)
    card_size: str | None = Field(default=None, max_length=100)
    printing: str | None = Field(default=None, max_length=100)
    printing_front: int | None = Field(default=None, ge=0, le=99)
    printing_back: int | None = Field(default=None, ge=0, le=99)
    surface_finishing: list[str] | None = None
    punching: list[str] | None = None
    pasting: list[str] | None = None
    slitting: list[str] | None = None
    hsl_coating: list[str] | None = None
    ctp_plate_type: str | None = Field(default=None, max_length=100)
    plate_quantity: int | None = Field(default=None, ge=0)
    printing_net_qty: int | None = None
    printing_wastage: int | None = None
    ink_c: str | None = Field(default=None, max_length=50)
    ink_m: str | None = Field(default=None, max_length=50)
    ink_y: str | None = Field(default=None, max_length=50)
    ink_k: str | None = Field(default=None, max_length=50)
    ink_sp1: str | None = Field(default=None, max_length=50)
    ink_sp2: str | None = Field(default=None, max_length=50)
    ink_sp3: str | None = Field(default=None, max_length=50)
    ink_sp4: str | None = Field(default=None, max_length=50)
    uv_qty: int | None = None
    uv_wastage: int | None = None
    uv_net_qty: int | None = None
    uv_film: str | None = Field(default=None, max_length=100)
    uv_gum: str | None = Field(default=None, max_length=100)
    gloss_uv: str | None = Field(default=None, max_length=50)
    matt_uv: str | None = Field(default=None, max_length=50)
    aqua: str | None = Field(default=None, max_length=50)
    drip: str | None = Field(default=None, max_length=50)
    punching_qty: int | None = None
    punching_wastage: int | None = None
    punching_net_qty: int | None = None
    lamination_qty: int | None = None
    lamination_wastage: int | None = None
    lamination_net_qty: int | None = None
    aqua_qty: int | None = None
    aqua_wastage: int | None = None
    aqua_net_qty: int | None = None
    pasting_qty: int | None = None
    pasting_wastage: int | None = None
    pasting_net_qty: int | None = None
    slitting_qty: int | None = None
    slitting_wastage: int | None = None
    slitting_net_qty: int | None = None
    coating_qty: int | None = None
    coating_wastage: int | None = None
    coating_net_qty: int | None = None
    coating_type: str | None = Field(default=None, max_length=100)
    food_grade: str | None = Field(default=None, max_length=100)
    thinner: str | None = Field(default=None, max_length=100)
    final_cutting_wastage: int | None = None
    final_qty: int | None = None
    packing_qty: int | None = None
    packing_bundles: str | None = Field(default=None, max_length=50)
    packing_boxes: str | None = Field(default=None, max_length=50)
    transporter: str | None = Field(default=None, max_length=255)
    tempo: str | None = Field(default=None, max_length=100)
    transport_address: str | None = Field(default=None, max_length=2000)
    instructions: str | None = Field(default=None, max_length=2000)
    # Per-section workflow status (operator-editable)
    printing_status: str | None = Field(default=None, max_length=20)
    uv_status: str | None = Field(default=None, max_length=20)
    punching_status: str | None = Field(default=None, max_length=20)
    lamination_status: str | None = Field(default=None, max_length=20)
    aqua_status: str | None = Field(default=None, max_length=20)
    pasting_status: str | None = Field(default=None, max_length=20)
    slitting_status: str | None = Field(default=None, max_length=20)
    coating_status: str | None = Field(default=None, max_length=20)
    final_cutting_status: str | None = Field(default=None, max_length=20)
    packing_status: str | None = Field(default=None, max_length=20)
    transport_status: str | None = Field(default=None, max_length=20)
    # Per-stage operator remarks
    printing_remarks: str | None = Field(default=None, max_length=2000)
    uv_remarks: str | None = Field(default=None, max_length=2000)
    lamination_remarks: str | None = Field(default=None, max_length=2000)
    aqua_remarks: str | None = Field(default=None, max_length=2000)
    punching_remarks: str | None = Field(default=None, max_length=2000)
    pasting_remarks: str | None = Field(default=None, max_length=2000)
    slitting_remarks: str | None = Field(default=None, max_length=2000)
    coating_remarks: str | None = Field(default=None, max_length=2000)
    final_cutting_remarks: str | None = Field(default=None, max_length=2000)
    packing_remarks: str | None = Field(default=None, max_length=2000)
    transport_remarks: str | None = Field(default=None, max_length=2000)
    materials: list[JobMaterialAllocationCreate] | None = None
    # Values the client loaded before editing; enables the three-way merge in services.merge.
    base: dict[str, Any] | None = None

    @field_validator(
        "printing_status", "uv_status", "punching_status", "lamination_status", "aqua_status",
        "pasting_status", "slitting_status", "coating_status", "final_cutting_status", "packing_status", "transport_status",
    )
    @classmethod
    def section_status_known(cls, value: str | None) -> str | None:
        if value is not None and value not in ("pending", "in_progress", "completed"):
            raise ValueError("Section status must be pending, in_progress or completed")
        return value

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


class PrintJobOut(BaseModel):
    id: int
    job_number: int
    order_id: int | None = None
    order_number: int | None = None
    date: datetime
    party_name: str
    customer_id: int | None = None
    job_name: str
    quantity: int
    delivery_date: datetime | None = None
    # Cutting
    paper_type: str | None = None
    paper_gsm: str | None = None
    cards_per_sheet: int = 2
    printing_size: str | None = None
    full_size: str | None = None
    sheet_quantity: int | None = None
    wastage_allowance: int = 0
    card_size: str | None = None
    job_description: str | None = None
    printing: str | None = None
    surface_finishing: list[str] = []
    punching: list[str] = []
    pasting: list[str] = []
    slitting: list[str] = []
    hsl_coating: list[str] = []
    ctp_plate_type: str | None = None
    plate_quantity: int = 0
    # Printing
    printing_front: int | None = None
    printing_back: int | None = None
    printing_net_qty: int | None = None
    printing_wastage: int | None = None
    ink_c: str | None = None
    ink_m: str | None = None
    ink_y: str | None = None
    ink_k: str | None = None
    ink_sp1: str | None = None
    ink_sp2: str | None = None
    ink_sp3: str | None = None
    ink_sp4: str | None = None
    # UV / Lamination / Aqua
    uv_qty: int | None = None
    uv_wastage: int | None = None
    uv_net_qty: int | None = None
    uv_film: str | None = None
    uv_gum: str | None = None
    gloss_uv: str | None = None
    matt_uv: str | None = None
    aqua: str | None = None
    drip: str | None = None
    punching_qty: int | None = None
    punching_wastage: int | None = None
    punching_net_qty: int | None = None
    lamination_qty: int | None = None
    lamination_wastage: int | None = None
    lamination_net_qty: int | None = None
    aqua_qty: int | None = None
    aqua_wastage: int | None = None
    aqua_net_qty: int | None = None
    pasting_qty: int | None = None
    pasting_wastage: int | None = None
    pasting_net_qty: int | None = None
    slitting_qty: int | None = None
    slitting_wastage: int | None = None
    slitting_net_qty: int | None = None
    coating_qty: int | None = None
    coating_wastage: int | None = None
    coating_net_qty: int | None = None
    coating_type: str | None = None
    food_grade: str | None = None
    thinner: str | None = None
    final_cutting_wastage: int | None = None
    final_qty: int | None = None
    ready_qty: int | None = None
    packing_qty: int | None = None
    packing_bundles: str | None = None
    packing_boxes: str | None = None
    transporter: str | None = None
    tempo: str | None = None
    transport_address: str | None = None
    instructions: str | None = None
    status: str
    printing_status: str = "pending"
    uv_status: str = "pending"
    punching_status: str = "pending"
    lamination_status: str = "pending"
    aqua_status: str = "pending"
    pasting_status: str = "pending"
    slitting_status: str = "pending"
    coating_status: str = "pending"
    final_cutting_status: str = "pending"
    packing_status: str = "pending"
    transport_status: str = "pending"
    printing_remarks: str | None = None
    uv_remarks: str | None = None
    lamination_remarks: str | None = None
    aqua_remarks: str | None = None
    punching_remarks: str | None = None
    pasting_remarks: str | None = None
    slitting_remarks: str | None = None
    coating_remarks: str | None = None
    final_cutting_remarks: str | None = None
    packing_remarks: str | None = None
    transport_remarks: str | None = None
    completed_at: datetime | None = None
    created_at: datetime
    materials: list[JobMaterialAllocationOut] = []

    class Config:
        from_attributes = True


class JobStatusUpdate(BaseModel):
    status: str = Field(..., max_length=50)


class MaterialCalcRequest(BaseModel):
    quantity: int = Field(..., gt=0)
    cards_per_sheet: int = Field(default=2, ge=1, le=100)
    paper_gsm: str | int | None = None
    paper_type: str | None = None
    plate_quantity: int = Field(default=0, ge=0)


class MaterialCalcSuggestion(BaseModel):
    material_id: int | None = None
    name: str
    suggested_quantity: float
    unit: str
    available_stock: float
    matched: bool
    note: str | None = None


class MaterialCalcResponse(BaseModel):
    sheets_required: int
    cards_per_sheet: int
    suggestions: list[MaterialCalcSuggestion]


class UpdateLogOut(BaseModel):
    id: int
    print_job_id: int
    section: str
    user_id: int | None = None
    user_email: str | None = None
    user_role: str | None = None
    changes: dict[str, Any]
    created_at: datetime
