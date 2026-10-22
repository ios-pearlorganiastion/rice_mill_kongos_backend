from datetime import datetime
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.auth.deps import require_roles
from app.auth.models import User
from app.core.database import get_db
from app.core.security import create_access_token
from app.staff.base_service import clean_optional, profile_fields
from app.staff.gate_guard.models import GateInwardEntry
from app.staff.weighbridge.models import WeighbridgeProfile, WeighmentRecord
from app.staff.weighbridge.schemas import (
    DiscrepancyReviewRequest,
    GrossWeighmentCreate,
    PendingWeighmentQueueItem,
    TareWeighmentCreate,
    WeighbridgeLookupOut,
    WeighbridgeOtpLoginRequest,
    WeighbridgeProfileOut,
    WeighbridgeSendOtpRequest,
    WeighbridgeSlipOut,
    WeighbridgeStatusRequest,
    WeighbridgeTokenResponse,
    WeighbridgeVerifyOtpRequest,
    WeighmentRecordOut,
)
from app.staff.weighbridge.service import weighbridge_service, weighment_service

router = APIRouter(prefix="/staff/weighbridge", tags=["Staff - Weighbridge"])

OPERATIONAL_ROLES = (
    "weighbridge",
    "gate_guard",
    "checker",
    "godown_incharge",
    "accounts",
    "admin",
    "owner",
)
WEIGHBRIDGE_OPERATOR_ROLES = ("weighbridge", "admin", "owner")


def _out(profile: WeighbridgeProfile) -> WeighbridgeProfileOut:
    return WeighbridgeProfileOut(**profile_fields(profile))


def _not_found(e: Exception) -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


def _bad_request(e: Exception) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


def _record_out(db: Session, record: WeighmentRecord) -> WeighmentRecordOut:
    gross_op_name = None
    if record.gross_operator_id:
        guser = db.query(User).filter(User.id == record.gross_operator_id).first()
        if guser:
            gross_op_name = guser.full_name

    tare_op_name = None
    if record.tare_operator_id:
        tuser = db.query(User).filter(User.id == record.tare_operator_id).first()
        if tuser:
            tare_op_name = tuser.full_name

    disc_rev_name = None
    if record.discrepancy_reviewed_by:
        duser = db.query(User).filter(User.id == record.discrepancy_reviewed_by).first()
        if duser:
            disc_rev_name = duser.full_name

    material_type = ""
    source_name = ""
    if record.gate_inward_entry:
        material_type = record.gate_inward_entry.material_type
        source_name = record.gate_inward_entry.source_name
    else:
        entry = db.query(GateInwardEntry).filter(GateInwardEntry.id == record.inward_id).first()
        if entry:
            material_type = entry.material_type
            source_name = entry.source_name

    return WeighmentRecordOut(
        id=record.id,
        inward_id=record.inward_id,
        gate_token=record.gate_token,
        vehicle_number=record.vehicle_number,
        material_type=material_type,
        source_name=source_name,
        status=record.status,
        gross_weight=record.gross_weight,
        gross_date_time=record.gross_date_time,
        gross_slip_number=record.gross_slip_number,
        gross_operator_id=record.gross_operator_id,
        gross_operator_name=gross_op_name,
        gross_manual_override=record.gross_manual_override,
        gross_remarks=record.gross_remarks,
        tare_weight=record.tare_weight,
        tare_date_time=record.tare_date_time,
        tare_slip_number=record.tare_slip_number,
        tare_operator_id=record.tare_operator_id,
        tare_operator_name=tare_op_name,
        tare_manual_override=record.tare_manual_override,
        tare_remarks=record.tare_remarks,
        net_weight_kg=record.net_weight_kg,
        net_weight_quintals=record.net_weight_quintals,
        net_weight_mt=record.net_weight_mt,
        expected_weight_kg=record.expected_weight_kg,
        weight_difference_kg=record.weight_difference_kg,
        weight_difference_quintals=record.weight_difference_quintals,
        discrepancy_percentage=record.discrepancy_percentage,
        has_discrepancy=record.has_discrepancy,
        discrepancy_reason=record.discrepancy_reason,
        discrepancy_status=record.discrepancy_status,
        discrepancy_reviewed_by=record.discrepancy_reviewed_by,
        discrepancy_reviewed_by_name=disc_rev_name,
        discrepancy_reviewed_at=record.discrepancy_reviewed_at,
        discrepancy_review_notes=record.discrepancy_review_notes,
        created_at=record.created_at,
    )


# ========================================================
# Operational: Step 2 — Weighment Endpoints
# ========================================================

