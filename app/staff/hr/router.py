from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.auth.deps import require_roles
from app.auth.models import User
from app.core.database import get_db
from app.staff.base_schemas import StaffStatusRequest
from app.staff.base_service import clean_optional, profile_fields
from app.staff.hr.models import HRProfile
from app.staff.hr.schemas import (
    HRProfileOut,
    HRStatusRequest,
    MasterStaffListItem,
    StaffHireCreate,
    StaffHireOut,
    UniversalStaffStatusOut,
)
from app.staff.hr.service import hr_management_service, hr_service

router = APIRouter(prefix="/staff/hr", tags=["Staff - HR"])


def _out(profile: HRProfile) -> HRProfileOut:
    return HRProfileOut(**profile_fields(profile))


def _not_found(e: Exception) -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


def _bad_request(e: Exception) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


# ========================================================
# Centralized HR Hiring & Staff Management
# ========================================================

@router.post("/hire", response_model=StaffHireOut, status_code=status.HTTP_201_CREATED)
def hire_employee(
    role: str = Form(..., description="Role key: weighbridge, gate_guard, supervisor, godown_incharge, checker, accounts, packaging, sales_dispatch_incharge"),
    name: str = Form(...),
    mobile: str = Form(...),
    address: str = Form(...),
    email: str | None = Form(default=None),
    password: str | None = Form(default=None),
    profile_pic: UploadFile | None = File(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("owner", "admin", "hr")),
):
    """
    Centralized hiring endpoint for HR/Owner/Admin (Multipart Form).
    Auto-provisions user account and role profile.
    """
    if profile_pic is not None and not profile_pic.filename:
        profile_pic = None
    data = StaffHireCreate(
        role=role,
        name=name,
        mobile=mobile,
        address=address,
        email=clean_optional(email),
        password=clean_optional(password),
    )
    try:
        return hr_management_service.hire_staff(db, data, profile_pic, current_user.id)
    except ValueError as e:
        raise _bad_request(e)


@router.post("/hire-json", response_model=StaffHireOut, status_code=status.HTTP_201_CREATED)
def hire_employee_json(
    data: StaffHireCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("owner", "admin", "hr")),
):
    """
    Centralized hiring endpoint for HR/Owner/Admin (JSON payload).
    """
    try:
        return hr_management_service.hire_staff(db, data, None, current_user.id)
    except ValueError as e:
        raise _bad_request(e)


@router.get("/all")
def list_all_employees(
    role: str | None = Query(default=None, description="Filter by role name e.g. weighbridge, gate_guard, supervisor"),
    is_active: bool | None = Query(default=None, description="Filter by active status"),
    search: str | None = Query(default=None, description="Search by name, mobile, email, username"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("owner", "admin", "hr")),
):
    """
    Master list of all staff across all departments for HR management.
    """
    items, total = hr_management_service.list_all_staff(
        db, role_filter=role, status_filter=is_active, search=search, skip=skip, limit=limit
    )
    return {"total": total, "items": items}


@router.patch("/status/{user_id}", response_model=UniversalStaffStatusOut)
def toggle_staff_status(
    user_id: int,
    data: StaffStatusRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("owner", "admin", "hr")),
):
    """
    Universal Single Status Toggle (Kill-Switch) for HR, Admin, and Owner.
    Activates or deactivates any staff member across all 8 mill roles by user_id.
    """
    try:
        return hr_management_service.set_staff_status(
            db=db,
            user_id=user_id,
            is_active=data.is_active,
            updated_by=current_user.id,
        )
    except LookupError as e:
        raise _not_found(e)
    except ValueError as e:
        raise _bad_request(e)


# ---------- Create (Owner) ----------
@router.post("/register", response_model=HRProfileOut, status_code=status.HTTP_201_CREATED)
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
        profile = hr_service.register(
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


# ---------- HR profile ----------
@router.get("/me", response_model=HRProfileOut)
def me(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("hr")),
):
    try:
        return _out(hr_service.get(db, user.id))
    except LookupError as e:
        raise _not_found(e)


# ---------- List All (Owner) ----------
@router.get("", response_model=list[HRProfileOut])
def list_all(
    db: Session = Depends(get_db),
    owner: User = Depends(require_roles("owner")),
):
    return [_out(p) for p in hr_service.list(db)]


# ---------- Get one, update, status, delete (Owner) ----------
@router.get("/{user_id}", response_model=HRProfileOut)
def get_one(
    user_id: int,
    db: Session = Depends(get_db),
    owner: User = Depends(require_roles("owner")),
):
    try:
        return _out(hr_service.get(db, user_id))
    except LookupError as e:
        raise _not_found(e)


@router.patch("/{user_id}", response_model=HRProfileOut)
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
        profile = hr_service.update(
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


@router.patch("/{user_id}/status", response_model=HRProfileOut)
def set_status(
    user_id: int,
    data: HRStatusRequest,
    db: Session = Depends(get_db),
    owner: User = Depends(require_roles("owner")),
):
    try:
        return _out(hr_service.set_active(db, user_id, data.is_active, owner.id))
    except LookupError as e:
        raise _not_found(e)


@router.delete("/{user_id}")
def remove(
    user_id: int,
    db: Session = Depends(get_db),
    owner: User = Depends(require_roles("owner")),
):
    try:
        hr_service.delete(db, user_id, deleted_by=owner.id)
    except LookupError as e:
        raise _not_found(e)
    return {"detail": "HR deleted successfully"}
