from pydantic import BaseModel


class SettingOut(BaseModel):
    id: int
    key: str
    value: dict

    class Config:
        from_attributes = True


class SettingUpdate(BaseModel):
    value: dict


class DropdownOptionCreate(BaseModel):
    category: str
    label: str
    value: str
    sort_order: int = 0


class DropdownOptionUpdate(BaseModel):
    label: str | None = None
    value: str | None = None
    sort_order: int | None = None
    is_active: bool | None = None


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
