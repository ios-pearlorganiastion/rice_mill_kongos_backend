from datetime import date, datetime, time, timedelta
from typing import Any

from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

from app.appointments.models import Appointment
from app.appointments.schemas import TYPE_DISPLAY_MAP
from app.auth.models import User


def format_appointment(appointment: Appointment) -> dict[str, Any]:
    booked_by_name = (
        appointment.booked_by.full_name if appointment.booked_by else "Unknown"
    )
    booked_by_mobile = (
        appointment.booked_by.mobile if appointment.booked_by else None
    )
    staff_role_display = (
        appointment.booked_by.role.display_name
        if (appointment.booked_by and appointment.booked_by.role)
        else appointment.staff_role
    )
    cancelled_by_name = (
        appointment.cancelled_by.full_name if appointment.cancelled_by else None
    )
    reschedule_reviewed_by_name = (
        appointment.reschedule_reviewed_by.full_name
        if appointment.reschedule_reviewed_by
        else None
    )

    return {
        "id": appointment.id,
        "booked_by_user_id": appointment.booked_by_user_id,
        "booked_by_name": booked_by_name,
        "booked_by_mobile": booked_by_mobile,
        "staff_role": appointment.staff_role,
        "staff_role_display": staff_role_display,
        "meeting_date": appointment.meeting_date,
        "start_time": appointment.start_time,
        "end_time": appointment.end_time,
        "appointment_type": appointment.appointment_type,
        "appointment_type_display": TYPE_DISPLAY_MAP.get(
            appointment.appointment_type, appointment.appointment_type
        ),
        "purpose": appointment.purpose,
        "status": appointment.status,
        "cancelled_by_user_id": appointment.cancelled_by_user_id,
        "cancelled_by_name": cancelled_by_name,
        "cancellation_reason": appointment.cancellation_reason,
        "reschedule_requested_date": appointment.reschedule_requested_date,
        "reschedule_requested_start_time": appointment.reschedule_requested_start_time,
        "reschedule_requested_end_time": appointment.reschedule_requested_end_time,
        "reschedule_reason": appointment.reschedule_reason,
        "reschedule_reviewed_by_id": appointment.reschedule_reviewed_by_id,
        "reschedule_reviewed_by_name": reschedule_reviewed_by_name,
        "reschedule_review_notes": appointment.reschedule_review_notes,
        "created_at": appointment.created_at,
        "updated_at": appointment.updated_at,
    }


