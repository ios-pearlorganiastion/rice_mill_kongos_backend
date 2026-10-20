from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.auth.deps import require_roles
from app.auth.models import User
from app.core.database import get_db
from app.core.security import create_access_token
from app.staff.base_service import clean_optional, profile_fields
from app.staff.weighbridge.models import WeighbridgeProfile
from app.staff.weighbridge.schemas import (
    WeighbridgeOtpLoginRequest,
    WeighbridgeProfileOut,
    WeighbridgeSendOtpRequest,
    WeighbridgeStatusRequest,
    WeighbridgeTokenResponse,
    WeighbridgeVerifyOtpRequest,
)
from app.staff.weighbridge.service import weighbridge_service

router = APIRouter(prefix="/staff/weighbridge", tags=["Staff - Weighbridge"])


def _out(profile: WeighbridgeProfile) -> WeighbridgeProfileOut:
    return WeighbridgeProfileOut(**profile_fields(profile))


def _not_found(e: Exception) -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


def _bad_request(e: Exception) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


# ---------- Create / Register (Owner / Admin) ----------
@router.post("/register", response_model=WeighbridgeProfileOut, status_code=status.HTTP_201_CREATED)
def register(
    name: str = Form(...),
    mobile: str = Form(...),
    address: str = Form(...),
    email: str | None = Form(default=None),
    profile_pic: UploadFile | None = File(default=None),
    db: Session = Depends(get_db),
    owner: User = Depends(require_roles("owner", "admin")),
):
    if profile_pic is not None and not profile_pic.filename:
        profile_pic = None
    try:
        profile = weighbridge_service.register(
            db,
            name=name,
            mobile=mobile,
            address=address,
            email=clean_optional(email),
            profile_pic=profile_pic,
            created_by=owner.id,
        )
    except ValueError as e:
        raise _bad_request(e)
    return _out(profile)


# ---------- Send / Request OTP (Weighbridge) ----------
@router.post("/send-otp")
def send_otp(data: WeighbridgeSendOtpRequest, db: Session = Depends(get_db)):
    try:
        otp = weighbridge_service.send_otp(db, data.mobile)
    except LookupError as e:
        raise _not_found(e)
    except ValueError as e:
        raise _bad_request(e)
    return {
        "detail": f"OTP successfully sent to {data.mobile}",
        "otp": otp,  # For development / testing convenience
    }


# ---------- Verify OTP / Login (Weighbridge) ----------
@router.post("/verify-otp", response_model=WeighbridgeTokenResponse)
@router.post("/login", response_model=WeighbridgeTokenResponse)
def verify_otp(data: WeighbridgeVerifyOtpRequest, db: Session = Depends(get_db)):
    profile = weighbridge_service.authenticate_otp(db, data.mobile, data.otp)
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect mobile number or OTP",
        )
    user = profile.user
    token = create_access_token(user.id, user.role.name)
    return WeighbridgeTokenResponse(
        access_token=token,
        must_change_password=user.must_change_password,
        profile=_out(profile),
    )


# ---------- Weighbridge profile (Self) ----------
@router.get("/me", response_model=WeighbridgeProfileOut)
def me(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("weighbridge")),
):
    try:
        return _out(weighbridge_service.get(db, user.id))
    except LookupError as e:
        raise _not_found(e)


# ---------- List All (Owner / Admin) ----------
@router.get("", response_model=list[WeighbridgeProfileOut])
def list_all(
    db: Session = Depends(get_db),
    owner: User = Depends(require_roles("owner", "admin")),
):
    return [_out(p) for p in weighbridge_service.list(db)]


# ---------- Get one, update, status, delete (Owner / Admin) ----------
@router.get("/{user_id}", response_model=WeighbridgeProfileOut)
def get_one(
    user_id: int,
    db: Session = Depends(get_db),
    owner: User = Depends(require_roles("owner", "admin")),
):
    try:
        return _out(weighbridge_service.get(db, user_id))
    except LookupError as e:
        raise _not_found(e)


@router.patch("/{user_id}", response_model=WeighbridgeProfileOut)
def update(
    user_id: int,
    name: str | None = Form(default=None),
    email: str | None = Form(default=None),
    mobile: str | None = Form(default=None),
    address: str | None = Form(default=None),
    profile_pic: UploadFile | None = File(default=None),
    db: Session = Depends(get_db),
    owner: User = Depends(require_roles("owner", "admin")),
):
    if profile_pic is not None and not profile_pic.filename:
        profile_pic = None
    try:
        profile = weighbridge_service.update(
            db,
            user_id,
            name=clean_optional(name),
            email=clean_optional(email),
            mobile=clean_optional(mobile),
            address=clean_optional(address),
            password=None,
            profile_pic=profile_pic,
            updated_by=owner.id,
        )
    except LookupError as e:
        raise _not_found(e)
    except ValueError as e:
        raise _bad_request(e)
    return _out(profile)


@router.patch("/{user_id}/status", response_model=WeighbridgeProfileOut)
def set_status(
    user_id: int,
    data: WeighbridgeStatusRequest,
    db: Session = Depends(get_db),
    owner: User = Depends(require_roles("owner", "admin")),
):
    try:
        return _out(weighbridge_service.set_active(db, user_id, data.is_active, owner.id))
    except LookupError as e:
        raise _not_found(e)


@router.delete("/{user_id}")
def remove(
    user_id: int,
    db: Session = Depends(get_db),
    owner: User = Depends(require_roles("owner", "admin")),
):
    try:
        weighbridge_service.delete(db, user_id, deleted_by=owner.id)
    except LookupError as e:
        raise _not_found(e)
    return {"detail": "Weighbridge staff deleted successfully"}
