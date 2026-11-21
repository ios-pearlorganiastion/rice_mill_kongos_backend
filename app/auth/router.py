from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.auth import service
from app.auth.deps import get_current_user
from app.auth.models import User
from app.auth.schemas import (
    EmailLoginRequest,
    EmailLoginResponse,
    LoginRequest,
    SendOtpRequest,
    SendOtpResponse,
    TokenResponse,
    UserOut,
    UserProfileOut,
    VerifyOtpRequest,
)
from app.core.database import get_db
from app.core.security import create_access_token

router = APIRouter(prefix="/auth", tags=["Auth"])


@router.post(
    "/login",
    response_model=EmailLoginResponse,
    summary="Login with Email & Password (Sends 6-digit OTP to Email)",
    description="Validates email and password across all mill roles. Upon verification, generates a 6-digit random OTP and dispatches it to user's email via Brevo SMTP.",
)
def login(data: EmailLoginRequest, db: Session = Depends(get_db)):
    try:
        otp, user = service.login_and_send_email_otp(
            db, email=data.email, password=data.password, expected_role=data.role
        )
    except LookupError as e:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(e))
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

    return EmailLoginResponse(
        detail=f"Verification code successfully sent to {user.email}",
        email=user.email,
        role=user.role.name,
        role_display=user.role.display_name or user.role.name,
    )


@router.post("/direct-login", response_model=TokenResponse, include_in_schema=False)
def direct_login(data: LoginRequest, db: Session = Depends(get_db)):
    username = data.username or data.email or ""
    try:
        user = service.authenticate(db, username, data.password, expected_role=data.role)
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))

    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
        )
    profile = service.get_profile_by_user(db, user)
    token = create_access_token(user.id, user.role.name)
    user_out = UserOut(
        id=user.id,
        username=user.username,
        full_name=user.full_name,
        email=user.email,
        mobile=user.mobile,
        role=user.role.name,
        role_display=user.role.display_name,
        is_active=user.is_active,
    )
    profile_out = UserProfileOut(**service.format_user_profile(user, profile))
    return TokenResponse(
        access_token=token,
        token_type="bearer",
        role=user.role.name,
        role_display=user.role.display_name,
        must_change_password=user.must_change_password,
        user=user_out,
        profile=profile_out,
    )


@router.post(
    "/send-otp",
    response_model=SendOtpResponse,
    summary="Send OTP (Mobile) - Legacy fallback",
    description="Sends OTP to user mobile. Access token is NOT generated here; it is only generated during OTP verification.",
)
def send_otp(data: SendOtpRequest, db: Session = Depends(get_db)):
    try:
        otp, user = service.send_otp(db, data.mobile, expected_role=data.role)
    except LookupError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

    return SendOtpResponse(
        detail=f"OTP successfully sent to {data.mobile.strip()}",
        mobile=data.mobile.strip(),
        role=user.role.name,
        role_display=user.role.display_name or user.role.name,
        otp=otp,
    )


@router.post(
    "/verify-otp",
    response_model=TokenResponse,
    operation_id="verify_otp",
    summary="Verify Email or Mobile OTP & Issue Access Token (All Roles)",
    description="Verifies the 6-digit OTP submitted by user and generates the JWT access token upon successful authentication.",
)
@router.post("/login-otp", response_model=TokenResponse, operation_id="login_otp_hyphen", include_in_schema=False)
@router.post("/login/otp", response_model=TokenResponse, operation_id="login_otp_slash", include_in_schema=False)
def verify_otp(data: VerifyOtpRequest, db: Session = Depends(get_db)):
    try:
        user, profile = service.authenticate_otp(
            db, mobile=data.mobile, otp=data.otp, email=data.email, expected_role=data.role
        )
    except LookupError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        detail = str(e)
        status_code = (
            status.HTTP_401_UNAUTHORIZED
            if "OTP" in detail or "Incorrect" in detail
            else status.HTTP_400_BAD_REQUEST
        )
        raise HTTPException(status_code=status_code, detail=detail)

    token = create_access_token(user.id, user.role.name)
    user_out = UserOut(
        id=user.id,
        username=user.username,
        full_name=user.full_name,
        email=user.email,
        mobile=user.mobile,
        role=user.role.name,
        role_display=user.role.display_name,
        is_active=user.is_active,
    )
    profile_out = UserProfileOut(**service.format_user_profile(user, profile))
    return TokenResponse(
        access_token=token,
        token_type="bearer",
        role=user.role.name,
        role_display=user.role.display_name,
        must_change_password=user.must_change_password,
        user=user_out,
        profile=profile_out,
    )


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return UserOut(
        id=user.id,
        username=user.username,
        full_name=user.full_name,
        email=user.email,
        mobile=user.mobile,
        role=user.role.name,
        role_display=user.role.display_name,
        is_active=user.is_active,
    )