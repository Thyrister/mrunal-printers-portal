from datetime import datetime
import re
from pydantic import BaseModel, Field, field_validator


_PHONE_RE = re.compile(r"^[0-9+\-\s]{7,20}$")


def _validate_phone(v):
    if v is None or v == "":
        return v
    if not _PHONE_RE.match(str(v)):
        raise ValueError("Phone must contain only digits, +, -, and spaces (7–20 chars)")
    return v


def _validate_zip(v):
    if v is None or v == "":
        return v
    if not re.match(r"^[0-9]{4,10}$", str(v)):
        raise ValueError("PIN/ZIP code must be digits only")
    return v



class CustomerBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    company_name: str | None = Field(default=None, max_length=255)
    contact_person: str | None = Field(default=None, max_length=255)
    address: str | None = Field(default=None, max_length=500)
    city: str | None = Field(default=None, max_length=100)
    state: str | None = Field(default=None, max_length=100)
    zip_code: str | None = Field(default=None, max_length=20)
    phone: str | None = Field(default=None, max_length=20)
    email: str | None = Field(default=None, max_length=255)
    gst_number: str | None = Field(default=None, max_length=20)
    delivery_point: str | None = Field(default=None, max_length=255)
    transporter: str | None = Field(default=None, max_length=255)


class CustomerCreate(CustomerBase):
    @field_validator("phone")
    @classmethod
    def _v_phone(cls, v):
        return _validate_phone(v)

    @field_validator("zip_code")
    @classmethod
    def _v_zip(cls, v):
        return _validate_zip(v)


class CustomerUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=255)
    company_name: str | None = Field(default=None, max_length=255)
    contact_person: str | None = Field(default=None, max_length=255)
    address: str | None = Field(default=None, max_length=500)
    city: str | None = Field(default=None, max_length=100)
    state: str | None = Field(default=None, max_length=100)
    zip_code: str | None = Field(default=None, max_length=20)
    phone: str | None = Field(default=None, max_length=20)
    email: str | None = Field(default=None, max_length=255)
    gst_number: str | None = Field(default=None, max_length=20)
    delivery_point: str | None = Field(default=None, max_length=255)
    transporter: str | None = Field(default=None, max_length=255)

    @field_validator("phone")
    @classmethod
    def _v_phone(cls, v):
        return _validate_phone(v)

    @field_validator("zip_code")
    @classmethod
    def _v_zip(cls, v):
        return _validate_zip(v)


class CustomerOut(CustomerBase):
    id: int
    is_active: bool
    created_at: datetime

    class Config:
        from_attributes = True


class SupplierMaterialRef(BaseModel):
    id: int
    name: str
    unit: str | None = None

    class Config:
        from_attributes = True


class SupplierBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    company_name: str | None = Field(default=None, max_length=255)
    address: str | None = Field(default=None, max_length=500)
    city: str = Field(..., min_length=1, max_length=100)
    state: str | None = Field(default=None, max_length=100)
    zip_code: str | None = Field(default=None, max_length=20)
    phone: str = Field(..., min_length=7, max_length=20)
    email: str | None = Field(default=None, max_length=255)
    gst_number: str | None = Field(default=None, max_length=20)


class SupplierCreate(SupplierBase):
    material_ids: list[int] | None = None

    @field_validator("phone")
    @classmethod
    def _v_phone(cls, v):
        return _validate_phone(v)

    @field_validator("zip_code")
    @classmethod
    def _v_zip(cls, v):
        return _validate_zip(v)


class SupplierUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    company_name: str | None = Field(default=None, max_length=255)
    address: str | None = Field(default=None, max_length=500)
    city: str | None = Field(default=None, min_length=1, max_length=100)
    state: str | None = Field(default=None, max_length=100)
    zip_code: str | None = Field(default=None, max_length=20)
    phone: str | None = Field(default=None, min_length=7, max_length=20)
    email: str | None = Field(default=None, max_length=255)
    gst_number: str | None = Field(default=None, max_length=20)
    material_ids: list[int] | None = None

    @field_validator("phone")
    @classmethod
    def _v_phone(cls, v):
        return _validate_phone(v)

    @field_validator("zip_code")
    @classmethod
    def _v_zip(cls, v):
        return _validate_zip(v)


class SupplierOut(SupplierBase):
    id: int
    is_active: bool
    created_at: datetime
    materials: list[SupplierMaterialRef] = []

    class Config:
        from_attributes = True
