import calendar
import json
import logging
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Optional

from fastapi import UploadFile
from sqlalchemy import and_, func, or_
from sqlalchemy.orm import Session

from app.notifications.service import notification_service
from app.attendance.models import (
    AttendanceAuditLog,
    AttendanceQRLocation,
    AttendanceRecord,
    AttendanceScanEvent,
    AttendanceShift,
    AttendanceShiftAssignment,
    MonthlyAttendanceStatement,
    MonthlyAttendanceStatementItem,
)
from app.attendance.schemas import (
    AttendanceLocationOut,
    AttendanceRecordOut,
    HRAttendanceCorrectionRequest,
    HRManualEntryRequest,
    MyMonthlySummaryOut,
    TodayDutyStatusOut,
)
from app.auth.models import User
from app.core.uploads import upload_image_to_cloudinary

logger = logging.getLogger(__name__)

IST = timezone(timedelta(hours=5, minutes=30))
DAILY_CYCLE_CUTOFF_HOUR_IST = 0  # 12:00 AM IST (Midnight) daily cycle reset


def _to_utc(dt: Optional[datetime]) -> datetime:
    if dt is None:
        return datetime.now(timezone.utc)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _to_ist(dt: Optional[datetime]) -> datetime:
    return _to_utc(dt).astimezone(IST)


def get_attendance_cycle_date(dt: Optional[datetime] = None) -> date:
    """
    Attendance day resets daily at 12:00 AM IST (Midnight):
      - Each calendar day runs from 00:00:00 IST to 23:59:59 IST.
    """
    return _to_ist(dt).date()


def get_attendance_cycle_bounds(cycle_date: date) -> tuple[datetime, datetime]:
    """Returns (cycle_start_ist, cycle_end_ist) for a 12:00 AM -> 12:00 AM IST cycle."""
    cycle_start = datetime(
        cycle_date.year,
        cycle_date.month,
        cycle_date.day,
        DAILY_CYCLE_CUTOFF_HOUR_IST,
        0,
        0,
        tzinfo=IST,
    )
    return cycle_start, cycle_start + timedelta(days=1)


def _format_time_display(dt: Optional[datetime]) -> str:
    if dt is None:
        return "N/A"
    return _to_ist(dt).strftime("%I:%M %p")


def _format_duration_hms(total_seconds: int) -> str:
    secs = max(0, int(total_seconds))
    hours = secs // 3600
    minutes = (secs % 3600) // 60
    rem_secs = secs % 60
    return f"{hours:02d}h {minutes:02d}m {rem_secs:02d}s"


OVERNIGHT_GRACE_BUFFER_HOURS = 4


def _shift_window_ist(shift: AttendanceShift, shift_date: date) -> tuple[datetime, datetime]:
    """Returns (shift_start_ist, shift_end_ist) for a given shift_date."""
    start_dt = datetime.combine(shift_date, shift.start_time, tzinfo=IST)
    overnight = bool(shift.is_overnight or shift.end_time <= shift.start_time)
    end_date = shift_date + timedelta(days=1) if overnight else shift_date
    end_dt = datetime.combine(end_date, shift.end_time, tzinfo=IST)
    return start_dt, end_dt


def _is_overnight_record_still_active(rec: AttendanceRecord, now_ist: datetime) -> bool:
    """Keep overnight shift sessions (e.g. 22:00-06:00) open past 12 AM until shift end + buffer."""
    if not rec.shift:
        return False
    overnight = bool(rec.shift.is_overnight or rec.shift.end_time <= rec.shift.start_time)
    if not overnight:
        return False
    _, shift_end_ist = _shift_window_ist(rec.shift, rec.attendance_date)
    return now_ist <= shift_end_ist + timedelta(hours=OVERNIGHT_GRACE_BUFFER_HOURS)


def _find_active_open_session(
    db: Session,
    user_id: int,
    cycle_date: date,
    now_ist: datetime,
) -> Optional[AttendanceRecord]:
    """Find user's active ON_DUTY session for today, or yesterday if it is an active overnight shift."""
    rec = (
        db.query(AttendanceRecord)
        .filter(
            AttendanceRecord.user_id == user_id,
            AttendanceRecord.attendance_date == cycle_date,
            AttendanceRecord.status == "ON_DUTY",
            AttendanceRecord.punch_out_time.is_(None),
            AttendanceRecord.is_deleted.is_(False),
        )
        .order_by(AttendanceRecord.punch_in_time.desc())
        .first()
    )
    if rec:
        return rec

    prev_rec = (
        db.query(AttendanceRecord)
        .filter(
            AttendanceRecord.user_id == user_id,
            AttendanceRecord.attendance_date == cycle_date - timedelta(days=1),
            AttendanceRecord.status == "ON_DUTY",
            AttendanceRecord.punch_out_time.is_(None),
            AttendanceRecord.is_deleted.is_(False),
        )
        .order_by(AttendanceRecord.punch_in_time.desc())
        .first()
    )
    if prev_rec and _is_overnight_record_still_active(prev_rec, now_ist):
        return prev_rec
    return None


