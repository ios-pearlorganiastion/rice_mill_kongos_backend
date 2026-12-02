from datetime import date, datetime
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.auth.deps import require_roles
from app.auth.models import User
from app.core.barcode import generate_barcode_base64
from app.core.database import get_db
from app.staff.base_service import clean_optional, profile_fields
from app.staff.gate_guard.models import GateGuardProfile, GateInwardEntry
from app.staff.gate_guard.schemas import (
    GateGuardDashboardOut,
    GateGuardEntryUpdate,
    GateGuardProfileOut,
    GateGuardStatusRequest,
    GateGuardVehicleEntryCreate,
    GateGuardVehicleVerifyOut,
    GateInwardCancel,
    GateInwardCreate,
    GateInwardOut,
    GateInwardUpdate,
    GatePassOut,
)
from app.staff.gate_guard.service import gate_guard_service, gate_inward_service

router = APIRouter(prefix="/staff/gate_guard", tags=["Staff - Gate Guard"])


def _out(profile: GateGuardProfile) -> GateGuardProfileOut:
    return GateGuardProfileOut(**profile_fields(profile))


def _inward_out(db: Session, entry: GateInwardEntry) -> GateInwardOut:
    created_by_name = None
    if entry.created_by:
        user = db.query(User).filter(User.id == entry.created_by).first()
        if user:
            created_by_name = user.full_name
    return GateInwardOut(
        id=entry.id,
        gate_token=entry.gate_token,
        procurement_channel=getattr(entry, "procurement_channel", "Government Tender"),
        mandi_name=getattr(entry, "mandi_name", None),
        tender_number=getattr(entry, "tender_number", None),
        unit_price=getattr(entry, "unit_price", None),
        arrival_date_time=entry.arrival_date_time,
        vehicle_number=entry.vehicle_number,
        driver_name=entry.driver_name,
        driver_mobile=entry.driver_mobile,
        transporter_name=entry.transporter_name,
        material_type=entry.material_type,
        material_type_other=entry.material_type_other,
        source_type=entry.source_type,
        source_name=entry.source_name,
        source_location=entry.source_location,
        reference_number=entry.reference_number,
        challan_number=entry.challan_number,
        expected_quantity=entry.expected_quantity,
        expected_quantity_unit=entry.expected_quantity_unit,
        expected_bags=entry.expected_bags,
        status=entry.status,
        remarks=entry.remarks,
        created_at=entry.created_at,
        created_by=entry.created_by,
        created_by_name=created_by_name,
        cancellation_reason=entry.cancellation_reason,
        cancelled_at=entry.cancelled_at,
        barcode_data=entry.gate_token,
        barcode_image=generate_barcode_base64(entry.gate_token) if entry.gate_token else None,
    )



def _not_found(e: Exception) -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


def _bad_request(e: Exception) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


# ========================================================
# Operational: Step 1 - Gate Inward (Vehicle Registration)
# ========================================================

OPERATIONAL_ROLES = (
    "gate_guard",
    "weighbridge",
    "checker",
    "godown_incharge",
    "accounts",
    "admin",
    "owner",
)
GATE_OPERATOR_ROLES = ("gate_guard", "admin", "owner")
GATE_WORKFLOW_ROLES = ("gate_guard", "supervisor", "admin", "owner")


# ========================================================
# Gate Guard Dashboard
# ========================================================

@router.get("/dashboard", response_model=GateGuardDashboardOut)
def get_gate_guard_dashboard(
    target_date: date | None = Query(
        default=None,
        alias="date",
        description="Optional date (YYYY-MM-DD) for daily gate entry counts (defaults to today UTC)",
    ),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*GATE_WORKFLOW_ROLES)),
):
    """
    Gate Guard Dashboard:
    Returns total truck entries completed by Gate Guard, today's counts, personal counts,
    pending gate verification queue, inside-mill active trucks, procurement channel breakdown,
    total gross weight verified today, and recent gate entries.
    """
    return gate_inward_service.get_dashboard_summary(
        db, current_user=current_user, target_date=target_date
    )


# ========================================================
# Revised Workflow: Step 2 Gate Entry Verification, Edit & Delete
# ========================================================

@router.post("/inward/verify-entry", response_model=GateGuardVehicleVerifyOut)
def verify_gate_entry(
    data: GateGuardVehicleEntryCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*GATE_OPERATOR_ROLES)),
):
    """
    Step 2: Gate Guard enters vehicle number to verify against Weighbridge registration.
    Rejects unregistered vehicles.
    Updates status to GATE_ENTRY_COMPLETED with entry timestamp.
    """
    try:
        return gate_inward_service.verify_and_complete_gate_entry(db, data, current_user.id)
    except LookupError as e:
        raise _not_found(e)
    except ValueError as e:
        raise _bad_request(e)


@router.patch("/inward/entry/{identifier}", response_model=GateGuardVehicleVerifyOut)
def edit_gate_entry(
    identifier: str,
    data: GateGuardEntryUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*GATE_WORKFLOW_ROLES)),
):
    """
    Edit Gate Guard entry verification details (driver, mobile, transporter, challan, time, remarks).
    Allowed ONLY while status is 'GATE_ENTRY_COMPLETED' (or legacy 'REGISTERED').
    """
    try:
        return gate_inward_service.update_gate_entry(db, identifier, data, current_user.id)
    except LookupError as e:
        raise _not_found(e)
    except ValueError as e:
        raise _bad_request(e)


