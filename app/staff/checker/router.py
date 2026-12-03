from datetime import date
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.auth.deps import require_roles
from app.auth.models import User
from app.core.database import get_db
from app.staff.base_service import clean_optional, profile_fields
from app.staff.checker.models import CheckerProfile
from app.staff.checker.schemas import (
    CheckerProfileOut,
    CheckerStatusRequest,
)
from app.staff.checker.service import checker_service
from app.staff.inward.schemas import (
    AdminQCAnalyticsOut,
    AdminQCOverrideRequest,
    AdminQCReviewRequest,
    CheckerDashboardOut,
    CheckerQueueListResponse,
    QCAuditLogOut,
    QCStandardOut,
    QCStandardUpsertRequest,
    QualityCheckOut,
)
from app.staff.inward.service import inward_service

router = APIRouter(prefix="/staff/checker", tags=["Staff - Checker"])

CHECKER_OPS_ROLES = ("checker", "supervisor", "admin", "owner")
ADMIN_ROLES = ("admin", "owner")


def _out(profile: CheckerProfile) -> CheckerProfileOut:
    return CheckerProfileOut(**profile_fields(profile))


def _not_found(e: Exception) -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


def _bad_request(e: Exception) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


# ---------- Checker Operational Dashboard, Queue & History ----------
@router.get("/dashboard", response_model=CheckerDashboardOut)
def get_checker_dashboard(
    target_date: date | None = Query(default=None, alias="date", description="Optional date (YYYY-MM-DD)"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*CHECKER_OPS_ROLES)),
):
    """
    Quality Checker Dashboard:
    Returns total & daily QC counts, personal counts, pending Initial/Final QC queues,
    flagged/on-hold/rejected counts, and today's average moisture, ratio & bata.
    """
    return inward_service.get_checker_dashboard(db, current_user=current_user, target_date=target_date)


@router.get("/inward/list", response_model=CheckerQueueListResponse)
def list_qc_inward_queue(
    stage: str | None = Query(default=None, description="INITIAL_PENDING, FINAL_PENDING, COMPLETED, or FLAGGED"),
    search: str | None = Query(default=None, description="Search by gate_token, vehicle_number, driver, or mandi"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("checker", "supervisor", "accounts", "admin", "owner")),
):
    """
    Filterable list of trucks in the Quality Checker queue.
    """
    return inward_service.list_checker_queue(db, stage=stage, search=search, skip=skip, limit=limit)


@router.get("/history")
def get_checker_qc_history(
    inspector_id: int | None = Query(default=None, description="Admin/Owner can filter by inspector_id; checkers see their own"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("checker", "admin", "owner")),
):
    """
    Inspection history for the logged-in Checker (or any inspector when queried by Admin/Owner).
    """
    role_name = current_user.role.name if current_user.role else ""
    target_inspector = inspector_id if role_name in ("admin", "owner") else current_user.id
    items, total = inward_service.list_checker_history(db, inspector_id=target_inspector, skip=skip, limit=limit)
    return {"total": total, "items": items}


# ---------- Admin / Owner QC Standards, Analytics, Review & Override ----------
@router.get("/admin/standards", response_model=list[QCStandardOut])
def admin_list_qc_standards(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*ADMIN_ROLES)),
):
    return inward_service.list_qc_standards(db)


@router.put("/admin/standards", response_model=QCStandardOut)
def admin_upsert_qc_standard(
    data: QCStandardUpsertRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*ADMIN_ROLES)),
):
    return inward_service.upsert_qc_standard(db, data, current_user.id)


@router.get("/admin/analytics", response_model=AdminQCAnalyticsOut)
def admin_get_qc_analytics(
    target_date: date | None = Query(default=None, alias="date"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*ADMIN_ROLES)),
):
    return inward_service.get_admin_qc_analytics(db, target_date=target_date)


@router.get("/admin/flagged")
def admin_list_flagged_qc(
    review_status: str | None = Query(default=None, description="PENDING_ADMIN_REVIEW, ADMIN_APPROVED, RECHECK_REQUESTED, REJECTED"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*ADMIN_ROLES)),
):
    items, total = inward_service.list_flagged_qc_records(db, review_status=review_status, skip=skip, limit=limit)
    return {"total": total, "items": items}


@router.post("/admin/qc/{qc_id}/review", response_model=QualityCheckOut)
def admin_review_qc(
    qc_id: int,
    data: AdminQCReviewRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*ADMIN_ROLES)),
):
    try:
        rec = inward_service.admin_review_qc(db, qc_id, data, current_user.id)
        return inward_service.format_qc_out(rec)
    except LookupError as e:
        raise _not_found(e)


