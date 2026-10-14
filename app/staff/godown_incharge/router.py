from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.auth.deps import require_roles
from app.auth.models import User
from app.core.database import get_db
from app.core.security import create_access_token
from app.staff.base_service import clean_optional, profile_fields
from app.staff.godown_incharge.models import GodownInchargeProfile
from app.staff.godown_incharge.schemas import (
    GodownInchargeOtpLoginRequest,
    GodownInchargeProfileOut,
    GodownInchargeSendOtpRequest,
    GodownInchargeStatusRequest,
    GodownInchargeTokenResponse,
)
from app.staff.godown_incharge.service import godown_incharge_service

router = APIRouter(prefix="/staff/godown_incharge", tags=["Staff - Godown Incharge"])


def _out(profile: GodownInchargeProfile) -> GodownInchargeProfileOut:
    return GodownInchargeProfileOut(**profile_fields(profile))


def _not_found(e: Exception) -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


def _bad_request(e: Exception) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


# ---------- Create (Owner) ----------
@router.post("/register", response_model=GodownInchargeProfileOut, status_code=status.HTTP_201_CREATED)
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
        profile = godown_incharge_service.register(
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


# ---------- Login via Mobile OTP (Godown Incharge) ----------
@router.post("/login", response_model=GodownInchargeTokenResponse)
def login(data: GodownInchargeOtpLoginRequest, db: Session = Depends(get_db)):
    profile = godown_incharge_service.authenticate_otp(db, data.mobile, data.otp)
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect mobile number or OTP",
        )
    user = profile.user
    token = create_access_token(user.id, user.role.name)
    return GodownInchargeTokenResponse(
        access_token=token,
        must_change_password=user.must_change_password,
        profile=_out(profile),
    )


# ---------- Send / Request OTP (Godown Incharge) ----------
@router.post("/send-otp")
def send_otp(data: GodownInchargeSendOtpRequest, db: Session = Depends(get_db)):
    try:
        otp = godown_incharge_service.send_otp(db, data.mobile)
    except LookupError as e:
        raise _not_found(e)
    except ValueError as e:
        raise _bad_request(e)
    return {
        "detail": f"OTP successfully sent to {data.mobile}",
        "otp": otp,  # For development / testing convenience
    }


# ---------- Godown Incharge profile ----------
@router.get("/me", response_model=GodownInchargeProfileOut)
def me(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("godown_incharge")),
):
    try:
        return _out(godown_incharge_service.get(db, user.id))
    except LookupError as e:
        raise _not_found(e)


# ---------- List All (Owner) ----------
@router.get("", response_model=list[GodownInchargeProfileOut])
def list_all(
    db: Session = Depends(get_db),
    owner: User = Depends(require_roles("owner")),
):
    return [_out(p) for p in godown_incharge_service.list(db)]


# ---------- Get one, update, status, delete (Owner) ----------
@router.get("/{user_id}", response_model=GodownInchargeProfileOut)
def get_one(
    user_id: int,
    db: Session = Depends(get_db),
    owner: User = Depends(require_roles("owner")),
):
    try:
        return _out(godown_incharge_service.get(db, user_id))
    except LookupError as e:
        raise _not_found(e)


@router.patch("/{user_id}", response_model=GodownInchargeProfileOut)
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
        profile = godown_incharge_service.update(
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


@router.patch("/{user_id}/status", response_model=GodownInchargeProfileOut)
def set_status(
    user_id: int,
    data: GodownInchargeStatusRequest,
    db: Session = Depends(get_db),
    owner: User = Depends(require_roles("owner")),
):
    try:
        return _out(godown_incharge_service.set_active(db, user_id, data.is_active, owner.id))
    except LookupError as e:
        raise _not_found(e)


@router.delete("/{user_id}")
def remove(
    user_id: int,
    db: Session = Depends(get_db),
    owner: User = Depends(require_roles("owner")),
):
    try:
        godown_incharge_service.delete(db, user_id, deleted_by=owner.id)
    except LookupError as e:
        raise _not_found(e)
    return {"detail": "Godown Incharge deleted successfully"}
