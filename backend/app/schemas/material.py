from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class MaterialCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    unit: str = Field(..., max_length=50)  # Kg, Litre, Sheets, Plates
    consumption_rate: float | None = Field(default=None, ge=0)
    consumption_rate_unit: str | None = Field(default=None, max_length=50)
    low_stock_threshold: float = Field(default=0, ge=0)
    current_stock: float = Field(default=0, ge=0)


class MaterialOut(BaseModel):
    id: int
    name: str
    unit: str
    consumption_rate: float | None = None
    consumption_rate_unit: str | None = None
    low_stock_threshold: float = 0
    current_stock: float = 0
    total_consumed: float = 0
    is_low_stock: bool = False

    class Config:
        from_attributes = True


class MaterialPurchaseCreate(BaseModel):
    purchase_date: datetime
    invoice_number: str | None = Field(default=None, max_length=100)
    supplier_name: str | None = Field(default=None, max_length=255)
    quantity: float = Field(..., gt=0)
    unit_cost: float = Field(default=0, ge=0)
    total_cost: float | None = Field(default=None, ge=0)
    size_spec: str | None = Field(default=None, max_length=255)
    notes: str | None = Field(default=None, max_length=2000)


class MaterialPurchaseOut(BaseModel):
    id: int
    material_id: int
    purchase_date: datetime
    invoice_number: str | None = None
    supplier_name: str | None = None
    quantity: float
    unit_cost: float = 0
    total_cost: float | None = None
    size_spec: str | None = None
    notes: str | None = None
    created_at: datetime

    class Config:
        from_attributes = True


class MaterialAdjust(BaseModel):
    adjustment_type: Literal["+", "-"]
    quantity: float = Field(..., gt=0)
    reason: str = Field(..., min_length=1, max_length=500)


class ConsumptionLogOut(BaseModel):
    id: int
    material_id: int
    order_id: int
    quantity_consumed: float
    created_at: datetime

    class Config:
        from_attributes = True


class MaterialDetailOut(MaterialOut):
    purchases: list[MaterialPurchaseOut] = []
    consumption_logs: list[ConsumptionLogOut] = []


class JobMaterialAllocationCreate(BaseModel):
    material_id: int
    quantity_assigned: float = Field(..., gt=0)


class JobMaterialAllocationOut(BaseModel):
    id: int
    material_id: int
    material_name: str | None = None
    material_unit: str | None = None
    quantity_assigned: float
    quantity_used: float = 0

    class Config:
        from_attributes = True