def close_stale_open_sessions(
    db: Session,
    current_cycle_date: date,
    user_id: Optional[int] = None,
    now_override: Optional[datetime] = None,
) -> int:
    """
    Auto-close any unclosed ON_DUTY sessions from previous days
    (before the current 12:00 AM IST midnight cutoff) so stale punch-ins stop
    counting hours forever and punch_out remains None (displayed as 'N/A').
    Overnight shift sessions (e.g. 22:00-06:00) remain open past midnight until shift end + buffer.
    """
    now_ist = _to_ist(now_override)
    query = db.query(AttendanceRecord).filter(
        AttendanceRecord.status == "ON_DUTY",
        AttendanceRecord.punch_out_time.is_(None),
        AttendanceRecord.is_deleted.is_(False),
        AttendanceRecord.attendance_date < current_cycle_date,
    )
    if user_id is not None:
        query = query.filter(AttendanceRecord.user_id == user_id)

    stale_records = query.all()
    if not stale_records:
        return 0

    closed_count = 0
    for rec in stale_records:
        if _is_overnight_record_still_active(rec, now_ist):
            continue
        rec.status = "INCOMPLETE"
        rec.gross_duration_minutes = 0
        rec.net_duration_minutes = 0
        rec.overtime_minutes = 0
        if not rec.manual_reason:
            rec.manual_reason = "Auto-closed at 12:00 AM IST midnight cutoff (no punch-out recorded)"
        closed_count += 1

    if closed_count:
        db.commit()
    return closed_count


def ensure_default_shifts_and_locations(db: Session) -> None:
    """
    Seeds 3 standard 8-hour factory shifts (Morning, Evening, Night) and QR locations if none exist.
    """
    # 1. Shifts (3 x 8-hour slots covering 24 hours)
    if db.query(AttendanceShift).count() == 0:
        shifts = [
            AttendanceShift(
                name="Morning Shift (8h)",
                code="SHIFT_MORNING",
                start_time=time(6, 0),
                end_time=time(14, 0),
                is_overnight=False,
                grace_period_minutes=15,
                break_duration_minutes=0,
                full_day_minimum_minutes=480,
                half_day_minimum_minutes=240,
                is_active=True,
            ),
            AttendanceShift(
                name="Evening Shift (8h)",
                code="SHIFT_EVENING",
                start_time=time(14, 0),
                end_time=time(22, 0),
                is_overnight=False,
                grace_period_minutes=15,
                break_duration_minutes=0,
                full_day_minimum_minutes=480,
                half_day_minimum_minutes=240,
                is_active=True,
            ),
            AttendanceShift(
                name="Night Shift (8h)",
                code="SHIFT_NIGHT",
                start_time=time(22, 0),
                end_time=time(6, 0),
                is_overnight=True,
                grace_period_minutes=15,
                break_duration_minutes=0,
                full_day_minimum_minutes=480,
                half_day_minimum_minutes=240,
                is_active=True,
            ),
        ]
        db.add_all(shifts)
        db.commit()

    # 2. QR Locations
    if db.query(AttendanceQRLocation).count() == 0:
        locations = [
            AttendanceQRLocation(
                location_code="GATE_QR_001",
                location_name="Main Gate Security Booth",
                qr_token="qr_token_gate_main_001",
                permitted_departments="all",
                is_active=True,
            ),
            AttendanceQRLocation(
                location_code="WEIGHBRIDGE_QR_001",
                location_name="Dharamkanta / Weighbridge Booth",
                qr_token="qr_token_weighbridge_001",
                permitted_departments="all",
                is_active=True,
            ),
            AttendanceQRLocation(
                location_code="GODOWN_QR_001",
                location_name="Godown Office",
                qr_token="qr_token_godown_001",
                permitted_departments="all",
                is_active=True,
            ),
            AttendanceQRLocation(
                location_code="PACKAGING_QR_001",
                location_name="Packaging Area",
                qr_token="qr_token_packaging_001",
                permitted_departments="all",
                is_active=True,
            ),
        ]
        db.add_all(locations)
        db.commit()


def get_user_effective_shift(db: Session, user_id: int, current_dt: datetime) -> Optional[AttendanceShift]:
    """
    Finds an explicitly assigned active shift for a user.
    Returns None by default (Shift-Free Mode) when no shift is assigned.
    """
    current_date = current_dt.date()
    assignment = (
        db.query(AttendanceShiftAssignment)
        .filter(
            AttendanceShiftAssignment.user_id == user_id,
            AttendanceShiftAssignment.effective_from <= current_date,
            or_(
                AttendanceShiftAssignment.effective_to.is_(None),
                AttendanceShiftAssignment.effective_to >= current_date,
            ),
            AttendanceShiftAssignment.is_deleted.is_(False),
        )
        .order_by(AttendanceShiftAssignment.effective_from.desc())
        .first()
    )
    if assignment and assignment.shift and assignment.shift.is_active:
        return assignment.shift

    return None


def _build_selfie_url(stored_value: Optional[str]) -> Optional[str]:
    if not stored_value:
        return None
    if stored_value.startswith(("http://", "https://")):
        return stored_value
    return f"/media/{stored_value.lstrip('/')}"


def _build_location_out(
    latitude: Optional[float],
    longitude: Optional[float],
    accuracy_meters: Optional[float] = None,
    address: Optional[str] = None,
) -> Optional[AttendanceLocationOut]:
    if latitude is None or longitude is None:
        return None
    return AttendanceLocationOut(
        latitude=latitude,
        longitude=longitude,
        accuracy_meters=accuracy_meters,
        address=address,
        google_maps_url=f"https://maps.google.com/?q={latitude},{longitude}",
    )