def get_available_slots(
    db: Session,
    meeting_date: date,
    slot_duration_minutes: int = 30,
    current_user: User | None = None,
) -> dict[str, Any]:
    if slot_duration_minutes <= 0 or 1440 % slot_duration_minutes != 0:
        slot_duration_minutes = 30

    # Fetch all active appointments & pending reschedules on this date
    active_appointments = (
        db.query(Appointment)
        .filter(
            or_(
                and_(
                    Appointment.meeting_date == meeting_date,
                    Appointment.status.in_(["SCHEDULED", "BUSY_BLOCKED", "RESCHEDULE_REQUESTED"]),
                ),
                and_(
                    Appointment.reschedule_requested_date == meeting_date,
                    Appointment.status == "RESCHEDULE_REQUESTED",
                ),
            ),
            Appointment.is_deleted.is_(False),
        )
        .all()
    )

    is_admin = (
        current_user is not None
        and current_user.role
        and current_user.role.name in ("admin", "owner")
    )

    total_minutes = 24 * 60
    current_minute = 0
    slot_index = 1
    slots: list[dict[str, Any]] = []

    booked_count = 0
    busy_count = 0
    available_count = 0

    while current_minute < total_minutes:
        start_h = current_minute // 60
        start_m = current_minute % 60
        slot_start_time = time(start_h, start_m)

        end_minute = current_minute + slot_duration_minutes
        if end_minute >= total_minutes:
            slot_end_time = time(23, 59, 59)
        else:
            end_h = end_minute // 60
            end_m = end_minute % 60
            slot_end_time = time(end_h, end_m)

        # Check overlapping active appointment
        matched_appt: Appointment | None = None
        for appt in active_appointments:
            # Overlap condition on actual meeting date
            if appt.meeting_date == meeting_date and appt.status in ("SCHEDULED", "BUSY_BLOCKED", "RESCHEDULE_REQUESTED"):
                if slot_start_time < appt.end_time and slot_end_time > appt.start_time:
                    matched_appt = appt
                    break
            # Overlap condition on requested reschedule date (provisional hold)
            if appt.reschedule_requested_date == meeting_date and appt.status == "RESCHEDULE_REQUESTED":
                req_start = appt.reschedule_requested_start_time
                req_end = appt.reschedule_requested_end_time
                if req_start and req_end and slot_start_time < req_end and slot_end_time > req_start:
                    matched_appt = appt
                    break

        if matched_appt:
            if matched_appt.status == "BUSY_BLOCKED":
                slot_status = "BUSY_BLOCKED"
                busy_count += 1
            else:
                slot_status = "BOOKED"
                booked_count += 1

            can_view_details = is_admin or (
                current_user is not None
                and matched_appt.booked_by_user_id == current_user.id
            )

            booked_by_name = (
                matched_appt.booked_by.full_name
                if (can_view_details and matched_appt.booked_by)
                else None
            )
            booked_by_role = (
                matched_appt.staff_role if can_view_details else None
            )
            purpose = matched_appt.purpose if can_view_details else None
            appt_type = (
                matched_appt.appointment_type if can_view_details else None
            )
            appt_type_display = (
                TYPE_DISPLAY_MAP.get(matched_appt.appointment_type)
                if can_view_details
                else None
            )

            slots.append(
                {
                    "slot_index": slot_index,
                    "start_time": slot_start_time.strftime("%H:%M"),
                    "end_time": slot_end_time.strftime("%H:%M"),
                    "is_available": False,
                    "status": slot_status,
                    "appointment_id": matched_appt.id if can_view_details else None,
                    "appointment_type": appt_type,
                    "appointment_type_display": appt_type_display,
                    "booked_by_name": booked_by_name,
                    "booked_by_role": booked_by_role,
                    "purpose": purpose,
                }
            )
        else:
            slot_status = "AVAILABLE"
            available_count += 1
            slots.append(
                {
                    "slot_index": slot_index,
                    "start_time": slot_start_time.strftime("%H:%M"),
                    "end_time": slot_end_time.strftime("%H:%M"),
                    "is_available": True,
                    "status": slot_status,
                    "appointment_id": None,
                    "appointment_type": None,
                    "appointment_type_display": None,
                    "booked_by_name": None,
                    "booked_by_role": None,
                    "purpose": None,
                }
            )

        current_minute += slot_duration_minutes
        slot_index += 1

    return {
        "meeting_date": str(meeting_date),
        "slot_duration_minutes": slot_duration_minutes,
        "total_slots": len(slots),
        "available_slots": available_count,
        "booked_slots": booked_count,
        "busy_blocked_slots": busy_count,
        "slots": slots,
    }


def book_appointment(
    db: Session,
    user: User,
    meeting_date: date,
    start_time: time,
    end_time: time,
    appointment_type: str = "in_person",
    purpose: str | None = None,
) -> Appointment:
    # 1. Role validation: Admin/Owner cannot book appointments with themselves
    user_role = user.role.name if user.role else "unknown"
    if user_role in ("admin", "owner"):
        raise ValueError(
            "Admins and Owners cannot book meetings with themselves. "
            "Please use the '/appointments/admin/block-slot' API to reserve busy slots."
        )

    # 2. Time validation
    if start_time >= end_time:
        raise ValueError("start_time must be earlier than end_time.")

    # 3. Prevent past appointments
    today = date.today()
    if meeting_date < today:
        raise ValueError("Cannot book appointments for a past date.")

    # 4. Overlap & collision checking
    overlap = (
        db.query(Appointment)
        .filter(
            Appointment.meeting_date == meeting_date,
            Appointment.status.in_(["SCHEDULED", "BUSY_BLOCKED"]),
            Appointment.is_deleted.is_(False),
            Appointment.start_time < end_time,
            Appointment.end_time > start_time,
        )
        .first()
    )
    if overlap:
        state_label = (
            "busy / blocked by admin"
            if overlap.status == "BUSY_BLOCKED"
            else "already booked by another user"
        )
        raise ValueError(
            f"The slot {start_time.strftime('%H:%M')} - {end_time.strftime('%H:%M')} "
            f"on {meeting_date} is {state_label}. Please choose an available slot."
        )

    # 5. Create appointment
    appt = Appointment(
        booked_by_user_id=user.id,
        staff_role=user_role,
        meeting_date=meeting_date,
        start_time=start_time,
        end_time=end_time,
        appointment_type=appointment_type,
        purpose=purpose,
        status="SCHEDULED",
        created_by=user.id,
    )
    db.add(appt)
    db.commit()
    db.refresh(appt)
    return appt


