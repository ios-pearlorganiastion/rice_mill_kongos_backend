import json
import logging
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Optional

from sqlalchemy import and_, func, or_
from sqlalchemy.orm import Session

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
    AttendanceRecordOut,
    HRAttendanceCorrectionRequest,
    HRManualEntryRequest,
    MyMonthlySummaryOut,
    TodayDutyStatusOut,
)
from app.auth.models import User

logger = logging.getLogger(__name__)


def _to_utc(dt: Optional[datetime]) -> datetime:
    if dt is None:
        return datetime.now(timezone.utc)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def ensure_default_shifts_and_locations(db: Session) -> None:
    """
    Seeds standard factory shifts and QR locations if none exist.
    """
    # 1. Shifts
    if db.query(AttendanceShift).count() == 0:
        shifts = [
            AttendanceShift(
                name="Day Shift A",
                code="DAY_A",
                start_time=time(8, 0),
                end_time=time(20, 0),
                is_overnight=False,
                grace_period_minutes=15,
                break_duration_minutes=60,
                full_day_minimum_minutes=480,
                half_day_minimum_minutes=240,
                is_active=True,
            ),
            AttendanceShift(
                name="Night Shift B",
                code="NIGHT_B",
                start_time=time(20, 0),
                end_time=time(8, 0),
                is_overnight=True,
                grace_period_minutes=15,
                break_duration_minutes=60,
                full_day_minimum_minutes=480,
                half_day_minimum_minutes=240,
                is_active=True,
            ),
            AttendanceShift(
                name="General Shift",
                code="GEN",
                start_time=time(9, 0),
                end_time=time(18, 0),
                is_overnight=False,
                grace_period_minutes=15,
                break_duration_minutes=60,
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
    Finds the active shift assignment for a user, or defaults to General Shift / first active shift.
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

    # Fallback to General Shift or any active shift
    gen_shift = db.query(AttendanceShift).filter_by(code="GEN", is_active=True).first()
    if gen_shift:
        return gen_shift
    return db.query(AttendanceShift).filter_by(is_active=True).first()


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
        punch_in_method=record.punch_in_method,
        punch_out_method=record.punch_out_method,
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
) -> AttendanceRecord:
    ensure_default_shifts_and_locations(db)

    # 1. Prevent duplicate active session
    active_session = (
        db.query(AttendanceRecord)
        .filter(
            AttendanceRecord.user_id == user.id,
            AttendanceRecord.status == "ON_DUTY",
            AttendanceRecord.punch_out_time.is_(None),
            AttendanceRecord.is_deleted.is_(False),
        )
        .first()
    )
    if active_session:
        raise ValueError("You are already checked in. Please punch out before starting a new duty session.")

    now_utc = datetime.now(timezone.utc)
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

    # 3. Resolve shift & late minutes
    shift = get_user_effective_shift(db, user.id, now_utc)
    late_minutes = 0
    if shift:
        now_time = now_utc.time()
        start_time = shift.start_time
        # Convert to minutes since midnight for comparison
        now_mins = now_time.hour * 60 + now_time.minute
        shift_start_mins = start_time.hour * 60 + start_time.minute
        allowed_mins = shift_start_mins + shift.grace_period_minutes
        if not shift.is_overnight and now_mins > allowed_mins:
            late_minutes = now_mins - shift_start_mins

    # 4. Create new AttendanceRecord
    record = AttendanceRecord(
        user_id=user.id,
        shift_id=shift.id if shift else None,
        attendance_date=now_utc.date(),
        punch_in_time=now_utc,
        punch_in_method=method,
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
) -> AttendanceRecord:
    now_utc = datetime.now(timezone.utc)

    # 1. Find active session
    record = (
        db.query(AttendanceRecord)
        .filter(
            AttendanceRecord.user_id == user.id,
            AttendanceRecord.status == "ON_DUTY",
            AttendanceRecord.punch_out_time.is_(None),
            AttendanceRecord.is_deleted.is_(False),
        )
        .order_by(AttendanceRecord.punch_in_time.desc())
        .first()
    )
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

    # 3. Calculate working hours
    gross_minutes = int((_to_utc(now_utc) - _to_utc(record.punch_in_time)).total_seconds() / 60)
    break_mins = 0
    if record.shift and gross_minutes >= 240:  # If worked at least 4 hrs, apply break deduction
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

    record.punch_out_time = now_utc
    record.punch_out_method = method
    record.gross_duration_minutes = gross_minutes
    record.net_duration_minutes = net_minutes
    record.overtime_minutes = overtime_minutes
    record.status = final_status

    db.commit()
    db.refresh(record)
    return record


def get_today_duty_status(db: Session, user: User) -> TodayDutyStatusOut:
    now_utc = datetime.now(timezone.utc)
    today = now_utc.date()

    # Look for active session or latest record today
    record = (
        db.query(AttendanceRecord)
        .filter(
            AttendanceRecord.user_id == user.id,
            AttendanceRecord.attendance_date == today,
            AttendanceRecord.is_deleted.is_(False),
        )
        .order_by(AttendanceRecord.punch_in_time.desc())
        .first()
    )

    if not record:
        shift = get_user_effective_shift(db, user.id, now_utc)
        shift_timings = f"{shift.start_time.strftime('%H:%M')} - {shift.end_time.strftime('%H:%M')}" if shift else None
        return TodayDutyStatusOut(
            status="NOT_CHECKED_IN",
            shift_name=shift.name if shift else None,
            shift_timings=shift_timings,
            on_duty_since=None,
            elapsed_minutes=0,
            attendance_record=None,
        )

    shift_name = record.shift.name if record.shift else None
    shift_timings = (
        f"{record.shift.start_time.strftime('%H:%M')} - {record.shift.end_time.strftime('%H:%M')}"
        if record.shift
        else None
    )

    elapsed = 0
    if record.status == "ON_DUTY":
        elapsed = int((_to_utc(now_utc) - _to_utc(record.punch_in_time)).total_seconds() / 60)

    return TodayDutyStatusOut(
        status=record.status,
        shift_name=shift_name,
        shift_timings=shift_timings,
        on_duty_since=record.punch_in_time if record.status == "ON_DUTY" else None,
        elapsed_minutes=elapsed,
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
        total_calendar_days=30,  # approximate for display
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
    return statement
