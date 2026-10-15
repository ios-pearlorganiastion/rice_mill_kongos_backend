from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.auth.deps import require_roles
from app.auth.models import User
from app.core.database import get_db
from app.core.security import create_access_token
from app.staff.accounts.models import AccountsProfile
from app.staff.accounts.schemas import (
    AccountsOtpLoginRequest,
    AccountsProfileOut,
    AccountsSendOtpRequest,
    AccountsStatusRequest,
    AccountsTokenResponse,
    AccountsVerifyOtpRequest,
)
from app.staff.accounts.service import accounts_service
from app.staff.base_service import clean_optional, profile_fields

router = APIRouter(prefix="/staff/accounts", tags=["Staff - Accounts"])


def _out(profile: AccountsProfile) -> AccountsProfileOut:
    return AccountsProfileOut(**profile_fields(profile))


def _not_found(e: Exception) -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


def _bad_request(e: Exception) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


# ---------- Create / Register (Admin / Owner) ----------
@router.post("/register", response_model=AccountsProfileOut, status_code=status.HTTP_201_CREATED)
def register(
    name: str = Form(...),
    mobile: str = Form(...),
    address: str = Form(...),
    email: str | None = Form(default=None),
    profile_pic: UploadFile | None = File(default=None),
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("admin", "owner")),
):
    if profile_pic is not None and not profile_pic.filename:
        profile_pic = None
    try:
        profile = accounts_service.register(
            db,
            name=name,
            mobile=mobile,
            address=address,
            email=clean_optional(email),
            profile_pic=profile_pic,
            created_by=admin.id,
        )
    except ValueError as e:
        raise _bad_request(e)
    return _out(profile)


# ---------- Send / Request OTP (Accounts) ----------
@router.post("/send-otp")
def send_otp(data: AccountsSendOtpRequest, db: Session = Depends(get_db)):
    try:
        otp = accounts_service.send_otp(db, data.mobile)
    except LookupError as e:
        raise _not_found(e)
    except ValueError as e:
        raise _bad_request(e)
    return {
        "detail": f"OTP successfully sent to {data.mobile}",
        "otp": otp,  # For development / testing convenience
    }


# ---------- Verify OTP / Login (Accounts) ----------
@router.post("/verify-otp", response_model=AccountsTokenResponse)
@router.post("/login", response_model=AccountsTokenResponse)
def verify_otp(data: AccountsVerifyOtpRequest, db: Session = Depends(get_db)):
    profile = accounts_service.authenticate_otp(db, data.mobile, data.otp)
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect mobile number or OTP",
        )
    user = profile.user
    token = create_access_token(user.id, user.role.name)
    return AccountsTokenResponse(
        access_token=token,
        must_change_password=user.must_change_password,
        profile=_out(profile),
    )


# ---------- Accounts profile (Self) ----------
@router.get("/me", response_model=AccountsProfileOut)
def me(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("accounts")),
):
    try:
        return _out(accounts_service.get(db, user.id))
    except LookupError as e:
        raise _not_found(e)


# ---------- List All (Admin / Owner) ----------
@router.get("", response_model=list[AccountsProfileOut])
def list_all(
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("admin", "owner")),
):
    return [_out(p) for p in accounts_service.list(db)]


# ---------- Get one, update, status, delete (Admin / Owner) ----------
@router.get("/{user_id}", response_model=AccountsProfileOut)
def get_one(
    user_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("admin", "owner")),
):
    try:
        return _out(accounts_service.get(db, user_id))
    except LookupError as e:
        raise _not_found(e)


@router.patch("/{user_id}", response_model=AccountsProfileOut)
def update(
    user_id: int,
    name: str | None = Form(default=None),
    email: str | None = Form(default=None),
    mobile: str | None = Form(default=None),
    address: str | None = Form(default=None),
    profile_pic: UploadFile | None = File(default=None),
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("admin", "owner")),
):
    if profile_pic is not None and not profile_pic.filename:
        profile_pic = None
    try:
        profile = accounts_service.update(
            db,
            user_id,
            name=clean_optional(name),
            email=clean_optional(email),
            mobile=clean_optional(mobile),
            address=clean_optional(address),
            password=None,
            profile_pic=profile_pic,
            updated_by=admin.id,
        )
    except LookupError as e:
        raise _not_found(e)
    except ValueError as e:
        raise _bad_request(e)
    return _out(profile)


@router.patch("/{user_id}/status", response_model=AccountsProfileOut)
def set_status(
    user_id: int,
    data: AccountsStatusRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("admin", "owner")),
):
    try:
        return _out(accounts_service.set_active(db, user_id, data.is_active, admin.id))
    except LookupError as e:
        raise _not_found(e)


@router.delete("/{user_id}")
def remove(
    user_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("admin", "owner")),
):
    try:
        accounts_service.delete(db, user_id, deleted_by=admin.id)
    except LookupError as e:
        raise _not_found(e)
    return {"detail": "Accounts staff deleted successfully"}
