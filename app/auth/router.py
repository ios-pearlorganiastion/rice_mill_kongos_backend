from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.auth import service
from app.auth.deps import get_current_user
from app.auth.models import User
from app.auth.schemas import (
    LoginRequest,
    OtpLoginRequest,
    SendOtpRequest,
    TokenResponse,
    UserOut,
)
from app.core.database import get_db
from app.core.security import create_access_token

router = APIRouter(prefix="/auth", tags=["Auth"])


@router.post("/login", response_model=TokenResponse)
def login(data: LoginRequest, db: Session = Depends(get_db)):
    user = service.authenticate(db, data.username, data.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
        )
    token = create_access_token(user.id, user.role.name)
    return TokenResponse(
        access_token=token,
        role=user.role.name,
        must_change_password=user.must_change_password,
    )


@router.post("/send-otp")
def send_otp(data: SendOtpRequest, db: Session = Depends(get_db)):
    try:
        otp = service.send_otp(db, data.mobile)
    except LookupError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    return {
        "detail": f"OTP successfully sent to {data.mobile}",
        "otp": otp,  # For development / testing convenience
    }


@router.post("/login/otp", response_model=TokenResponse)
@router.post("/login-otp", response_model=TokenResponse)
def login_otp(data: OtpLoginRequest, db: Session = Depends(get_db)):
    user = service.authenticate_otp(db, data.mobile, data.otp)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect mobile number or OTP",
        )
    token = create_access_token(user.id, user.role.name)
    return TokenResponse(
        access_token=token,
        role=user.role.name,
        must_change_password=user.must_change_password,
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
        is_active=user.is_active,
    )