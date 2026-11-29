from pydantic import BaseModel, Field, field_validator


class InvoiceItem(BaseModel):
    description: str = Field(..., min_length=1, max_length=4000)
    hsn: str = Field(default="4901", max_length=20)
    qty: float = Field(..., gt=0)
    rate: float = Field(..., ge=0)

    @field_validator("qty", "rate")
    @classmethod
    def _two_decimals(cls, v: float) -> float:
        return round(v, 2)


class InvoiceData(BaseModel):
    """An invoice as shown in the editor: what gets frozen when it is issued."""
    seller: dict[str, str | None]
    buyer: dict[str, str | None]
    meta: dict[str, str | None]
    items: list[InvoiceItem] = Field(..., min_length=1)
    tax_rate: float = Field(default=0, ge=0, le=100)
    with_gst: bool = True
    notes: str | None = ""


class IssueInvoiceRequest(BaseModel):
    # Edited invoice from the editor; omit to issue it exactly as drafted from the order.
    data: InvoiceData | None = None
    with_gst: bool | None = None


class CancelInvoiceRequest(BaseModel):
    reason: str = Field(..., min_length=3, max_length=500)