def block_slot_by_admin(
    db: Session,
    admin: User,
    meeting_date: date,
    start_time: time,
    end_time: time,
    reason: str | None = None,
) -> Appointment:
    if start_time >= end_time:
        raise ValueError("start_time must be earlier than end_time.")

    # Cancel any existing scheduled meeting during this block with notice
    existing_scheduled = (
        db.query(Appointment)
        .filter(
            Appointment.meeting_date == meeting_date,
            Appointment.status == "SCHEDULED",
            Appointment.is_deleted.is_(False),
            Appointment.start_time < end_time,
            Appointment.end_time > start_time,
        )
        .all()
    )
    for existing in existing_scheduled:
        existing.status = "CANCELLED"
        existing.cancelled_by_user_id = admin.id
        existing.cancellation_reason = (
            f"Cancelled due to administrative block: {reason or 'Admin Busy'}"
        )
        existing.updated_by = admin.id

    admin_role = admin.role.name if admin.role else "admin"
    block_appt = Appointment(
        booked_by_user_id=admin.id,
        staff_role=admin_role,
        meeting_date=meeting_date,
        start_time=start_time,
        end_time=end_time,
        appointment_type="in_person",
        purpose=reason or "Admin Busy / Unavailable",
        status="BUSY_BLOCKED",
        created_by=admin.id,
    )
    db.add(block_appt)
    db.commit()
    db.refresh(block_appt)
    return block_appt


def cancel_appointment(
    db: Session,
    appointment_id: int,
    user: User,
    reason: str | None = None,
) -> Appointment:
    appt = (
        db.query(Appointment)
        .filter(Appointment.id == appointment_id, Appointment.is_deleted.is_(False))
        .first()
    )
    if not appt:
        raise LookupError(f"Appointment with ID {appointment_id} not found.")

    if appt.status == "CANCELLED":
        raise ValueError("This appointment is already cancelled.")

    is_admin = user.role and user.role.name in ("admin", "owner")
    if not is_admin and appt.booked_by_user_id != user.id:
        raise PermissionError("Access denied: You can only cancel your own appointments.")

    appt.status = "CANCELLED"
    appt.cancelled_by_user_id = user.id
    appt.cancellation_reason = reason or "Cancelled by user"
    appt.updated_by = user.id
    db.commit()
    db.refresh(appt)
    return appt


def update_appointment_status(
    db: Session,
    appointment_id: int,
    new_status: str,
    admin: User,
) -> Appointment:
    appt = (
        db.query(Appointment)
        .filter(Appointment.id == appointment_id, Appointment.is_deleted.is_(False))
        .first()
    )
    if not appt:
        raise LookupError(f"Appointment with ID {appointment_id} not found.")

    appt.status = new_status
    appt.updated_by = admin.id
    db.commit()
    db.refresh(appt)
    return appt


def list_my_appointments(db: Session, user_id: int) -> list[Appointment]:
    return (
        db.query(Appointment)
        .filter(
            Appointment.booked_by_user_id == user_id,
            Appointment.status != "BUSY_BLOCKED",
            Appointment.staff_role.notin_(["admin", "owner"]),
            Appointment.is_deleted.is_(False),
        )
        .order_by(Appointment.meeting_date.desc(), Appointment.start_time.desc())
        .all()
    )


