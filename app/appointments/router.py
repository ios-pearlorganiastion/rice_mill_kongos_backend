from datetime import date
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.appointments import service
from app.appointments.schemas import (
    AdminBlockSlotRequest,
    AdminRescheduleReviewRequest,
    AppointmentOut,
    AvailableSlotsResponse,
    BookAppointmentRequest,
    CancelAppointmentRequest,
    RescheduleAppointmentRequest,
    UpdateAppointmentStatusRequest,
)
from app.auth.deps import get_current_user, require_roles
from app.auth.models import User
from app.core.database import get_db

router = APIRouter(prefix="/appointments", tags=["Appointments / Meetings"])


def _out(appt) -> AppointmentOut:
    return AppointmentOut(**service.format_appointment(appt))


# ---------- 1. Get Available Slots (All Staff & Admin) ----------
@router.get(
    "/available-slots",
    response_model=AvailableSlotsResponse,
    summary="Check Available Slots for any Date (24 Hours)",
    description=(
        "Returns all 24-hour time slots for the chosen date along with availability status "
        "('AVAILABLE', 'BOOKED', 'BUSY_BLOCKED'). Slots that are already booked or marked busy by admin "
        "will show as unavailable."
    ),
)
def get_available_slots(
    date: date = Query(..., description="Date to check slots (YYYY-MM-DD)"),
    slot_minutes: int = Query(
        default=30, ge=15, le=120, description="Duration per slot in minutes (default: 30)"
    ),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        return service.get_available_slots(
            db, date, slot_duration_minutes=slot_minutes, current_user=current_user
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


# ---------- 2. Book an Appointment (Staff Roles only) ----------
@router.post(
    "/book",
    response_model=AppointmentOut,
    status_code=status.HTTP_201_CREATED,
    summary="Book an Appointment with Admin / Owner",
    description=(
        "Allows any staff role (other than Admin/Owner) to schedule a meeting with Admin/Owner. "
        "Requires appointment_type: 'call' (Phone Call), 'video_call' (Video Call), or 'in_person' (Office Physical Appearance)."
    ),
)
def book_appointment(
    data: BookAppointmentRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        appt = service.book_appointment(
            db,
            user=current_user,
            meeting_date=data.meeting_date,
            start_time=data.start_time,
            end_time=data.end_time,
            appointment_type=data.appointment_type,
            purpose=data.purpose,
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    return _out(appt)


# ---------- 3. View My Appointments (Staff) ----------
@router.get(
    "/my-appointments",
    response_model=list[AppointmentOut],
    summary="List My Booked Appointments",
    description="Returns all meetings booked by the current logged-in user (past and upcoming).",
)
def list_my_appointments(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    appts = service.list_my_appointments(db, current_user.id)
    return [_out(a) for a in appts]


# ---------- 4. Cancel My Appointment (Staff) ----------
@router.patch(
    "/{appointment_id}/cancel",
    response_model=AppointmentOut,
    summary="Cancel My Appointment",
    description="Allows staff to cancel their own scheduled appointment before meeting time.",
)
def cancel_my_appointment(
    appointment_id: int,
    data: CancelAppointmentRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        appt = service.cancel_appointment(
            db, appointment_id, user=current_user, reason=data.reason
        )
    except LookupError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    return _out(appt)


# =====================================================================
# ADMIN / OWNER ONLY ENDPOINTS
# =====================================================================


# ---------- 5. Admin View All Appointments ----------
@router.get(
    "/admin/all",
    response_model=list[AppointmentOut],
    summary="Admin: View All Staff Appointments",
    description="Allows Admin/Owner to see all meetings across all staff roles with optional date/status filters.",
)
def admin_list_all_appointments(
    date: date | None = Query(default=None, description="Filter by exact date"),
    from_date: date | None = Query(default=None, description="Filter from date"),
    to_date: date | None = Query(default=None, description="Filter to date"),
    status: str | None = Query(default=None, description="Filter by status ('SCHEDULED', 'BUSY_BLOCKED', 'CANCELLED', 'COMPLETED')"),
    staff_role: str | None = Query(default=None, description="Filter by staff role (e.g. 'weighbridge', 'checker')"),
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("admin", "owner")),
):
    appts = service.list_all_appointments(
        db,
        meeting_date=date,
        from_date=from_date,
        to_date=to_date,
        status=status,
        staff_role=staff_role,
    )
    return [_out(a) for a in appts]


# ---------- 6. Admin Mark Slot as Busy / Blocked ----------
@router.post(
    "/admin/block-slot",
    response_model=AppointmentOut,
    status_code=status.HTTP_201_CREATED,
    summary="Admin: Mark Slot as Busy / Blocked",
    description="Allows Admin/Owner to manually block out time so no staff member can schedule meetings in that window.",
)
def admin_block_slot(
    data: AdminBlockSlotRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("admin", "owner")),
):
    try:
        appt = service.block_slot_by_admin(
            db,
            admin=admin,
            meeting_date=data.meeting_date,
            start_time=data.start_time,
            end_time=data.end_time,
            reason=data.reason,
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    return _out(appt)


# ---------- 7. Admin Cancel Any Appointment ----------
@router.patch(
    "/admin/{appointment_id}/cancel",
    response_model=AppointmentOut,
    summary="Admin: Cancel any Staff Appointment",
    description="Allows Admin/Owner to cancel any staff appointment with an optional reason.",
)
def admin_cancel_appointment(
    appointment_id: int,
    data: CancelAppointmentRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("admin", "owner")),
):
    try:
        appt = service.cancel_appointment(
            db, appointment_id, user=admin, reason=data.reason
        )
    except LookupError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    return _out(appt)


# ---------- 8. Admin Update Appointment Status ----------
@router.patch(
    "/admin/{appointment_id}/status",
    response_model=AppointmentOut,
    summary="Admin: Update Appointment Status (e.g. COMPLETED)",
    description="Allows Admin/Owner to mark an appointment as 'COMPLETED', 'SCHEDULED', etc.",
)
def admin_update_status(
    appointment_id: int,
    data: UpdateAppointmentStatusRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("admin", "owner")),
):
    try:
        appt = service.update_appointment_status(
            db, appointment_id, new_status=data.status, admin=admin
        )
    except LookupError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    return _out(appt)


# ---------- 9. Reschedule Appointment (Staff Request or Admin Direct) ----------
@router.post(
    "/{appointment_id}/reschedule",
    response_model=AppointmentOut,
    summary="1-Click Reschedule Appointment (Staff Request or Admin Direct)",
    description=(
        "Allows staff to request a meeting reschedule to a new slot (sets status to 'RESCHEDULE_REQUESTED' "
        "and provisionally holds the new slot until Admin confirms). If called by Admin/Owner, the reschedule "
        "is confirmed instantly without requiring approval."
    ),
)
def reschedule_appointment(
    appointment_id: int,
    data: RescheduleAppointmentRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        appt, msg = service.reschedule_appointment(
            db,
            appointment_id=appointment_id,
            user=current_user,
            new_meeting_date=data.new_meeting_date,
            new_start_time=data.new_start_time,
            new_end_time=data.new_end_time,
            reason=data.reason,
        )
    except LookupError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    return _out(appt)


# ---------- 10. Admin: Review Pending Reschedule Request ----------
@router.post(
    "/admin/{appointment_id}/review-reschedule",
    response_model=AppointmentOut,
    summary="Admin: Review & Confirm/Reject Staff Reschedule Request",
    description=(
        "Allows Admin/Owner to approve or reject a staff reschedule request. "
        "If 'APPROVE': Meeting date/time is updated to the requested slot, old slot is freed, and status becomes 'SCHEDULED'. "
        "If 'REJECT': Meeting remains at the original slot, requested slot is freed, and status reverts to 'SCHEDULED'."
    ),
)
def admin_review_reschedule(
    appointment_id: int,
    data: AdminRescheduleReviewRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("admin", "owner")),
):
    try:
        appt, msg = service.review_reschedule_request(
            db,
            appointment_id=appointment_id,
            admin=admin,
            action=data.action,
            notes=data.notes,
        )
    except LookupError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    return _out(appt)


# ---------- 11. Admin: View Pending Reschedule Requests ----------
@router.get(
    "/admin/pending-reschedules",
    response_model=list[AppointmentOut],
    summary="Admin: List All Pending Reschedule Requests",
    description="Returns all appointments currently waiting for Admin reschedule confirmation (status = 'RESCHEDULE_REQUESTED').",
)
def admin_list_pending_reschedules(
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("admin", "owner")),
):
    appts = service.list_pending_reschedules(db)
    return [_out(a) for a in appts]
