from pydantic import BaseModel


class LoginRequest(BaseModel):
    email: str | None = None
    username: str | None = None
    password: str
    role: str | None = None


class EmailLoginRequest(BaseModel):
    email: str
    password: str
    role: str | None = None


class EmailLoginResponse(BaseModel):
    detail: str
    email: str
    role: str
    role_display: str
    otp: str | None = None


class SendOtpRequest(BaseModel):
    mobile: str
    role: str | None = None


class SendOtpResponse(BaseModel):
    detail: str
    mobile: str
    role: str
    role_display: str
    otp: str | None = None


class VerifyOtpRequest(BaseModel):
    email: str | None = None
    mobile: str | None = None
    otp: str
    role: str | None = None



class OtpLoginRequest(VerifyOtpRequest):
    pass


class UserProfileOut(BaseModel):
    id: int
    name: str
    email: str | None = None
    mobile: str | None = None
    address: str | None = None
    profile_pic_url: str | None = None
    role: str
    role_display: str | None = None
    is_active: bool


class UserOut(BaseModel):
    id: int
    username: str
    full_name: str
    email: str | None = None
    mobile: str | None = None
    role: str
    role_display: str | None = None
    is_active: bool


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str
    role_display: str | None = None
    must_change_password: bool
    user: UserOut | None = None
    profile: UserProfileOut | None = None