def list_all_appointments(
    db: Session,
    meeting_date: date | None = None,
    from_date: date | None = None,
    to_date: date | None = None,
    status: str | None = None,
    staff_role: str | None = None,
    include_blocked: bool = False,
) -> list[Appointment]:
    query = db.query(Appointment).filter(Appointment.is_deleted.is_(False))

    # Exclude admin busy/blocked slots and admin self-records by default
    if not include_blocked and (not status or status.upper() != "BUSY_BLOCKED"):
        query = query.filter(
            Appointment.status != "BUSY_BLOCKED",
            Appointment.staff_role.notin_(["admin", "owner"]),
        )

    if meeting_date:
        query = query.filter(Appointment.meeting_date == meeting_date)
    if from_date:
        query = query.filter(Appointment.meeting_date >= from_date)
    if to_date:
        query = query.filter(Appointment.meeting_date <= to_date)
    if status:
        query = query.filter(Appointment.status == status.strip().upper())
    if staff_role:
        query = query.filter(Appointment.staff_role == staff_role.strip().lower())

    return query.order_by(Appointment.meeting_date.desc(), Appointment.start_time.desc()).all()


def list_blocked_slots(
    db: Session, meeting_date: date | None = None
) -> list[Appointment]:
    query = db.query(Appointment).filter(
        Appointment.status == "BUSY_BLOCKED",
        Appointment.is_deleted.is_(False),
    )
    if meeting_date:
        query = query.filter(Appointment.meeting_date == meeting_date)
    return query.order_by(
        Appointment.meeting_date.desc(), Appointment.start_time.desc()
    ).all()


def unblock_slot_by_admin(db: Session, block_id: int, admin: User) -> Appointment:
    block = (
        db.query(Appointment)
        .filter(
            Appointment.id == block_id,
            Appointment.status == "BUSY_BLOCKED",
            Appointment.is_deleted.is_(False),
        )
        .first()
    )
    if not block:
        raise LookupError(f"Blocked slot with ID {block_id} not found.")

    block.status = "CANCELLED"
    block.is_deleted = True
    block.cancelled_by_user_id = admin.id
    block.cancellation_reason = "Unblocked by Admin"
    block.updated_by = admin.id
    db.commit()
    db.refresh(block)
    return block


def reschedule_appointment(
    db: Session,
    appointment_id: int,
    user: User,
    new_meeting_date: date,
    new_start_time: time,
    new_end_time: time,
    reason: str | None = None,
) -> tuple[Appointment, str]:
    appt = (
        db.query(Appointment)
        .filter(Appointment.id == appointment_id, Appointment.is_deleted.is_(False))
        .first()
    )
    if not appt:
        raise LookupError(f"Appointment with ID {appointment_id} not found.")

    if appt.status in ("COMPLETED", "CANCELLED"):
        raise ValueError(f"Cannot reschedule an appointment with status '{appt.status}'.")

    is_admin = bool(user.role and user.role.name in ("admin", "owner"))
    if not is_admin and appt.booked_by_user_id != user.id:
        raise PermissionError("Access denied: You can only reschedule your own appointments.")

    if new_start_time >= new_end_time:
        raise ValueError("new_start_time must be earlier than new_end_time.")

    today = date.today()
    if new_meeting_date < today:
        raise ValueError("Cannot reschedule appointments to a past date.")

    # Check collision for new slot (excluding current appointment itself)
    conflict = (
        db.query(Appointment)
        .filter(
            Appointment.id != appt.id,
            Appointment.is_deleted.is_(False),
            or_(
                and_(
                    Appointment.meeting_date == new_meeting_date,
                    Appointment.status.in_(["SCHEDULED", "BUSY_BLOCKED", "RESCHEDULE_REQUESTED"]),
                    Appointment.start_time < new_end_time,
                    Appointment.end_time > new_start_time,
                ),
                and_(
                    Appointment.reschedule_requested_date == new_meeting_date,
                    Appointment.status == "RESCHEDULE_REQUESTED",
                    Appointment.reschedule_requested_start_time < new_end_time,
                    Appointment.reschedule_requested_end_time > new_start_time,
                ),
            ),
        )
        .first()
    )
    if conflict:
        state_label = (
            "busy / blocked by admin"
            if conflict.status == "BUSY_BLOCKED"
            else "already booked or reserved"
        )
        raise ValueError(
            f"The slot {new_start_time.strftime('%H:%M')} - {new_end_time.strftime('%H:%M')} "
            f"on {new_meeting_date} is {state_label}. Please choose an available slot."
        )

    if is_admin:
        # Admin direct 1-click reschedule (Instant confirmation)
        appt.meeting_date = new_meeting_date
        appt.start_time = new_start_time
        appt.end_time = new_end_time
        appt.status = "SCHEDULED"
        appt.reschedule_requested_date = None
        appt.reschedule_requested_start_time = None
        appt.reschedule_requested_end_time = None
        appt.reschedule_reason = reason
        appt.reschedule_reviewed_by_id = user.id
        appt.reschedule_review_notes = f"Directly rescheduled by Admin ({user.full_name})"
        appt.updated_by = user.id
        db.commit()
        db.refresh(appt)
        return appt, "Appointment rescheduled directly by Admin."
    else:
        # Staff 1-click reschedule request (Requires Admin confirmation)
        appt.status = "RESCHEDULE_REQUESTED"
        appt.reschedule_requested_date = new_meeting_date
        appt.reschedule_requested_start_time = new_start_time
        appt.reschedule_requested_end_time = new_end_time
        appt.reschedule_reason = reason
        appt.reschedule_reviewed_by_id = None
        appt.reschedule_review_notes = None
        appt.updated_by = user.id
        db.commit()
        db.refresh(appt)
        return appt, "Reschedule request submitted successfully. Awaiting Admin confirmation."


