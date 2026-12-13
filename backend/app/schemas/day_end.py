from datetime import date

from pydantic import BaseModel, Field, field_validator


class DayEndEntry(BaseModel):
    order_id: int
    stage: str = Field(max_length=40)
    # field -> amount used that day; empty (null) clears it
    materials: dict[str, float | None] = Field(default_factory=dict)

    @field_validator("materials")
    @classmethod
    def _non_negative(cls, value: dict[str, float | None]) -> dict[str, float | None]:
        for field, amount in value.items():
            if amount is not None and (amount < 0 or amount > 1_000_000):
                raise ValueError(f"{field}: enter an amount between 0 and 1,000,000")
        return value


class DayEndSubmit(BaseModel):
    date: date
    entries: list[DayEndEntry] = Field(default_factory=list, max_length=500)
