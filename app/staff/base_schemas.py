from pydantic import BaseModel


class StaffLoginRequest(BaseModel):
    email: str
    password: str


class StaffOtpLoginRequest(BaseModel):
    mobile: str
    otp: str


class StaffSendOtpRequest(BaseModel):
    mobile: str


class StaffStatusRequest(BaseModel):
    is_active: bool


class StaffProfileOut(BaseModel):
    id: int
    name: str
    email: str | None
    mobile: str
    address: str
    profile_pic_url: str | None
    role: str
    is_active: bool


class StaffTokenBase(BaseModel):
    access_token: str
    token_type: str = "bearer"
    must_change_password: bool