from pydantic import BaseModel


class LoginRequest(BaseModel):
    username: str
    password: str


class OtpLoginRequest(BaseModel):
    mobile: str
    otp: str


class SendOtpRequest(BaseModel):
    mobile: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str
    must_change_password: bool


class UserOut(BaseModel):
    id: int
    username: str
    full_name: str
    email: str | None = None
    mobile: str | None = None
    role: str
    is_active: bool