@router.delete("/inward/entry/{identifier}")
def delete_gate_entry(
    identifier: str,
    permanent: bool = Query(
        default=False,
        description="If false (default) for GATE_ENTRY_COMPLETED, reverts gate verification back to WEIGHBRIDGE_REGISTERED; if true, soft-deletes the inward record.",
    ),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*GATE_WORKFLOW_ROLES)),
):
    """
    Delete or revert a Gate Guard entry.
    Allowed ONLY while status is 'GATE_ENTRY_COMPLETED' (or legacy 'REGISTERED'/'CANCELLED').
    """
    try:
        return gate_inward_service.delete_gate_entry(
            db, identifier, current_user.id, permanent=permanent
        )
    except LookupError as e:
        raise _not_found(e)
    except ValueError as e:
        raise _bad_request(e)


@router.post("/inward", response_model=GateInwardOut, status_code=status.HTTP_201_CREATED)
def create_inward_entry(
    data: GateInwardCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*GATE_OPERATOR_ROLES)),
):
    try:
        entry = gate_inward_service.create_inward(db, data, current_user.id)
    except ValueError as e:
        raise _bad_request(e)
    return _inward_out(db, entry)


@router.get("/inward", response_model=list[GateInwardOut])
def list_inward_entries(
    status_filter: str | None = Query(default=None, alias="status"),
    material_type: str | None = Query(default=None),
    search: str | None = Query(default=None, description="Search vehicle, driver, transporter, token, or vendor"),
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*OPERATIONAL_ROLES)),
):
    entries, _ = gate_inward_service.list_inwards(
        db,
        status=status_filter,
        material_type=material_type,
        search=search,
        start_date=start_date,
        end_date=end_date,
        skip=skip,
        limit=limit,
    )
    return [_inward_out(db, e) for e in entries]


@router.get("/inward/{token_or_id}/gate-pass", response_model=GatePassOut)
def get_gate_pass(
    token_or_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*OPERATIONAL_ROLES)),
):
    try:
        return gate_inward_service.get_gate_pass(db, token_or_id)
    except LookupError as e:
        raise _not_found(e)


@router.get("/inward/{token_or_id}/barcode")
def get_barcode_image(
    token_or_id: str,
    db: Session = Depends(get_db),
):
    """
    Returns the visual Code 128 barcode as an SVG image.
    Can be used directly in HTML <img src="..."> tags.
    """
    try:
        svg_bytes = gate_inward_service.get_barcode_svg(db, token_or_id)
    except LookupError as e:
        raise _not_found(e)
    return Response(content=svg_bytes, media_type="image/svg+xml")



@router.get("/inward/{token_or_id}", response_model=GateInwardOut)
def get_inward_entry(
    token_or_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*OPERATIONAL_ROLES)),
):
    try:
        entry = gate_inward_service.get_by_token_or_id(db, token_or_id)
    except LookupError as e:
        raise _not_found(e)
    return _inward_out(db, entry)


@router.patch("/inward/{entry_id}", response_model=GateInwardOut)
def update_inward_entry(
    entry_id: int,
    data: GateInwardUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*GATE_OPERATOR_ROLES)),
):
    try:
        entry = gate_inward_service.update_inward(db, entry_id, data, current_user.id)
    except LookupError as e:
        raise _not_found(e)
    except ValueError as e:
        raise _bad_request(e)
    return _inward_out(db, entry)


@router.post("/inward/{entry_id}/cancel", response_model=GateInwardOut)
def cancel_inward_entry(
    entry_id: int,
    data: GateInwardCancel,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*GATE_OPERATOR_ROLES)),
):
    try:
        entry = gate_inward_service.cancel_inward(db, entry_id, data.reason, current_user.id)
    except LookupError as e:
        raise _not_found(e)
    except ValueError as e:
        raise _bad_request(e)
    return _inward_out(db, entry)


@router.delete("/inward/{entry_id}")
def delete_inward_entry(
    entry_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*GATE_OPERATOR_ROLES)),
):
    try:
        entry = gate_inward_service.delete_inward(db, entry_id, current_user.id)
    except LookupError as e:
        raise _not_found(e)
    except ValueError as e:
        raise _bad_request(e)
    return {"detail": f"Gate inward entry '{entry.gate_token}' (ID: {entry.id}) deleted successfully"}


STAFF_MANAGERS = ("owner", "admin", "hr")


# ---------- Create (Owner / Admin / HR) ----------
@router.post("/register", response_model=GateGuardProfileOut, status_code=status.HTTP_201_CREATED)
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






# ---------- Gate Guard profile ----------
@router.get("/me", response_model=GateGuardProfileOut)
def me(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("gate_guard")),
):
    try:
        return _out(gate_guard_service.get(db, user.id))
    except LookupError as e:
        raise _not_found(e)


# ---------- List All (Owner / Admin / HR) ----------
@router.get("", response_model=list[GateGuardProfileOut])
def list_all(
    db: Session = Depends(get_db),
    owner: User = Depends(require_roles(*STAFF_MANAGERS)),
):
    return [_out(p) for p in gate_guard_service.list(db)]


# ---------- Get one, update, status, delete (Owner / Admin / HR) ----------
@router.get("/{user_id}", response_model=GateGuardProfileOut)
def get_one(
    user_id: int,
    db: Session = Depends(get_db),
    owner: User = Depends(require_roles(*STAFF_MANAGERS)),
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
    owner: User = Depends(require_roles(*STAFF_MANAGERS)),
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
    owner: User = Depends(require_roles(*STAFF_MANAGERS)),
):
    try:
        return _out(gate_guard_service.set_active(db, user_id, data.is_active, owner.id))
    except LookupError as e:
        raise _not_found(e)


@router.delete("/{user_id}")
def remove(
    user_id: int,
    db: Session = Depends(get_db),
    owner: User = Depends(require_roles(*STAFF_MANAGERS)),
):
    try:
        gate_guard_service.delete(db, user_id, deleted_by=owner.id)
    except LookupError as e:
        raise _not_found(e)
    return {"detail": "Gate Guard deleted successfully"}
