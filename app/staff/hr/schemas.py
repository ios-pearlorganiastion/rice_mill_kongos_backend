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
    profile_pic: str | None = Field(default=None, description="Optional Base64/data-URI image or HTTPS URL (uploaded to Cloudinary)")
    aadhar_image: str | None = Field(default=None, description="Optional Aadhar Base64/data-URI image or HTTPS URL (uploaded to Cloudinary)")
    pan_card_image: str | None = Field(default=None, description="Optional PAN Card Base64/data-URI image or HTTPS URL (uploaded to Cloudinary)")
    bank_name: str | None = Field(default=None, max_length=150)
    account_number: str | None = Field(default=None, max_length=50)
    ifsc_code: str | None = Field(default=None, max_length=20)
    department_id: int | None = Field(default=None, description="Optional Department ID")
    designation_id: int | None = Field(default=None, description="Optional Designation ID")


class StaffHireOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str | None = None
    mobile: str
    address: str
    profile_pic_url: str | None = None
    aadhar_image_url: str | None = None
    pan_card_image_url: str | None = None
    bank_name: str | None = None
    account_number: str | None = None
    ifsc_code: str | None = None
    department_id: int | None = None
    department_name: str | None = None
    designation_id: int | None = None
    designation_name: str | None = None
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
    aadhar_image_url: str | None = None
    pan_card_image_url: str | None = None
    bank_name: str | None = None
    account_number: str | None = None
    ifsc_code: str | None = None
    department_id: int | None = None
    department_name: str | None = None
    designation_id: int | None = None
    designation_name: str | None = None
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
    profile_pic: str | None = None
    aadhar_image: str | None = None
    pan_card_image: str | None = None
    bank_name: str | None = Field(default=None, max_length=150)
    account_number: str | None = Field(default=None, max_length=50)
    ifsc_code: str | None = Field(default=None, max_length=20)
    department_id: int | None = None
    designation_id: int | None = None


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
    aadhar_image_url: str | None = None
    pan_card_image_url: str | None = None
    bank_name: str | None = None
    account_number: str | None = None
    ifsc_code: str | None = None
    department_id: int | None = None
    department_name: str | None = None
    designation_id: int | None = None
    designation_name: str | None = None
    is_active: bool
    created_at: datetime | None = None
    updated_at: datetime | None = None


class DepartmentCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    code: str | None = Field(default=None, max_length=40)
    description: str | None = None


class DepartmentUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    code: str | None = Field(default=None, max_length=40)
    description: str | None = None
    is_active: bool | None = None


class DepartmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    code: str
    description: str | None = None
    is_active: bool
    created_at: datetime | None = None


class DesignationCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    code: str | None = Field(default=None, max_length=40)
    department_id: int | None = None
    description: str | None = None


class DesignationUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    code: str | None = Field(default=None, max_length=40)
    department_id: int | None = None
    description: str | None = None
    is_active: bool | None = None


class DesignationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    code: str
    department_id: int | None = None
    department_name: str | None = None
    description: str | None = None
    is_active: bool
    created_at: datetime | None = None


class StaffMappingUpdate(BaseModel):
    department_id: int | None = None
    designation_id: int | None = None


class RoleCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=50, description="Machine role key, e.g. supervisor, lab_assistant")
    display_name: str | None = Field(default=None, min_length=2, max_length=100)


class RoleUpdate(BaseModel):
    display_name: str | None = Field(default=None, min_length=2, max_length=100)


class RoleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    display_name: str | None = None
    is_system: bool = False
    created_at: datetime | None = None