def review_reschedule_request(
    db: Session,
    appointment_id: int,
    admin: User,
    action: str,
    notes: str | None = None,
) -> tuple[Appointment, str]:
    appt = (
        db.query(Appointment)
        .filter(Appointment.id == appointment_id, Appointment.is_deleted.is_(False))
        .first()
    )
    if not appt:
        raise LookupError(f"Appointment with ID {appointment_id} not found.")

    if appt.status != "RESCHEDULE_REQUESTED":
        raise ValueError(
            f"Appointment does not have a pending reschedule request (current status: '{appt.status}')."
        )

    clean_action = action.strip().upper()
    if clean_action == "APPROVE":
        if (
            not appt.reschedule_requested_date
            or not appt.reschedule_requested_start_time
            or not appt.reschedule_requested_end_time
        ):
            raise ValueError("Incomplete reschedule request data on appointment.")

        # Check collision again just before confirming
        conflict = (
            db.query(Appointment)
            .filter(
                Appointment.id != appt.id,
                Appointment.is_deleted.is_(False),
                Appointment.meeting_date == appt.reschedule_requested_date,
                Appointment.status.in_(["SCHEDULED", "BUSY_BLOCKED"]),
                Appointment.start_time < appt.reschedule_requested_end_time,
                Appointment.end_time > appt.reschedule_requested_start_time,
            )
            .first()
        )
        if conflict:
            raise ValueError(
                f"Requested slot on {appt.reschedule_requested_date} is no longer available."
            )

        # Move to new date/time & confirm
        appt.meeting_date = appt.reschedule_requested_date
        appt.start_time = appt.reschedule_requested_start_time
        appt.end_time = appt.reschedule_requested_end_time
        appt.status = "SCHEDULED"
        appt.reschedule_reviewed_by_id = admin.id
        appt.reschedule_review_notes = notes or "Reschedule approved by Admin"
        appt.reschedule_requested_date = None
        appt.reschedule_requested_start_time = None
        appt.reschedule_requested_end_time = None
        appt.updated_by = admin.id
        db.commit()
        db.refresh(appt)
        return appt, "Reschedule request approved. Meeting moved to new date/time."

    elif clean_action == "REJECT":
        # Keep original appointment, reject request
        appt.status = "SCHEDULED"
        appt.reschedule_reviewed_by_id = admin.id
        appt.reschedule_review_notes = notes or "Reschedule request rejected by Admin"
        appt.reschedule_requested_date = None
        appt.reschedule_requested_start_time = None
        appt.reschedule_requested_end_time = None
        appt.updated_by = admin.id
        db.commit()
        db.refresh(appt)
        return appt, "Reschedule request rejected. Original appointment remains scheduled."
    else:
        raise ValueError(f"Invalid review action '{action}'. Must be 'APPROVE' or 'REJECT'.")


def list_pending_reschedules(db: Session) -> list[Appointment]:
    return (
        db.query(Appointment)
        .filter(
            Appointment.status == "RESCHEDULE_REQUESTED",
            Appointment.is_deleted.is_(False),
        )
        .order_by(
            Appointment.reschedule_requested_date.asc(),
            Appointment.reschedule_requested_start_time.asc(),
        )
        .all()
    )

