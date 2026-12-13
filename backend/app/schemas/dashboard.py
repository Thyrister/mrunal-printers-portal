from pydantic import BaseModel, Field, field_validator


class SettingOut(BaseModel):
    id: int
    key: str
    value: dict

    class Config:
        from_attributes = True


class SettingUpdate(BaseModel):
    value: dict


class DropdownOptionCreate(BaseModel):
    """Only the label is required. Value defaults to the label, order to 0."""
    category: str = Field(min_length=1, max_length=50)
    label: str = Field(min_length=1, max_length=100)
    value: str | None = Field(default=None, max_length=100)
    sort_order: int | None = None

    @field_validator("category", "label")
    @classmethod
    def _required_text(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("must not be blank")
        return v

    @field_validator("value")
    @classmethod
    def _optional_text(cls, v: str | None) -> str | None:
        return (v or "").strip() or None


class DropdownOptionUpdate(BaseModel):
    label: str | None = Field(default=None, min_length=1, max_length=100)
    value: str | None = Field(default=None, max_length=100)
    sort_order: int | None = None
    is_active: bool | None = None

    @field_validator("label")
    @classmethod
    def _label_not_blank(cls, v: str | None) -> str | None:
        if v is not None and not v.strip():
            raise ValueError("must not be blank")
        return v.strip() if v else v

    @field_validator("value")
    @classmethod
    def _optional_text(cls, v: str | None) -> str | None:
        return (v or "").strip() or None


class DropdownOptionOut(BaseModel):
    id: int
    category: str
    label: str
    value: str
    sort_order: int
    is_active: bool

    class Config:
        from_attributes = True


class DashboardSummary(BaseModel):
    month_sales: float = 0
    month_purchases: float = 0
    month_profit: float = 0
    month_profit_pct: float = 0
    year_sales: float = 0
    year_purchases: float = 0
    year_profit: float = 0
    year_profit_pct: float = 0
    total_customers: int = 0
    total_stock_value: float = 0
    active_jobs: int = 0
    overdue_jobs: int = 0


class MonthlySales(BaseModel):
    month: str
    sales: float = 0
    purchases: float = 0




class JobsSummary(BaseModel):
    created: int = 0
    in_production: int = 0
    printed: int = 0
    delivered: int = 0


class PaginatedResponse(BaseModel):
    items: list
    total: int
    page: int
    page_size: int
    total_pages: int