@router.get("/operations/lookup/{identifier}", response_model=WeighbridgeLookupOut)
def lookup_for_weighment(
    identifier: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*OPERATIONAL_ROLES)),
):
    """
    Look up gate token or vehicle registration number when barcode is scanned or entered.
    Returns vehicle information, declared quantity, current inward status, and next weighment action.
    """
    try:
        return weighment_service.lookup_for_weighment(db, identifier)
    except LookupError as e:
        raise _not_found(e)


@router.post("/operations/gross-weighment", response_model=WeighmentRecordOut, status_code=status.HTTP_201_CREATED)
def record_gross_weighment(
    data: GrossWeighmentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*WEIGHBRIDGE_OPERATOR_ROLES)),
):
    """
    Record Gross Weight (loaded vehicle on arrival).
    Generates gross weighment slip and updates inward status to 'WEIGHMENT_GROSS_DONE'.
    """
    try:
        record = weighment_service.record_gross_weighment(db, data, current_user.id)
    except LookupError as e:
        raise _not_found(e)
    except ValueError as e:
        raise _bad_request(e)
    return _record_out(db, record)


@router.post("/operations/tare-weighment", response_model=WeighmentRecordOut)
def record_tare_weighment(
    data: TareWeighmentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*WEIGHBRIDGE_OPERATOR_ROLES)),
):
    """
    Record Tare Weight (empty vehicle after unloading).
    Automatically computes Net Weight (Gross - Tare), converts to Quintals and MT,
    and checks for weight discrepancies against declared/expected quantity.
    Updates inward status to 'WEIGHMENT_TARE_DONE'.
    """
    try:
        record = weighment_service.record_tare_weighment(db, data, current_user.id)
    except LookupError as e:
        raise _not_found(e)
    except ValueError as e:
        raise _bad_request(e)
    return _record_out(db, record)


@router.get("/operations/records", response_model=list[WeighmentRecordOut])
def list_weighment_records(
    has_discrepancy: bool | None = Query(default=None, description="Filter records with weight discrepancy"),
    discrepancy_status: str | None = Query(default=None, description="Filter by discrepancy status e.g. FLAGGED"),
    status_filter: str | None = Query(default=None, alias="status", description="GROSS_RECORDED, TARE_RECORDED"),
    search: str | None = Query(default=None, description="Search token, vehicle number, or slip number"),
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*OPERATIONAL_ROLES)),
):
    """
    List historical and active weighment records with date and discrepancy filters.
    """
    records, _ = weighment_service.list_records(
        db,
        has_discrepancy=has_discrepancy,
        discrepancy_status=discrepancy_status,
        status=status_filter,
        search=search,
        start_date=start_date,
        end_date=end_date,
        skip=skip,
        limit=limit,
    )
    return [_record_out(db, r) for r in records]


@router.get("/operations/records/{record_id}", response_model=WeighmentRecordOut)
def get_weighment_record(
    record_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*OPERATIONAL_ROLES)),
):
    """
    Get a single weighment record by its primary key ID.
    """
    try:
        record = weighment_service.get_by_id(db, record_id)
    except LookupError as e:
        raise _not_found(e)
    return _record_out(db, record)


@router.get("/operations/slips/{identifier}", response_model=WeighbridgeSlipOut)
def get_weighbridge_slip(
    identifier: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*OPERATIONAL_ROLES)),
):
    """
    Generate printable Weighbridge Slip / Certificate.
    Identifier can be Gate Token, Gross Slip Number, or Tare Slip Number.
    Includes visual Code 128 barcode and complete weights breakdown.
    """
    try:
        return weighment_service.get_slip(db, identifier)
    except LookupError as e:
        raise _not_found(e)


@router.get("/operations/queue/pending-gross", response_model=list[PendingWeighmentQueueItem])
def get_pending_gross_queue(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*OPERATIONAL_ROLES)),
):
    """
    Live queue of vehicles registered at Gate Guard awaiting Gross Weighment.
    """
    return weighment_service.get_pending_gross_queue(db)


@router.get("/operations/queue/pending-tare", response_model=list[PendingWeighmentQueueItem])
def get_pending_tare_queue(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*OPERATIONAL_ROLES)),
):
    """
    Live queue of vehicles that completed Gross Weighment and are awaiting Tare Weighment.
    """
    return weighment_service.get_pending_tare_queue(db)


@router.post("/operations/records/{record_id}/review-discrepancy", response_model=WeighmentRecordOut)
def review_discrepancy(
    record_id: int,
    data: DiscrepancyReviewRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin", "owner")),
):
    """
    Admin / Owner review for weight discrepancy (Approve or Reject with review notes).
    """
    try:
        record = weighment_service.review_discrepancy(
            db, record_id, data.action, data.notes, current_user.id
        )
    except LookupError as e:
        raise _not_found(e)
    except ValueError as e:
        raise _bad_request(e)
    return _record_out(db, record)


# ========================================================
# Staff Management Endpoints
# ========================================================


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
