from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.auth.deps import require_roles
from app.auth.models import User
from app.core.database import get_db
from app.staff.gate_guard.models import GateInwardEntry
from app.staff.gate_guard.schemas import (
    GateGuardVehicleEntryCreate,
    GateGuardVehicleVerifyOut,
)
from app.staff.gate_guard.service import gate_inward_service
from app.staff.weighbridge.models import WeighmentRecord
from app.staff.weighbridge.schemas import (
    SupervisorMandiUpdate,
    SupervisorMandiUpdateOut,
    WeighbridgeInwardRegisterCreate,
    WeighbridgeInwardRegisterOut,
)
from app.staff.weighbridge.service import weighment_service

router = APIRouter(tags=["Inward Workflow (Revised)"])

OPERATIONAL_ROLES = (
    "supervisor",
    "gate_guard",
    "weighbridge",
    "godown_incharge",
    "accounts",
    "admin",
    "owner",
)


def _not_found(e: Exception) -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


def _bad_request(e: Exception) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


def _format_entry_summary(db: Session, e: GateInwardEntry) -> dict:
    weigh_rec = db.query(WeighmentRecord).filter(WeighmentRecord.inward_id == e.id).first()
    gross_wt = weigh_rec.gross_weight if weigh_rec else None
    gross_slip = weigh_rec.gross_slip_number if weigh_rec else None
    return {
        "inward_id": e.id,
        "gate_token": e.gate_token,
        "vehicle_number": e.vehicle_number,
        "driver_name": e.driver_name,
        "transporter_name": e.transporter_name,
        "material_type": e.material_type,
        "expected_quantity_unit": e.expected_quantity_unit,
        "procurement_channel": e.procurement_channel,
        "mandi_name": e.mandi_name,
        "gross_weight_kg": gross_wt,
        "gross_slip_number": gross_slip,
        "arrival_date_time": e.arrival_date_time,
        "gate_entry_date_time": e.gate_entry_date_time,
        "status": e.status,
        "challan_number": e.challan_number,
        "private_procurement_details": e.private_procurement_details,
        "remarks": e.remarks,
    }


# =========================================================================
# Step 1: Weighbridge Operator - Initial Truck Registration & Weighment
# =========================================================================

@router.post("/weighbridge/inward/register", response_model=WeighbridgeInwardRegisterOut, status_code=status.HTTP_201_CREATED)
def weighbridge_register_inward(
    data: WeighbridgeInwardRegisterCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("weighbridge", "supervisor", "admin", "owner")),
):
    """
    Step 1: Weighbridge Operator registers truck on arrival.
    Captures driver_name, open material_type, open unit, procurement details, vehicle_number, gross_weight.
    Auto-generates inward token and gross slip.
    """
    try:
        return weighment_service.register_inward_truck(db, data, current_user.id)
    except ValueError as e:
        raise _bad_request(e)
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.get("/weighbridge/inward/list")
def weighbridge_list_inward(
    status_filter: str | None = Query(default=None, alias="status"),
    search: str | None = Query(default=None),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*OPERATIONAL_ROLES)),
):
    """
    List registered inward trucks with current stage status.
    """
    entries, total = weighment_service.list_inward_trucks(db, status_filter=status_filter, search=search, skip=skip, limit=limit)
    return {"total": total, "items": [_format_entry_summary(db, e) for e in entries]}


@router.get("/weighbridge/inward/{token}")
def weighbridge_get_inward_truck(
    token: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*OPERATIONAL_ROLES)),
):
    """
    Fetch truck details by inward token or vehicle number.
    """
    try:
        e = weighment_service.find_inward_entry(db, token)
        return _format_entry_summary(db, e)
    except LookupError as err:
        raise _not_found(err)


# =========================================================================
# Step 2: Gate Guard - Vehicle Verification and Entry Completion
# =========================================================================

@router.post("/gate/inward/entry", response_model=GateGuardVehicleVerifyOut)
def gate_guard_complete_entry(
    data: GateGuardVehicleEntryCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("gate_guard", "supervisor", "admin", "owner")),
):
    """
    Step 2: Gate Guard verifies vehicle number against Weighbridge registration.
    Rejects unregistered trucks. Transitions status to GATE_ENTRY_COMPLETED.
    """
    try:
        return gate_inward_service.verify_and_complete_gate_entry(db, data, current_user.id)
    except LookupError as e:
        raise _not_found(e)
    except ValueError as e:
        raise _bad_request(e)


@router.get("/gate/inward/list")
def gate_guard_list_inward(
    status_filter: str | None = Query(default=None, alias="status"),
    search: str | None = Query(default=None),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*OPERATIONAL_ROLES)),
):
    """
    View truck entry records for gate operations.
    """
    entries, total = weighment_service.list_inward_trucks(db, status_filter=status_filter, search=search, skip=skip, limit=limit)
    return {"total": total, "items": [_format_entry_summary(db, e) for e in entries]}


# =========================================================================
# Step 3: Supervisor - Mandi Details Entry
# =========================================================================

@router.patch("/supervisor/inward/{token}/mandi", response_model=SupervisorMandiUpdateOut)
def supervisor_update_mandi(
    token: str,
    data: SupervisorMandiUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("supervisor", "admin", "owner")),
):
    """
    Step 3: Supervisor enters Mandi Name against existing inward token.
    Updates status to SUPERVISOR_UPDATED.
    """
    try:
        return weighment_service.update_mandi_name(db, token, data, current_user.id)
    except LookupError as e:
        raise _not_found(e)
    except ValueError as e:
        raise _bad_request(e)
