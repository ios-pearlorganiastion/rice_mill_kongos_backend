from datetime import date
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.auth.deps import require_roles
from app.auth.models import User
from app.core.database import get_db
from app.staff.base_service import clean_optional, profile_fields
from app.staff.supervisor.models import SupervisorProfile
from app.staff.supervisor.schemas import (
    SupervisorDashboardOut,
    SupervisorProfileOut,
    SupervisorStatusRequest,
)
from app.staff.supervisor.service import (
    get_supervisor_dashboard_summary,
    supervisor_service,
)

router = APIRouter(prefix="/staff/supervisor", tags=["Staff - Supervisor"])

ALLOWED_MANAGERS = ("owner", "admin", "hr")
SUPERVISOR_DASHBOARD_ROLES = ("supervisor", "admin", "owner")


def _out(profile: SupervisorProfile) -> SupervisorProfileOut:
    return SupervisorProfileOut(**profile_fields(profile))


def _not_found(e: Exception) -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


def _bad_request(e: Exception) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


# ---------- Supervisor Operational Dashboard ----------
@router.get("/dashboard", response_model=SupervisorDashboardOut)
def get_supervisor_dashboard(
    target_date: date | None = Query(
        default=None,
        alias="date",
        description="Optional date (YYYY-MM-DD) for daily counts (defaults to today UTC)",
    ),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*SUPERVISOR_DASHBOARD_ROLES)),
):
    """
    Supervisor Dashboard:
    Returns total & daily counts for Weighbridge records, Gate Guard entries,
    and Supervisor Mandi updates (including personal counts & pending queues).
    """
    return get_supervisor_dashboard_summary(
        db, current_user=current_user, target_date=target_date
    )


# ---------- Create / Register (Owner / Admin / HR) ----------
@router.post("/register", response_model=SupervisorProfileOut, status_code=status.HTTP_201_CREATED)
def register(
    name: str = Form(...),
    mobile: str = Form(...),
    address: str = Form(...),
    email: str | None = Form(default=None),
    profile_pic: UploadFile | None = File(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*ALLOWED_MANAGERS)),
):
    if profile_pic is not None and not profile_pic.filename:
        profile_pic = None
    try:
        profile = supervisor_service.register(
            db,
            name=name,
            mobile=mobile,
            address=address,
            email=clean_optional(email),
            profile_pic=profile_pic,
            created_by=current_user.id,
        )
    except ValueError as e:
        raise _bad_request(e)
    return _out(profile)


# ---------- Supervisor profile (Self) ----------
@router.get("/me", response_model=SupervisorProfileOut)
def me(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("supervisor")),
):
    try:
        return _out(supervisor_service.get(db, user.id))
    except LookupError as e:
        raise _not_found(e)


# ---------- List All (Owner / Admin / HR) ----------
@router.get("", response_model=list[SupervisorProfileOut])
def list_all(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*ALLOWED_MANAGERS)),
):
    return [_out(p) for p in supervisor_service.list(db)]


# ---------- Get one, update, status, delete (Owner / Admin / HR) ----------
@router.get("/{user_id}", response_model=SupervisorProfileOut)
def get_one(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*ALLOWED_MANAGERS)),
):
    try:
        return _out(supervisor_service.get(db, user_id))
    except LookupError as e:
        raise _not_found(e)


@router.patch("/{user_id}", response_model=SupervisorProfileOut)
def update(
    user_id: int,
    name: str | None = Form(default=None),
    email: str | None = Form(default=None),
    mobile: str | None = Form(default=None),
    address: str | None = Form(default=None),
    profile_pic: UploadFile | None = File(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*ALLOWED_MANAGERS)),
):
    if profile_pic is not None and not profile_pic.filename:
        profile_pic = None
    try:
        profile = supervisor_service.update(
            db,
            user_id,
            name=clean_optional(name),
            email=clean_optional(email),
            mobile=clean_optional(mobile),
            address=clean_optional(address),
            profile_pic=profile_pic,
            updated_by=current_user.id,
        )
    except LookupError as e:
        raise _not_found(e)
    except ValueError as e:
        raise _bad_request(e)
    return _out(profile)


@router.patch("/{user_id}/status", response_model=SupervisorProfileOut)
def set_status(
    user_id: int,
    data: SupervisorStatusRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*ALLOWED_MANAGERS)),
):
    try:
        return _out(supervisor_service.set_active(db, user_id, data.is_active, current_user.id))
    except LookupError as e:
        raise _not_found(e)


@router.delete("/{user_id}")
def remove(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*ALLOWED_MANAGERS)),
):
    try:
        supervisor_service.delete(db, user_id, deleted_by=current_user.id)
    except LookupError as e:
        raise _not_found(e)
    return {"detail": "Supervisor staff deleted successfully"}
