from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.auth.deps import require_roles
from app.auth.models import User
from app.core.database import get_db
from app.core.security import create_access_token
from app.staff.base_service import clean_optional, profile_fields
from app.staff.sales_dispatch_incharge.models import SalesDispatchInchargeProfile
from app.staff.sales_dispatch_incharge.schemas import (
    SalesDispatchInchargeOtpLoginRequest,
    SalesDispatchInchargeProfileOut,
    SalesDispatchInchargeSendOtpRequest,
    SalesDispatchInchargeStatusRequest,
    SalesDispatchInchargeTokenResponse,
    SalesDispatchInchargeVerifyOtpRequest,
)
from app.staff.sales_dispatch_incharge.service import sales_dispatch_incharge_service

router = APIRouter(prefix="/staff/sales_dispatch_incharge", tags=["Staff - Sales & Dispatch Incharge"])


def _out(profile: SalesDispatchInchargeProfile) -> SalesDispatchInchargeProfileOut:
    return SalesDispatchInchargeProfileOut(**profile_fields(profile))


def _not_found(e: Exception) -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


def _bad_request(e: Exception) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


# ---------- Create / Register (Owner) ----------
@router.post("/register", response_model=SalesDispatchInchargeProfileOut, status_code=status.HTTP_201_CREATED)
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
        profile = sales_dispatch_incharge_service.register(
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


# ---------- Send / Request OTP (Sales & Dispatch Incharge) ----------
@router.post("/send-otp")
def send_otp(data: SalesDispatchInchargeSendOtpRequest, db: Session = Depends(get_db)):
    try:
        otp = sales_dispatch_incharge_service.send_otp(db, data.mobile)
    except LookupError as e:
        raise _not_found(e)
    except ValueError as e:
        raise _bad_request(e)
    return {
        "detail": f"OTP successfully sent to {data.mobile}",
        "otp": otp,  # For development / testing convenience
    }


# ---------- Verify OTP / Login (Sales & Dispatch Incharge) ----------
@router.post("/verify-otp", response_model=SalesDispatchInchargeTokenResponse)
@router.post("/login", response_model=SalesDispatchInchargeTokenResponse)
def verify_otp(data: SalesDispatchInchargeVerifyOtpRequest, db: Session = Depends(get_db)):
    profile = sales_dispatch_incharge_service.authenticate_otp(db, data.mobile, data.otp)
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect mobile number or OTP",
        )
    user = profile.user
    token = create_access_token(user.id, user.role.name)
    return SalesDispatchInchargeTokenResponse(
        access_token=token,
        must_change_password=user.must_change_password,
        profile=_out(profile),
    )


# ---------- Sales & Dispatch Incharge profile (Self) ----------
@router.get("/me", response_model=SalesDispatchInchargeProfileOut)
def me(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("sales_dispatch_incharge")),
):
    try:
        return _out(sales_dispatch_incharge_service.get(db, user.id))
    except LookupError as e:
        raise _not_found(e)


# ---------- List All (Owner) ----------
@router.get("", response_model=list[SalesDispatchInchargeProfileOut])
def list_all(
    db: Session = Depends(get_db),
    owner: User = Depends(require_roles("owner", "admin")),
):
    return [_out(p) for p in sales_dispatch_incharge_service.list(db)]


# ---------- Get one, update, status, delete (Owner) ----------
@router.get("/{user_id}", response_model=SalesDispatchInchargeProfileOut)
def get_one(
    user_id: int,
    db: Session = Depends(get_db),
    owner: User = Depends(require_roles("owner", "admin")),
):
    try:
        return _out(sales_dispatch_incharge_service.get(db, user_id))
    except LookupError as e:
        raise _not_found(e)


@router.patch("/{user_id}", response_model=SalesDispatchInchargeProfileOut)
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
        profile = sales_dispatch_incharge_service.update(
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


@router.patch("/{user_id}/status", response_model=SalesDispatchInchargeProfileOut)
def set_status(
    user_id: int,
    data: SalesDispatchInchargeStatusRequest,
    db: Session = Depends(get_db),
    owner: User = Depends(require_roles("owner", "admin")),
):
    try:
        return _out(sales_dispatch_incharge_service.set_active(db, user_id, data.is_active, owner.id))
    except LookupError as e:
        raise _not_found(e)


@router.delete("/{user_id}")
def remove(
    user_id: int,
    db: Session = Depends(get_db),
    owner: User = Depends(require_roles("owner", "admin")),
):
    try:
        sales_dispatch_incharge_service.delete(db, user_id, deleted_by=owner.id)
    except LookupError as e:
        raise _not_found(e)
    return {"detail": "Sales & Dispatch Incharge deleted successfully"}
