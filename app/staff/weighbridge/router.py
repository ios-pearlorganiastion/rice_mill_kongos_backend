from datetime import date, datetime
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.auth.deps import require_roles
from app.auth.models import User
from app.core.database import get_db
from app.staff.base_service import clean_optional, profile_fields
from app.staff.gate_guard.models import GateInwardEntry
from app.staff.weighbridge.models import WeighbridgeProfile, WeighmentRecord
from app.staff.weighbridge.schemas import (
    DiscrepancyReviewRequest,
    GrossWeighmentCreate,
    PendingWeighmentQueueItem,
    SupervisorMandiUpdate,
    SupervisorMandiUpdateOut,
    TareWeighmentCreate,
    WeighbridgeDashboardOut,
    WeighbridgeInwardRegisterCreate,
    WeighbridgeInwardRegisterOut,
    WeighbridgeInwardUpdate,
    WeighbridgeLookupOut,
    WeighbridgeProfileOut,
    WeighbridgeSlipOut,
    WeighbridgeStatusRequest,
    WeighmentRecordOut,
)
from app.staff.weighbridge.service import weighbridge_service, weighment_service

router = APIRouter(prefix="/staff/weighbridge", tags=["Staff - Weighbridge"])

OPERATIONAL_ROLES = (
    "weighbridge",
    "supervisor",
    "gate_guard",
    "godown_incharge",
    "accounts",
    "admin",
    "owner",
)
SUPERVISOR_OPERATOR_ROLES = ("supervisor", "admin", "owner")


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

    proc_channel = "Government Tender"
    mandi_name = None
    tender_num = None
    unit_price = None
    material_type = ""
    source_name = ""
    entry = record.gate_inward_entry or db.query(GateInwardEntry).filter(GateInwardEntry.id == record.inward_id).first()
    if entry:
        proc_channel = getattr(entry, "procurement_channel", "Government Tender")
        mandi_name = getattr(entry, "mandi_name", None)
        tender_num = getattr(entry, "tender_number", None)
        unit_price = getattr(entry, "unit_price", None)
        material_type = entry.material_type
        source_name = entry.source_name

    return WeighmentRecordOut(
        id=record.id,
        inward_id=record.inward_id,
        gate_token=record.gate_token,
        vehicle_number=record.vehicle_number,
        procurement_channel=proc_channel,
        mandi_name=mandi_name,
        tender_number=tender_num,
        unit_price=unit_price,
        material_type=material_type,
        source_name=source_name,
        status=record.status,
        gross_weight=record.gross_weight,
        gross_date_time=record.gross_date_time,
        gross_slip_number=record.gross_slip_number,
        gross_operator_id=record.gross_operator_id,
        gross_operator_name=gross_op_name,
        supervisor_name=gross_op_name,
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


WEIGHBRIDGE_DASHBOARD_ROLES = ("weighbridge", "supervisor", "admin", "owner")


# ========================================================
# Weighbridge Operator Dashboard
# ========================================================

@router.get("/dashboard", response_model=WeighbridgeDashboardOut)
def get_weighbridge_dashboard(
    target_date: date | None = Query(
        default=None,
        alias="date",
        description="Optional date (YYYY-MM-DD) for daily weighment counts (defaults to today UTC)",
    ),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*WEIGHBRIDGE_DASHBOARD_ROLES)),
):
    """
    Weighbridge Operator Dashboard:
    Returns total completed weighments (all-time & daily), gross/tare counts,
    the logged-in operator's own completion counts, active pending queues, and net weights.
    """
    return weighment_service.get_dashboard_summary(
        db, current_user=current_user, target_date=target_date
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
    current_user: User = Depends(require_roles(*SUPERVISOR_OPERATOR_ROLES)),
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
    current_user: User = Depends(require_roles(*SUPERVISOR_OPERATOR_ROLES)),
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
# Revised Inward Workflow: Step 1 (Registration) & Step 3 (Mandi Update)
# ========================================================

@router.post("/inward/register", response_model=WeighbridgeInwardRegisterOut, status_code=status.HTTP_201_CREATED)
def register_inward_truck(
    data: WeighbridgeInwardRegisterCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("weighbridge", "supervisor", "admin", "owner")),
):
    """
    Step 1: Weighbridge Operator registers truck on arrival with gross weight,
    open material_type, open expected_quantity_unit, and procurement details.
    Generates gate_token (e.g. GIN-20261116-0001) and initial gross slip.
    Status set to WEIGHBRIDGE_REGISTERED.
    """
    try:
        return weighment_service.register_inward_truck(db, data, current_user.id)
    except ValueError as e:
        raise _bad_request(e)
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.get("/inward/list")
def list_inward_trucks(
    status_filter: str | None = Query(default=None, alias="status"),
    search: str | None = Query(default=None),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*OPERATIONAL_ROLES)),
):
    """
    List trucks registered in inward workflow with current stage status,
    printable slip data, and Code 128 barcode image.
    """
    entries, total = weighment_service.list_inward_trucks(db, status_filter=status_filter, search=search, skip=skip, limit=limit)
    return {
        "total": total,
        "items": [weighment_service.format_entry_summary(db, e) for e in entries],
    }


