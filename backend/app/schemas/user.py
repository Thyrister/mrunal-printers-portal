from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.domain.production import PRODUCTION_SECTIONS

AssignableRole = Literal["admin", "manager", "operator"]


def _check_stages(stages: list[str] | None) -> list[str] | None:
    if stages is None:
        return None
    unknown = sorted(set(stages) - set(PRODUCTION_SECTIONS))
    if unknown:
        raise ValueError(f"Unknown production stage: {', '.join(unknown)}")
    # Keep the production order and drop duplicates.
    return [s for s in PRODUCTION_SECTIONS if s in stages]


class UserBase(BaseModel):
    email: str = Field(..., max_length=255)
    full_name: str = Field(..., min_length=1, max_length=255)
    role: str = Field(default="operator", max_length=50)


class UserCreate(UserBase):
    role: AssignableRole = "operator"
    password: str = Field(..., min_length=8, max_length=128)
    # Stages a manager or operator works on; ignored for admins.
    production_stages: list[str] = Field(default_factory=list)

    _stages = field_validator("production_stages")(_check_stages)


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=255)
    role: AssignableRole | None = None
    production_stages: list[str] | None = None

    _stages = field_validator("production_stages")(_check_stages)


class UserOut(UserBase):
    id: int
    is_active: bool
    created_at: datetime
    production_stages: list[str] = Field(default_factory=list)

    class Config:
        from_attributes = True


class MeOut(UserOut):
    permissions: list[str] = Field(default_factory=list)


class Token(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class TokenPayload(BaseModel):
    sub: int
    exp: int
    type: str = "access"


class RefreshRequest(BaseModel):
    refresh_token: str = Field(..., max_length=2048)


class LoginRequest(BaseModel):
    email: str = Field(..., max_length=255)
    password: str = Field(..., max_length=128)
