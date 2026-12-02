from datetime import date, datetime
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.auth.deps import require_roles
from app.auth.models import User
from app.core.database import get_db
from app.staff.gate_guard.models import GateInwardEntry
from app.staff.gate_guard.schemas import (
    GateGuardDashboardOut,
    GateGuardEntryUpdate,
    GateGuardVehicleEntryCreate,
    GateGuardVehicleVerifyOut,
)
from app.staff.gate_guard.service import gate_inward_service
from app.staff.supervisor.schemas import SupervisorDashboardOut
from app.staff.supervisor.service import get_supervisor_dashboard_summary
from app.staff.weighbridge.models import WeighmentRecord
from app.staff.weighbridge.schemas import (
    SupervisorMandiUpdate,
    SupervisorMandiUpdateOut,
    WeighbridgeInwardRegisterCreate,
    WeighbridgeInwardRegisterOut,
    WeighbridgeInwardUpdate,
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
    return weighment_service.format_entry_summary(db, e)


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


@router.patch("/weighbridge/inward/{token}")
def weighbridge_update_inward_truck(
    token: str,
    data: WeighbridgeInwardUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("weighbridge", "supervisor", "admin", "owner")),
):
    """
    Edit a weighbridge inward registration record.
    Allowed ONLY when the entry status is 'WEIGHBRIDGE_REGISTERED'.
    """
    try:
        entry = weighment_service.update_inward_truck(db, token, data, current_user.id)
        return _format_entry_summary(db, entry)
    except LookupError as err:
        raise _not_found(err)
    except ValueError as err:
        raise _bad_request(err)


@router.delete("/weighbridge/inward/{token}")
def weighbridge_delete_inward_truck(
    token: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("weighbridge", "supervisor", "admin", "owner")),
):
    """
    Delete a weighbridge inward registration record.
    Allowed ONLY when the entry status is 'WEIGHBRIDGE_REGISTERED'.
    """
    try:
        entry = weighment_service.delete_inward_truck(db, token, current_user.id)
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


@router.get("/gate/inward/dashboard", response_model=GateGuardDashboardOut)
def gate_guard_dashboard(
    target_date: date | None = Query(
        default=None,
        alias="date",
        description="Optional date (YYYY-MM-DD) for daily gate entry counts (defaults to today UTC)",
    ),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("gate_guard", "supervisor", "admin", "owner")),
):
    """
    Gate Guard Dashboard:
    Returns total truck entries completed by Gate Guard, today's counts, personal counts,
    pending verification queue, inside-mill trucks, procurement breakdown, and recent entries.
    """
    return gate_inward_service.get_dashboard_summary(
        db, current_user=current_user, target_date=target_date
    )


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


@router.patch("/gate/inward/{token}", response_model=GateGuardVehicleVerifyOut)
def gate_guard_update_inward_entry(
    token: str,
    data: GateGuardEntryUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("gate_guard", "supervisor", "admin", "owner")),
):
    """
    Edit Gate Guard entry details (remarks, driver info, challan, entry timestamp).
    Allowed ONLY while status is 'GATE_ENTRY_COMPLETED' (or legacy 'REGISTERED').
    """
    try:
        return gate_inward_service.update_gate_entry(db, token, data, current_user.id)
    except LookupError as e:
        raise _not_found(e)
    except ValueError as e:
        raise _bad_request(e)


@router.delete("/gate/inward/{token}")
def gate_guard_delete_inward_entry(
    token: str,
    permanent: bool = Query(
        default=False,
        description="If false (default) for GATE_ENTRY_COMPLETED, reverts gate verification back to WEIGHBRIDGE_REGISTERED; if true, soft-deletes the inward record.",
    ),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("gate_guard", "supervisor", "admin", "owner")),
):
    """
    Delete or revert a Gate Guard entry.
    Allowed ONLY while status is 'GATE_ENTRY_COMPLETED' (or legacy 'REGISTERED'/'CANCELLED').
    """
    try:
        return gate_inward_service.delete_gate_entry(
            db, token, current_user.id, permanent=permanent
        )
    except LookupError as e:
        raise _not_found(e)
    except ValueError as e:
        raise _bad_request(e)


# =========================================================================
# Step 3: Supervisor - Dashboard & Mandi Details Entry
# =========================================================================

@router.get("/supervisor/inward/dashboard", response_model=SupervisorDashboardOut)
def supervisor_inward_dashboard(
    target_date: date | None = Query(
        default=None,
        alias="date",
        description="Optional date (YYYY-MM-DD) for daily counts (defaults to today UTC)",
    ),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("supervisor", "admin", "owner")),
):
    """
    Supervisor Dashboard:
    Returns total & daily counts for Weighbridge records, Gate Guard entries,
    and Supervisor Mandi updates.
    """
    return get_supervisor_dashboard_summary(
        db, current_user=current_user, target_date=target_date
    )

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