def _validate_and_save_selfie(
    method: str,
    selfie_file: Optional[UploadFile],
    latitude: Optional[float],
    longitude: Optional[float],
) -> Optional[str]:
    if method == "SELFIE_GPS":
        if selfie_file is None or not selfie_file.filename:
            raise ValueError("A live selfie photo is required for selfie attendance.")
        if latitude is None or longitude is None:
            raise ValueError("Current GPS latitude and longitude are required.")

    if latitude is not None and not (-90.0 <= float(latitude) <= 90.0):
        raise ValueError("Invalid GPS latitude (must be between -90 and 90).")
    if longitude is not None and not (-180.0 <= float(longitude) <= 180.0):
        raise ValueError("Invalid GPS longitude (must be between -180 and 180).")

    if selfie_file is not None and selfie_file.filename:
        return upload_image_to_cloudinary(selfie_file)
    return None


def format_record_out(record: AttendanceRecord) -> AttendanceRecordOut:
    user_name = record.user.full_name if record.user else None
    user_role = record.user.role.name if record.user and record.user.role else None
    user_mobile = record.user.mobile if record.user else None
    shift_name = record.shift.name if record.shift else None
    qr_code = record.qr_location.location_code if record.qr_location else None
    qr_name = record.qr_location.location_name if record.qr_location else None
    marked_by_name = record.marked_by.full_name if record.marked_by else None

    return AttendanceRecordOut(
        id=record.id,
        user_id=record.user_id,
        user_name=user_name,
        user_role=user_role,
        user_mobile=user_mobile,
        shift_name=shift_name,
        attendance_date=record.attendance_date,
        punch_in_time=record.punch_in_time,
        punch_out_time=record.punch_out_time,
        punch_in_display=_format_time_display(record.punch_in_time),
        punch_out_display=_format_time_display(record.punch_out_time),
        punch_in_method=record.punch_in_method,
        punch_out_method=record.punch_out_method,
        punch_in_selfie_url=_build_selfie_url(record.punch_in_selfie),
        punch_out_selfie_url=_build_selfie_url(record.punch_out_selfie),
        punch_in_location=_build_location_out(
            record.punch_in_latitude,
            record.punch_in_longitude,
            record.punch_in_accuracy_m,
            record.punch_in_address,
        ),
        punch_out_location=_build_location_out(
            record.punch_out_latitude,
            record.punch_out_longitude,
            record.punch_out_accuracy_m,
            record.punch_out_address,
        ),
        qr_location_code=qr_code,
        qr_location_name=qr_name,
        gross_duration_minutes=record.gross_duration_minutes,
        net_duration_minutes=record.net_duration_minutes,
        late_minutes=record.late_minutes,
        overtime_minutes=record.overtime_minutes,
        status=record.status,
        marked_by_name=marked_by_name,
        manual_reason=record.manual_reason,
    )


# ---------------- Employee Punch In / Out Service ---------------- #