@router.get("/inward/{identifier}")
def get_inward_truck(
    identifier: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*OPERATIONAL_ROLES)),
):
    """
    Fetch truck details (with printable slip and barcode) by gate token, slip number, or vehicle number.
    """
    try:
        e = weighment_service.find_inward_entry(db, identifier)
        return weighment_service.format_entry_summary(db, e)
    except LookupError as err:
        raise _not_found(err)


@router.patch("/inward/{identifier}")
def update_inward_truck(
    identifier: str,
    data: WeighbridgeInwardUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("weighbridge", "supervisor", "admin", "owner")),
):
    """
    Edit a weighbridge inward registration record.
    Allowed ONLY when the entry status is 'WEIGHBRIDGE_REGISTERED'.
    """
    try:
        entry = weighment_service.update_inward_truck(db, identifier, data, current_user.id)
        return weighment_service.format_entry_summary(db, entry)
    except LookupError as err:
        raise _not_found(err)
    except ValueError as err:
        raise _bad_request(err)


@router.delete("/inward/{identifier}")
def delete_inward_truck(
    identifier: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("weighbridge", "supervisor", "admin", "owner")),
):
    """
    Delete a weighbridge inward registration record.
    Allowed ONLY when the entry status is 'WEIGHBRIDGE_REGISTERED'.
    """
    try:
        entry = weighment_service.delete_inward_truck(db, identifier, current_user.id)
        return {
            "status": "success",
            "detail": f"Inward record '{entry.gate_token}' (Vehicle: {entry.vehicle_number}) deleted successfully.",
            "inward_id": entry.id,
            "gate_token": entry.gate_token,
            "vehicle_number": entry.vehicle_number,
        }
    except LookupError as err:
        raise _not_found(err)
    except ValueError as err:
        raise _bad_request(err)


@router.patch("/inward/{identifier}/mandi", response_model=SupervisorMandiUpdateOut)
def update_inward_mandi(
    identifier: str,
    data: SupervisorMandiUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*SUPERVISOR_OPERATOR_ROLES)),
):
    """
    Step 3: Supervisor updates Mandi Name against existing inward token.
    Updates status to SUPERVISOR_UPDATED.
    """
    try:
        return weighment_service.update_mandi_name(db, identifier, data, current_user.id)
    except LookupError as e:
        raise _not_found(e)
    except ValueError as e:
        raise _bad_request(e)


# ========================================================
# Staff Management Endpoints
# ========================================================


STAFF_MANAGERS = ("owner", "admin", "hr")


# ---------- Create / Register (Owner / Admin / HR) ----------
@router.post("/register", response_model=WeighbridgeProfileOut, status_code=status.HTTP_201_CREATED)
def register(
    name: str = Form(...),
    mobile: str = Form(...),
    address: str = Form(...),
    email: str | None = Form(default=None),
    profile_pic: UploadFile | None = File(default=None),
    db: Session = Depends(get_db),
    owner: User = Depends(require_roles(*STAFF_MANAGERS)),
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


# ---------- List All (Owner / Admin / HR) ----------
@router.get("", response_model=list[WeighbridgeProfileOut])
def list_all(
    db: Session = Depends(get_db),
    owner: User = Depends(require_roles(*STAFF_MANAGERS)),
):
    return [_out(p) for p in weighbridge_service.list(db)]


# ---------- Get one, update, status, delete (Owner / Admin / HR) ----------
@router.get("/{user_id}", response_model=WeighbridgeProfileOut)
def get_one(
    user_id: int,
    db: Session = Depends(get_db),
    owner: User = Depends(require_roles(*STAFF_MANAGERS)),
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
    owner: User = Depends(require_roles(*STAFF_MANAGERS)),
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
    owner: User = Depends(require_roles(*STAFF_MANAGERS)),
):
    try:
        return _out(weighbridge_service.set_active(db, user_id, data.is_active, owner.id))
    except LookupError as e:
        raise _not_found(e)


@router.delete("/{user_id}")
def remove(
    user_id: int,
    db: Session = Depends(get_db),
    owner: User = Depends(require_roles(*STAFF_MANAGERS)),
):
    try:
        weighbridge_service.delete(db, user_id, deleted_by=owner.id)
    except LookupError as e:
        raise _not_found(e)
    return {"detail": "Weighbridge staff deleted successfully"}
