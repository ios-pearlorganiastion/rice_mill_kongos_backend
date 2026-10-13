from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.auth.deps import require_roles
from app.auth.models import User
from app.core.database import get_db
from app.core.security import create_access_token
from app.staff.base_service import clean_optional, profile_fields
from app.staff.gate_guard.models import GateGuardProfile
from app.staff.gate_guard.schemas import (
    GateGuardOtpLoginRequest,
    GateGuardProfileOut,
    GateGuardSendOtpRequest,
    GateGuardStatusRequest,
    GateGuardTokenResponse,
)
from app.staff.gate_guard.service import gate_guard_service

router = APIRouter(prefix="/staff/gate_guard", tags=["Staff - Gate Guard"])


def _out(profile: GateGuardProfile) -> GateGuardProfileOut:
    return GateGuardProfileOut(**profile_fields(profile))


def _not_found(e: Exception) -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


def _bad_request(e: Exception) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


# ---------- Create (Owner) ----------
@router.post("/register", response_model=GateGuardProfileOut, status_code=status.HTTP_201_CREATED)
def register(
    name: str = Form(...),
    mobile: str = Form(...),
    address: str = Form(...),
    email: str | None = Form(default=None),
    profile_pic: UploadFile | None = File(default=None),
    db: Session = Depends(get_db),
    owner: User = Depends(require_roles("owner")),
):
    if profile_pic is not None and not profile_pic.filename:
        profile_pic = None
    try:
        profile = gate_guard_service.register(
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


# ---------- Login via Mobile OTP (Gate Guard) ----------
@router.post("/login", response_model=GateGuardTokenResponse)
def login(data: GateGuardOtpLoginRequest, db: Session = Depends(get_db)):
    profile = gate_guard_service.authenticate_otp(db, data.mobile, data.otp)
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Mobile number ya OTP galat hai",
        )
    user = profile.user
    token = create_access_token(user.id, user.role.name)
    return GateGuardTokenResponse(
        access_token=token,
        must_change_password=user.must_change_password,
        profile=_out(profile),
    )


# ---------- Send / Request OTP (Gate Guard) ----------
@router.post("/send-otp")
def send_otp(data: GateGuardSendOtpRequest, db: Session = Depends(get_db)):
    try:
        otp = gate_guard_service.send_otp(db, data.mobile)
    except LookupError as e:
        raise _not_found(e)
    except ValueError as e:
        raise _bad_request(e)
    return {
        "detail": f"OTP successfully sent to {data.mobile}",
        "otp": otp,  # Development / testing convenience ke liye
    }


# ---------- Gate Guard apni profile ----------
@router.get("/me", response_model=GateGuardProfileOut)
def me(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("gate_guard")),
):
    try:
        return _out(gate_guard_service.get(db, user.id))
    except LookupError as e:
        raise _not_found(e)


# ---------- List All (Owner) ----------
@router.get("", response_model=list[GateGuardProfileOut])
def list_all(
    db: Session = Depends(get_db),
    owner: User = Depends(require_roles("owner")),
):
    return [_out(p) for p in gate_guard_service.list(db)]


# ---------- Get one, update, status, delete (Owner) ----------
@router.get("/{user_id}", response_model=GateGuardProfileOut)
def get_one(
    user_id: int,
    db: Session = Depends(get_db),
    owner: User = Depends(require_roles("owner")),
):
    try:
        return _out(gate_guard_service.get(db, user_id))
    except LookupError as e:
        raise _not_found(e)


@router.patch("/{user_id}", response_model=GateGuardProfileOut)
def update(
    user_id: int,
    name: str | None = Form(default=None),
    email: str | None = Form(default=None),
    mobile: str | None = Form(default=None),
    address: str | None = Form(default=None),
    profile_pic: UploadFile | None = File(default=None),
    db: Session = Depends(get_db),
    owner: User = Depends(require_roles("owner")),
):
    if profile_pic is not None and not profile_pic.filename:
        profile_pic = None
    try:
        profile = gate_guard_service.update(
            db,
            user_id,
            name=clean_optional(name),
            email=clean_optional(email),
            mobile=clean_optional(mobile),
            address=clean_optional(address),
            profile_pic=profile_pic,
            updated_by=owner.id,
        )
    except LookupError as e:
        raise _not_found(e)
    except ValueError as e:
        raise _bad_request(e)
    return _out(profile)


@router.patch("/{user_id}/status", response_model=GateGuardProfileOut)
def set_status(
    user_id: int,
    data: GateGuardStatusRequest,
    db: Session = Depends(get_db),
    owner: User = Depends(require_roles("owner")),
):
    try:
        return _out(gate_guard_service.set_active(db, user_id, data.is_active, owner.id))
    except LookupError as e:
        raise _not_found(e)


@router.delete("/{user_id}")
def remove(
    user_id: int,
    db: Session = Depends(get_db),
    owner: User = Depends(require_roles("owner")),
):
    try:
        gate_guard_service.delete(db, user_id, deleted_by=owner.id)
    except LookupError as e:
        raise _not_found(e)
    return {"detail": "Gate Guard delete ho gaya"}