@router.patch("/admin/qc/{qc_id}/override", response_model=QualityCheckOut)
def admin_override_qc(
    qc_id: int,
    data: AdminQCOverrideRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*ADMIN_ROLES)),
):
    try:
        rec = inward_service.admin_override_qc(db, qc_id, data, current_user.id)
        return inward_service.format_qc_out(rec)
    except LookupError as e:
        raise _not_found(e)


@router.get("/admin/audit-logs", response_model=list[QCAuditLogOut])
def admin_get_qc_audit_logs(
    qc_id: int | None = Query(default=None),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*ADMIN_ROLES)),
):
    return inward_service.list_qc_audit_logs(db, qc_id=qc_id, skip=skip, limit=limit)


# ---------- Create (Owner / Admin) ----------
@router.post("/register", response_model=CheckerProfileOut, status_code=status.HTTP_201_CREATED)
def register(
    name: str = Form(...),
    email: str = Form(...),
    password: str = Form(..., min_length=8, max_length=72),
    mobile: str = Form(...),
    address: str = Form(...),
    profile_pic: UploadFile | None = File(default=None),
    db: Session = Depends(get_db),
    owner: User = Depends(require_roles(*ADMIN_ROLES)),
):
    if profile_pic is not None and not profile_pic.filename:
        profile_pic = None  # Swagger sometimes sends an empty file
    try:
        profile = checker_service.register(
            db,
            name=name,
            email=email,
            password=password,
            mobile=mobile,
            address=address,
            profile_pic=profile_pic,
            created_by=owner.id,
        )
    except ValueError as e:
        raise _bad_request(e)
    return _out(profile)


# ---------- Checker profile ----------
@router.get("/me", response_model=CheckerProfileOut)
def me(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("checker")),
):
    try:
        return _out(checker_service.get(db, user.id))
    except LookupError as e:
        raise _not_found(e)


# ---------- List (Owner / Admin) ----------
@router.get("", response_model=list[CheckerProfileOut])
def list_all(
    db: Session = Depends(get_db),
    owner: User = Depends(require_roles(*ADMIN_ROLES)),
):
    return [_out(p) for p in checker_service.list(db)]


# ---------- Get one, update, status, delete (Owner / Admin) ----------
@router.get("/{user_id}", response_model=CheckerProfileOut)
def get_one(
    user_id: int,
    db: Session = Depends(get_db),
    owner: User = Depends(require_roles(*ADMIN_ROLES)),
):
    try:
        return _out(checker_service.get(db, user_id))
    except LookupError as e:
        raise _not_found(e)


@router.patch("/{user_id}", response_model=CheckerProfileOut)
def update(
    user_id: int,
    name: str | None = Form(default=None),
    email: str | None = Form(default=None),
    mobile: str | None = Form(default=None),
    address: str | None = Form(default=None),
    password: str | None = Form(default=None),
    profile_pic: UploadFile | None = File(default=None),
    db: Session = Depends(get_db),
    owner: User = Depends(require_roles(*ADMIN_ROLES)),
):
    if profile_pic is not None and not profile_pic.filename:
        profile_pic = None
    try:
        profile = checker_service.update(
            db,
            user_id,
            name=clean_optional(name),
            email=clean_optional(email),
            mobile=clean_optional(mobile),
            address=clean_optional(address),
            password=clean_optional(password),
            profile_pic=profile_pic,
            updated_by=owner.id,
        )
    except LookupError as e:
        raise _not_found(e)
    except ValueError as e:
        raise _bad_request(e)
    return _out(profile)


@router.patch("/{user_id}/status", response_model=CheckerProfileOut)
def set_status(
    user_id: int,
    data: CheckerStatusRequest,
    db: Session = Depends(get_db),
    owner: User = Depends(require_roles(*ADMIN_ROLES)),
):
    try:
        return _out(checker_service.set_active(db, user_id, data.is_active, owner.id))
    except LookupError as e:
        raise _not_found(e)


@router.delete("/{user_id}")
def remove(
    user_id: int,
    db: Session = Depends(get_db),
    owner: User = Depends(require_roles(*ADMIN_ROLES)),
):
    try:
        checker_service.delete(db, user_id, deleted_by=owner.id)
    except LookupError as e:
        raise _not_found(e)
    return {"detail": "Checker deleted successfully"}