def punch_in(
    db: Session,
    user: User,
    method: str = "SELF_BUTTON",
    qr_token: Optional[str] = None,
    device_meta: Optional[str] = None,
    selfie_file: Optional[UploadFile] = None,
    latitude: Optional[float] = None,
    longitude: Optional[float] = None,
    accuracy_meters: Optional[float] = None,
    location_address: Optional[str] = None,
    now_override: Optional[datetime] = None,
) -> AttendanceRecord:
    ensure_default_shifts_and_locations(db)

    now_utc = _to_utc(now_override)
    now_ist = _to_ist(now_utc)
    cycle_date = get_attendance_cycle_date(now_utc)

    # 1. Auto-close any expired ON_DUTY sessions (respecting active overnight shifts)
    close_stale_open_sessions(db, cycle_date, user_id=user.id, now_override=now_utc)

    # 2. Prevent duplicate check-in or multiple sessions within the same cycle / active overnight shift
    active_session = _find_active_open_session(db, user.id, cycle_date, now_ist)
    if active_session:
        raise ValueError("You are already checked in. Please punch out before starting a new duty session.")

    completed_today = (
        db.query(AttendanceRecord)
        .filter(
            AttendanceRecord.user_id == user.id,
            AttendanceRecord.attendance_date == cycle_date,
            AttendanceRecord.punch_out_time.is_not(None),
            AttendanceRecord.status != "ABSENT",
            AttendanceRecord.is_deleted.is_(False),
        )
        .first()
    )
    if completed_today:
        raise ValueError(
            "You have already completed today's duty session. A new punch-in opens daily after 12:00 AM IST."
        )

    qr_location = None

    # 2. QR Validation if method is QR_SCAN
    if method == "QR_SCAN":
        if not qr_token:
            raise ValueError("QR token is required for QR_SCAN punch in.")
        clean_token = qr_token.strip()
        qr_location = (
            db.query(AttendanceQRLocation)
            .filter(AttendanceQRLocation.qr_token == clean_token, AttendanceQRLocation.is_active.is_(True))
            .first()
        )
        if not qr_location:
            # Log failed scan attempt
            scan_event = AttendanceScanEvent(
                user_id=user.id,
                scanned_token=clean_token,
                event_type="PUNCH_IN",
                validation_status="INVALID_TOKEN",
                device_meta=device_meta,
            )
            db.add(scan_event)
            db.commit()
            raise ValueError("Invalid or unrecognized mill QR code.")

        # Check department permission
        perm = qr_location.permitted_departments or "all"
        user_role = (user.role.name if user.role else "").lower()
        if perm != "all" and user_role not in [p.strip().lower() for p in perm.split(",")]:
            scan_event = AttendanceScanEvent(
                user_id=user.id,
                qr_location_id=qr_location.id,
                scanned_token=clean_token,
                event_type="PUNCH_IN",
                validation_status="UNAUTHORIZED_LOCATION",
                device_meta=device_meta,
            )
            db.add(scan_event)
            db.commit()
            raise ValueError(f"You are not permitted to punch in at location '{qr_location.location_name}'.")

        # Log successful scan
        db.add(
            AttendanceScanEvent(
                user_id=user.id,
                qr_location_id=qr_location.id,
                scanned_token=clean_token,
                event_type="PUNCH_IN",
                validation_status="SUCCESS",
                device_meta=device_meta,
            )
        )

    # 3. Validate GPS & save selfie image (if SELFIE_GPS or file supplied)
    clean_address = location_address.strip() if location_address and location_address.strip() else None
    selfie_path = _validate_and_save_selfie(method, selfie_file, latitude, longitude)

    # 4. Resolve shift, attendance date (for overnight post-midnight punch-in), & late minutes
    shift = get_user_effective_shift(db, user.id, now_ist)
    record_date = cycle_date
    late_minutes = 0
    if shift:
        overnight = bool(shift.is_overnight or shift.end_time <= shift.start_time)
        if overnight and now_ist.time() < shift.end_time:
            record_date = cycle_date - timedelta(days=1)
        shift_start_ist, _ = _shift_window_ist(shift, record_date)
        allowed_start_ist = shift_start_ist + timedelta(minutes=shift.grace_period_minutes)
        if now_ist > allowed_start_ist:
            late_minutes = int((now_ist - shift_start_ist).total_seconds() // 60)

    # 5. Create new AttendanceRecord for the active cycle / shift date
    record = AttendanceRecord(
        user_id=user.id,
        shift_id=shift.id if shift else None,
        attendance_date=record_date,
        punch_in_time=now_utc,
        punch_in_method=method,
        punch_in_selfie=selfie_path,
        punch_in_latitude=float(latitude) if latitude is not None else None,
        punch_in_longitude=float(longitude) if longitude is not None else None,
        punch_in_accuracy_m=float(accuracy_meters) if accuracy_meters is not None else None,
        punch_in_address=clean_address,
        qr_location_id=qr_location.id if qr_location else None,
        late_minutes=max(0, late_minutes),
        status="ON_DUTY",
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def punch_out(
    db: Session,
    user: User,
    method: str = "SELF_BUTTON",
    qr_token: Optional[str] = None,
    device_meta: Optional[str] = None,
    selfie_file: Optional[UploadFile] = None,
    latitude: Optional[float] = None,
    longitude: Optional[float] = None,
    accuracy_meters: Optional[float] = None,
    location_address: Optional[str] = None,
    now_override: Optional[datetime] = None,
) -> AttendanceRecord:
    now_utc = _to_utc(now_override)
    now_ist = _to_ist(now_utc)
    cycle_date = get_attendance_cycle_date(now_utc)

    # Auto-close any expired open sessions (respecting active overnight shifts)
    close_stale_open_sessions(db, cycle_date, user_id=user.id, now_override=now_utc)

    # 1. Find active session within current cycle or active overnight shift
    record = _find_active_open_session(db, user.id, cycle_date, now_ist)
    if not record:
        raise ValueError("No active duty session found. You must punch in first.")

    # 2. QR validation if method is QR_SCAN
    if method == "QR_SCAN":
        if not qr_token:
            raise ValueError("QR token is required for QR_SCAN punch out.")
        clean_token = qr_token.strip()
        qr_location = (
            db.query(AttendanceQRLocation)
            .filter(AttendanceQRLocation.qr_token == clean_token, AttendanceQRLocation.is_active.is_(True))
            .first()
        )
        if not qr_location:
            db.add(
                AttendanceScanEvent(
                    user_id=user.id,
                    scanned_token=clean_token,
                    event_type="PUNCH_OUT",
                    validation_status="INVALID_TOKEN",
                    device_meta=device_meta,
                )
            )
            db.commit()
            raise ValueError("Invalid or unrecognized mill QR code.")

        db.add(
            AttendanceScanEvent(
                user_id=user.id,
                qr_location_id=qr_location.id,
                scanned_token=clean_token,
                event_type="PUNCH_OUT",
                validation_status="SUCCESS",
                device_meta=device_meta,
            )
        )

    # 2b. Validate GPS & save exit selfie if provided / required
    clean_address = location_address.strip() if location_address and location_address.strip() else None
    selfie_path = _validate_and_save_selfie(method, selfie_file, latitude, longitude)

    # 3. Calculate working hours (Shift-Free Mode uses exact worked minutes without forced break deduction)
    gross_minutes = int((_to_utc(now_utc) - _to_utc(record.punch_in_time)).total_seconds() / 60)
    break_mins = 0
    if record.shift and gross_minutes >= 240:  # Only apply shift break deduction when a shift is assigned
        break_mins = record.shift.break_duration_minutes
    net_minutes = max(0, gross_minutes - break_mins)

    # 4. Determine final status
    final_status = "PRESENT"
    overtime_minutes = 0
    if record.shift:
        if net_minutes < record.shift.half_day_minimum_minutes:
            final_status = "HALF_DAY"
        elif net_minutes < record.shift.full_day_minimum_minutes:
            final_status = "HALF_DAY"
        else:
            final_status = "PRESENT"
            overtime_minutes = max(0, net_minutes - record.shift.full_day_minimum_minutes)
    else:
        # Shift-free standard daily threshold: >= 8h (480 mins) -> PRESENT, < 8h -> HALF_DAY
        if net_minutes >= 480:
            final_status = "PRESENT"
            overtime_minutes = net_minutes - 480  
        else:
            final_status = "HALF_DAY"

    record.punch_out_time = now_utc
    record.punch_out_method = method
    record.punch_out_selfie = selfie_path
    record.punch_out_latitude = float(latitude) if latitude is not None else None
    record.punch_out_longitude = float(longitude) if longitude is not None else None
    record.punch_out_accuracy_m = float(accuracy_meters) if accuracy_meters is not None else None
    record.punch_out_address = clean_address
    record.gross_duration_minutes = gross_minutes
    record.net_duration_minutes = net_minutes
    record.overtime_minutes = overtime_minutes
    record.status = final_status

    db.commit()
    db.refresh(record)
    return record


def get_today_duty_status(
    db: Session,
    user: User,
    now_override: Optional[datetime] = None,
) -> TodayDutyStatusOut:
    now_utc = _to_utc(now_override)
    now_ist = _to_ist(now_utc)
    cycle_date = get_attendance_cycle_date(now_utc)
    cycle_start, cycle_end = get_attendance_cycle_bounds(cycle_date)

    # Close any expired stale open sessions (keeping active overnight shift open past midnight)
    close_stale_open_sessions(db, cycle_date, user_id=user.id, now_override=now_utc)

    user_role = user.role.name if user.role else "unknown"

    # Look for active overnight session first, then today's cycle record
    record = _find_active_open_session(db, user.id, cycle_date, now_ist)
    if not record:
        record = (
            db.query(AttendanceRecord)
            .filter(
                AttendanceRecord.user_id == user.id,
                AttendanceRecord.attendance_date == cycle_date,
                AttendanceRecord.is_deleted.is_(False),
            )
            .order_by(AttendanceRecord.punch_in_time.desc())
            .first()
        )

    if not record:
        shift = get_user_effective_shift(db, user.id, now_ist)
        shift_timings = f"{shift.start_time.strftime('%H:%M')} - {shift.end_time.strftime('%H:%M')}" if shift else None
        return TodayDutyStatusOut(
            attendance_date=cycle_date,
            cycle_start=cycle_start,
            cycle_end=cycle_end,
            user_id=user.id,
            user_name=user.full_name,
            role=user_role,
            status="NOT_CHECKED_IN",
            can_punch_in=True,
            can_punch_out=False,
            shift_name=shift.name if shift else None,
            shift_timings=shift_timings,
            on_duty_since=None,
            punch_in_time=None,
            punch_out_time=None,
            punch_in_display="N/A",
            punch_out_display="N/A",
            is_live_counting=False,
            elapsed_minutes=0,
            todays_working_seconds=0,
            todays_working_minutes=0,
            todays_working_hours=0.0,
            todays_working_formatted=_format_duration_hms(0),
            server_time=now_ist,
            attendance_record=None,
        )

    shift_name = record.shift.name if record.shift else None
    shift_timings = (
        f"{record.shift.start_time.strftime('%H:%M')} - {record.shift.end_time.strftime('%H:%M')}"
        if record.shift
        else None
    )

    is_live = record.status == "ON_DUTY" and record.punch_out_time is None
    if is_live:
        working_seconds = max(0, int((now_utc - _to_utc(record.punch_in_time)).total_seconds()))
    elif record.punch_in_time and record.punch_out_time:
        working_seconds = max(
            0, int((_to_utc(record.punch_out_time) - _to_utc(record.punch_in_time)).total_seconds())
        )
    else:
        working_seconds = 0

    working_minutes = working_seconds // 60
    working_hours = round(working_seconds / 3600.0, 2)

    return TodayDutyStatusOut(
        attendance_date=cycle_date,
        cycle_start=cycle_start,
        cycle_end=cycle_end,
        user_id=user.id,
        user_name=user.full_name,
        role=user_role,
        status=record.status,
        can_punch_in=record.status == "ABSENT",
        can_punch_out=is_live,
        shift_name=shift_name,
        shift_timings=shift_timings,
        on_duty_since=record.punch_in_time if is_live else None,
        punch_in_time=record.punch_in_time,
        punch_out_time=record.punch_out_time,
        punch_in_display=_format_time_display(record.punch_in_time),
        punch_out_display=_format_time_display(record.punch_out_time),
        punch_in_selfie_url=_build_selfie_url(record.punch_in_selfie),
        punch_out_selfie_url=_build_selfie_url(record.punch_out_selfie),
        punch_in_location=_build_location_out(
            record.punch_in_latitude,
            record.punch_in_longitude,
            record.punch_in_accuracy_m,
            record.punch_in_address,
        ),
        punch_out_location=_build_location_out(
            record.punch_out_latitude,
            record.punch_out_longitude,
            record.punch_out_accuracy_m,
            record.punch_out_address,
        ),
        is_live_counting=is_live,
        elapsed_minutes=working_minutes if is_live else 0,
        todays_working_seconds=working_seconds,
        todays_working_minutes=working_minutes,
        todays_working_hours=working_hours,
        todays_working_formatted=_format_duration_hms(working_seconds),
        server_time=now_ist,
        attendance_record=format_record_out(record),
    )


def get_my_monthly_summary(db: Session, user: User, month: int, year: int) -> MyMonthlySummaryOut:
    records = (
        db.query(AttendanceRecord)
        .filter(
            AttendanceRecord.user_id == user.id,
            func.extract("month", AttendanceRecord.attendance_date) == month,
            func.extract("year", AttendanceRecord.attendance_date) == year,
            AttendanceRecord.is_deleted.is_(False),
        )
        .all()
    )

    present_count = 0.0
    half_day_count = 0
    absent_count = 0.0
    late_count = 0
    total_net_minutes = 0
    total_ot_minutes = 0

    for r in records:
        if r.status == "PRESENT":
            present_count += 1.0
        elif r.status == "HALF_DAY":
            half_day_count += 1
            present_count += 0.5
        elif r.status == "ABSENT":
            absent_count += 1.0
        if r.late_minutes > 0:
            late_count += 1
        total_net_minutes += r.net_duration_minutes
        total_ot_minutes += r.overtime_minutes

    return MyMonthlySummaryOut(
        month=month,
        year=year,
        total_calendar_days=calendar.monthrange(year, month)[1],
        present_days=present_count,
        absent_days=absent_count,
        half_days=half_day_count,
        late_arrivals=late_count,
        total_net_hours=round(total_net_minutes / 60.0, 2),
        overtime_hours=round(total_ot_minutes / 60.0, 2),
    )


# ---------------- HR Management Services ---------------- #

def hr_manual_entry(db: Session, hr_user: User, payload: HRManualEntryRequest) -> AttendanceRecord:
    target = db.get(User, payload.target_user_id)
    if not target or target.is_deleted:
        raise LookupError(f"Target employee with ID {payload.target_user_id} not found.")

    shift = get_user_effective_shift(
        db, target.id, datetime.combine(payload.attendance_date, time(9, 0), tzinfo=timezone.utc)
    )

    # Parse punch times
    p_in_time = None
    if payload.punch_in_time:
        try:
            if "T" in payload.punch_in_time:
                p_in_time = datetime.fromisoformat(payload.punch_in_time)
            else:
                h, m = map(int, payload.punch_in_time.split(":")[:2])
                p_in_time = datetime.combine(payload.attendance_date, time(h, m), tzinfo=timezone.utc)
        except Exception:
            p_in_time = datetime.combine(payload.attendance_date, time(8, 0), tzinfo=timezone.utc)
    else:
        p_in_time = datetime.combine(payload.attendance_date, time(8, 0), tzinfo=timezone.utc)

    p_out_time = None
    if payload.punch_out_time:
        try:
            if "T" in payload.punch_out_time:
                p_out_time = datetime.fromisoformat(payload.punch_out_time)
            else:
                h, m = map(int, payload.punch_out_time.split(":")[:2])
                p_out_time = datetime.combine(payload.attendance_date, time(h, m), tzinfo=timezone.utc)
        except Exception:
            p_out_time = datetime.combine(payload.attendance_date, time(18, 0), tzinfo=timezone.utc)
    elif payload.action in ["FULL_DAY_RECORD", "PUNCH_OUT"]:
        p_out_time = datetime.combine(payload.attendance_date, time(18, 0), tzinfo=timezone.utc)

    gross_mins = 0
    net_mins = 0
    if p_out_time and p_in_time:
        gross_mins = max(0, int((_to_utc(p_out_time) - _to_utc(p_in_time)).total_seconds() / 60))
        net_mins = max(0, gross_mins - 60)

    # Check for existing record on this date
    existing = (
        db.query(AttendanceRecord)
        .filter(
            AttendanceRecord.user_id == target.id,
            AttendanceRecord.attendance_date == payload.attendance_date,
            AttendanceRecord.is_deleted.is_(False),
        )
        .first()
    )

    if existing:
        old_val = json.dumps({"status": existing.status, "punch_in": str(existing.punch_in_time)})
        existing.punch_in_time = p_in_time
        existing.punch_out_time = p_out_time
        existing.punch_in_method = "HR_MANUAL"
        existing.punch_out_method = "HR_MANUAL" if p_out_time else None
        existing.status = payload.status
        existing.marked_by_user_id = hr_user.id
        existing.manual_reason = payload.reason
        existing.gross_duration_minutes = gross_mins
        existing.net_duration_minutes = net_mins
        db.commit()
        db.refresh(existing)
        record = existing
    else:
        old_val = None
        record = AttendanceRecord(
            user_id=target.id,
            shift_id=shift.id if shift else None,
            attendance_date=payload.attendance_date,
            punch_in_time=p_in_time,
            punch_out_time=p_out_time,
            punch_in_method="HR_MANUAL",
            punch_out_method="HR_MANUAL" if p_out_time else None,
            gross_duration_minutes=gross_mins,
            net_duration_minutes=net_mins,
            status=payload.status,
            marked_by_user_id=hr_user.id,
            manual_reason=payload.reason,
        )
        db.add(record)
        db.commit()
        db.refresh(record)

    # Write audit log
    audit = AttendanceAuditLog(
        attendance_record_id=record.id,
        action_type=f"MANUAL_{payload.action}",
        old_values=old_val,
        new_values=json.dumps({"status": record.status, "reason": payload.reason}),
        changed_by_user_id=hr_user.id,
        reason=payload.reason,
    )
    db.add(audit)
    db.commit()

    return record


def hr_correct_record(
    db: Session, hr_user: User, record_id: int, payload: HRAttendanceCorrectionRequest
) -> AttendanceRecord:
    record = db.get(AttendanceRecord, record_id)
    if not record or record.is_deleted:
        raise LookupError(f"Attendance record with ID {record_id} not found.")

    old_vals = {
        "punch_in_time": str(record.punch_in_time),
        "punch_out_time": str(record.punch_out_time) if record.punch_out_time else None,
        "status": record.status,
    }

    if payload.punch_in_time:
        record.punch_in_time = payload.punch_in_time
    if payload.punch_out_time:
        record.punch_out_time = payload.punch_out_time
    if payload.status:
        record.status = payload.status

    if record.punch_in_time and record.punch_out_time:
        gross = max(0, int((_to_utc(record.punch_out_time) - _to_utc(record.punch_in_time)).total_seconds() / 60))
        record.gross_duration_minutes = gross
        record.net_duration_minutes = max(0, gross - 60)

    record.manual_reason = payload.reason
    record.marked_by_user_id = hr_user.id

    new_vals = {
        "punch_in_time": str(record.punch_in_time),
        "punch_out_time": str(record.punch_out_time) if record.punch_out_time else None,
        "status": record.status,
    }

    audit = AttendanceAuditLog(
        attendance_record_id=record.id,
        action_type="CORRECTION",
        old_values=json.dumps(old_vals),
        new_values=json.dumps(new_vals),
        changed_by_user_id=hr_user.id,
        reason=payload.reason,
    )
    db.add(audit)
    db.commit()
    db.refresh(record)
    return record


def hr_get_live_dashboard(db: Session, target_date: date) -> dict:
    close_stale_open_sessions(db, target_date)
    total_active_staff = db.query(User).filter(User.is_active.is_(True), User.is_deleted.is_(False)).count()

    records_today = (
        db.query(AttendanceRecord)
        .filter(AttendanceRecord.attendance_date == target_date, AttendanceRecord.is_deleted.is_(False))
        .all()
    )

    on_duty = sum(1 for r in records_today if r.status == "ON_DUTY")
    off_duty_completed = sum(1 for r in records_today if r.status in ["PRESENT", "HALF_DAY"])
    late_arrivals = sum(1 for r in records_today if r.late_minutes > 0)
    checked_in_users = {r.user_id for r in records_today}
    not_checked_in = max(0, total_active_staff - len(checked_in_users))

    qr_scans = sum(1 for r in records_today if r.punch_in_method == "QR_SCAN")
    self_buttons = sum(1 for r in records_today if r.punch_in_method == "SELF_BUTTON")
    hr_manuals = sum(1 for r in records_today if r.punch_in_method == "HR_MANUAL")

    shift_names = {s.id: s.name for s in db.query(AttendanceShift).all()}
    shift_buckets: dict[Optional[int], dict] = {}
    for r in records_today:
        sid = r.shift_id
        if sid not in shift_buckets:
            shift_buckets[sid] = {
                "shift_id": sid,
                "shift_name": shift_names.get(sid, "Unassigned") if sid else "Unassigned",
                "present_count": 0,
                "on_duty_count": 0,
            }
        shift_buckets[sid]["present_count"] += 1
        if r.status == "ON_DUTY":
            shift_buckets[sid]["on_duty_count"] += 1

    from app.staff.accounts.models import AccountsProfile
    from app.staff.checker.models import CheckerProfile
    from app.staff.gate_guard.models import GateGuardProfile
    from app.staff.godown_incharge.models import GodownInchargeProfile
    from app.staff.hr.models import HRProfile
    from app.staff.packaging.models import PackagingProfile
    from app.staff.sales_dispatch_incharge.models import SalesDispatchInchargeProfile
    from app.staff.supervisor.models import SupervisorProfile
    from app.staff.weighbridge.models import WeighbridgeProfile

    pending_kyc = 0
    for profile_cls in (
        AccountsProfile,
        CheckerProfile,
        GateGuardProfile,
        GodownInchargeProfile,
        HRProfile,
        PackagingProfile,
        SalesDispatchInchargeProfile,
        SupervisorProfile,
        WeighbridgeProfile,
    ):
        pending_kyc += (
            db.query(profile_cls)
            .join(User, profile_cls.user_id == User.id)
            .filter(
                User.is_deleted.is_(False),
                User.is_active.is_(True),
                profile_cls.is_deleted.is_(False),
                or_(profile_cls.aadhar_image.is_(None), profile_cls.pan_card_image.is_(None)),
            )
            .count()
        )
    draft_stmts = (
        db.query(MonthlyAttendanceStatement)
        .filter(MonthlyAttendanceStatement.status == "DRAFT")
        .count()
    )
    submitted_stmts = (
        db.query(MonthlyAttendanceStatement)
        .filter(MonthlyAttendanceStatement.status.in_(["SUBMITTED_TO_ACCOUNTS", "LOCKED"]))
        .count()
    )

    return {
        "date": target_date,
        "total_active_staff": total_active_staff,
        "on_duty_count": on_duty,
        "not_checked_in_count": not_checked_in,
        "late_arrivals_count": late_arrivals,
        "off_duty_completed_count": off_duty_completed,
        "qr_scan_punches_count": qr_scans,
        "self_button_punches_count": self_buttons,
        "hr_manual_punches_count": hr_manuals,
        "pending_kyc_count": pending_kyc,
        "monthly_statements_draft_count": draft_stmts,
        "monthly_statements_submitted_count": submitted_stmts,
        "shift_wise_headcount": list(shift_buckets.values()),
    }


def hr_list_records(
    db: Session,
    attendance_date: Optional[date] = None,
    role: Optional[str] = None,
    search: Optional[str] = None,
    method: Optional[str] = None,
    status: Optional[str] = None,
    skip: int = 0,
    limit: int = 50,
) -> tuple[list[AttendanceRecord], int]:
    close_stale_open_sessions(db, get_attendance_cycle_date())
    query = db.query(AttendanceRecord).join(User, AttendanceRecord.user_id == User.id)

    if attendance_date:
        query = query.filter(AttendanceRecord.attendance_date == attendance_date)
    if role:
        query = query.join(User.role).filter(func.lower(User.role.name) == role.strip().lower())
    if method:
        query = query.filter(AttendanceRecord.punch_in_method == method.strip().upper())
    if status:
        query = query.filter(AttendanceRecord.status == status.strip().upper())
    if search:
        s = f"%{search.strip().lower()}%"
        query = query.filter(
            or_(
                func.lower(User.full_name).ilike(s),
                func.lower(User.username).ilike(s),
                User.mobile.ilike(s),
            )
        )

    total = query.count()
    records = query.order_by(AttendanceRecord.punch_in_time.desc()).offset(skip).limit(limit).all()
    return records, total


# ---------------- Monthly Statements & Accounts Services ---------------- #

def generate_monthly_statement(
    db: Session, hr_user: User, month: int, year: int, title: Optional[str] = None
) -> MonthlyAttendanceStatement:
    stmt_title = title or f"Consolidated Attendance Statement — {month:02d}/{year}"

    # Check if statement already exists
    existing = (
        db.query(MonthlyAttendanceStatement)
        .filter(MonthlyAttendanceStatement.month == month, MonthlyAttendanceStatement.year == year)
        .first()
    )
    if existing:
        if existing.status in ["SUBMITTED_TO_ACCOUNTS", "LOCKED"]:
            raise ValueError(f"Statement for {month:02d}/{year} is already finalized and submitted to Accounts.")
        statement = existing
        statement.title = stmt_title
        statement.generated_by_user_id = hr_user.id
        statement.items.clear()
    else:
        statement = MonthlyAttendanceStatement(
            month=month,
            year=year,
            title=stmt_title,
            status="DRAFT",
            generated_by_user_id=hr_user.id,
        )
        db.add(statement)
        db.flush()

    active_users = (
        db.query(User).filter(User.is_active.is_(True), User.is_deleted.is_(False)).all()
    )

    for u in active_users:
        user_records = (
            db.query(AttendanceRecord)
            .filter(
                AttendanceRecord.user_id == u.id,
                func.extract("month", AttendanceRecord.attendance_date) == month,
                func.extract("year", AttendanceRecord.attendance_date) == year,
                AttendanceRecord.is_deleted.is_(False),
            )
            .all()
        )

        present = 0.0
        half_days = 0
        absent = 0.0
        total_net_minutes = 0
        total_ot_minutes = 0

        for rec in user_records:
            if rec.status == "PRESENT":
                present += 1.0
            elif rec.status == "HALF_DAY":
                half_days += 1
                present += 0.5
            elif rec.status == "ABSENT":
                absent += 1.0
            total_net_minutes += rec.net_duration_minutes
            total_ot_minutes += rec.overtime_minutes

        ot_hours = round(total_ot_minutes / 60.0, 2)
        work_hours = round(total_net_minutes / 60.0, 2)
        # Payable days formula from blueprint: Present + Half Days (0.5 each) + (Overtime / 8)
        payable_days = round(present + (ot_hours / 8.0), 2)

        item = MonthlyAttendanceStatementItem(
            statement_id=statement.id,
            user_id=u.id,
            present_days=present,
            absent_days=absent,
            half_days=half_days,
            approved_paid_leaves=0.0,
            overtime_hours=ot_hours,
            total_working_hours=work_hours,
            payable_days=payable_days,
        )
        statement.items.append(item)

    db.commit()
    db.refresh(statement)
    return statement


def submit_statement_to_accounts(db: Session, hr_user: User, statement_id: int) -> MonthlyAttendanceStatement:
    statement = db.get(MonthlyAttendanceStatement, statement_id)
    if not statement:
        raise LookupError(f"Statement with ID {statement_id} not found.")

    statement.status = "SUBMITTED_TO_ACCOUNTS"
    statement.approved_by_user_id = hr_user.id
    statement.submitted_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(statement)
    notification_service.notify_roles_safe(
        db,
        roles=["accounts"],
        title="Monthly Attendance Statement Submitted",
        body=f"HR submitted attendance statement '{statement.title}' ({statement.month:02d}/{statement.year}) for payroll.",
        notification_type="HR_STATEMENT_SUBMITTED",
        data={"statement_id": statement.id, "month": statement.month, "year": statement.year},
    )
    return statement
