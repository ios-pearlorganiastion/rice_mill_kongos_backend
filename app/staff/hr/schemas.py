from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field

from app.staff.base_schemas import (
    StaffOtpLoginRequest,
    StaffProfileOut,
    StaffSendOtpRequest,
    StaffStatusRequest,
    StaffTokenBase,
)


class HROtpLoginRequest(StaffOtpLoginRequest):
    pass


class HRSendOtpRequest(StaffSendOtpRequest):
    pass


class HRStatusRequest(StaffStatusRequest):
    pass


class HRProfileOut(StaffProfileOut):
    pass


class HRTokenResponse(StaffTokenBase):
    profile: HRProfileOut


class StaffHireCreate(BaseModel):
    role: str = Field(..., description="Target role: weighbridge, gate_guard, supervisor, godown_incharge, checker, accounts, packaging, sales_dispatch_incharge")
    name: str = Field(..., min_length=2, max_length=100, description="Full Name of candidate")
    mobile: str = Field(..., min_length=10, max_length=15, description="10-digit primary mobile number")
    address: str = Field(..., min_length=2, max_length=255, description="Residential address")
    email: str | None = Field(default=None, max_length=100)
    password: str | None = Field(default=None, min_length=6, max_length=72)


class StaffHireOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str | None = None
    mobile: str
    address: str
    profile_pic_url: str | None = None
    role: str
    role_display: str | None = None
    is_active: bool


class MasterStaffListItem(BaseModel):
    user_id: int
    username: str
    full_name: str
    role: str
    role_display: str
    mobile: str | None = None
    email: str | None = None
    address: str | None = None
    profile_pic_url: str | None = None
    is_active: bool
    created_at: datetime | None = None


class UniversalStaffStatusOut(BaseModel):
    user_id: int
    name: str
    username: str
    role: str
    role_display: str
    mobile: str | None = None
    email: str | None = None
    is_active: bool
    detail: str


class StaffUpdateJson(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    email: str | None = Field(default=None, max_length=100)
    mobile: str | None = Field(default=None, min_length=10, max_length=15)
    address: str | None = Field(default=None, min_length=2, max_length=255)
    password: str | None = Field(default=None, min_length=6, max_length=72)


class UniversalStaffDetailOut(BaseModel):
    user_id: int
    name: str
    username: str
    role: str
    role_display: str
    mobile: str
    email: str | None = None
    address: str | None = None
    profile_pic_url: str | None = None
    is_active: bool
    created_at: datetime | None = None
    updated_at: datetime | None = None



