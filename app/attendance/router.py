import json
from datetime import date, datetime, time, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.attendance import service
from app.attendance.models import (
    AttendanceQRLocation,
    AttendanceRecord,
    AttendanceShift,
    AttendanceShiftAssignment,
    MonthlyAttendanceStatement,
)
from app.attendance.schemas import (
    AttendanceRecordOut,
    HRAttendanceCorrectionRequest,
    HRLiveDashboardSummaryOut,
    HRManualEntryRequest,
    MonthlyStatementOut,
    MyMonthlySummaryOut,
    PunchInRequest,
    PunchOutRequest,
    QRLocationCreateRequest,
    QRLocationOut,
    ShiftAssignmentOut,
    ShiftAssignmentRequest,
    ShiftCreateRequest,
    ShiftOut,
    ShiftUpdateRequest,
    StatementGenerateRequest,
    StatementItemOut,
    TodayDutyStatusOut,
)
from app.auth.deps import get_current_user, require_roles
from app.auth.models import User
from app.core.database import get_db

router = APIRouter(prefix="/attendance", tags=["Smart Attendance & Workforce Management"])


# ============================================================================
# 1. EMPLOYEE SELF-SERVICE ENDPOINTS (Any Authenticated User / Any Role)
# ============================================================================

@router.post(
    "/punch-in",
    response_model=AttendanceRecordOut,
    summary="Employee Punch In (Self One-Tap Button or QR Code Scan)",
)
def employee_punch_in(
    payload: PunchInRequest = PunchInRequest(),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        record = service.punch_in(
            db=db,
            user=user,
            method=payload.method,
            qr_token=payload.qr_token,
            device_meta=payload.device_meta,
        )
        return service.format_record_out(record)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post(
    "/punch-out",
    response_model=AttendanceRecordOut,
    summary="Employee Punch Out (Self One-Tap Button or QR Code Scan)",
)
def employee_punch_out(
    payload: PunchOutRequest = PunchOutRequest(),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        record = service.punch_out(
            db=db,
            user=user,
            method=payload.method,
            qr_token=payload.qr_token,
            device_meta=payload.device_meta,
        )
        return service.format_record_out(record)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post(
    "/selfie/punch-in",
    response_model=AttendanceRecordOut,
    summary="Employee Punch In with Live Selfie & GPS Location",
)
def employee_selfie_punch_in(
    selfie: UploadFile = File(..., description="Live selfie photo (JPG, PNG, or WEBP, max 2 MB)"),
    latitude: float = Form(..., description="Current GPS latitude"),
    longitude: float = Form(..., description="Current GPS longitude"),
    accuracy_meters: Optional[float] = Form(default=None, description="Optional GPS accuracy in meters"),
    location_address: Optional[str] = Form(default=None, description="Optional resolved address string"),
    device_meta: Optional[str] = Form(default=None, description="Optional device metadata"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Marks Punch In using server IST date & time upon selfie capture, stores the selfie image,
    and saves live GPS coordinates for any role.
    """
    try:
        record = service.punch_in(
            db=db,
            user=user,
            method="SELFIE_GPS",
            device_meta=device_meta,
            selfie_file=selfie,
            latitude=latitude,
            longitude=longitude,
            accuracy_meters=accuracy_meters,
            location_address=location_address,
        )
        return service.format_record_out(record)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post(
    "/selfie/punch-out",
    response_model=AttendanceRecordOut,
    summary="Employee Punch Out with Live Selfie & GPS Location",
)
def employee_selfie_punch_out(
    selfie: UploadFile = File(..., description="Live exit selfie photo (JPG, PNG, or WEBP, max 2 MB)"),
    latitude: float = Form(..., description="Current GPS latitude"),
    longitude: float = Form(..., description="Current GPS longitude"),
    accuracy_meters: Optional[float] = Form(default=None, description="Optional GPS accuracy in meters"),
    location_address: Optional[str] = Form(default=None, description="Optional resolved address string"),
    device_meta: Optional[str] = Form(default=None, description="Optional device metadata"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Marks Punch Out using server IST date & time upon selfie capture, stores the exit selfie,
    saves live GPS coordinates, and freezes daily working hours.
    """
    try:
        record = service.punch_out(
            db=db,
            user=user,
            method="SELFIE_GPS",
            device_meta=device_meta,
            selfie_file=selfie,
            latitude=latitude,
            longitude=longitude,
            accuracy_meters=accuracy_meters,
            location_address=location_address,
        )
        return service.format_record_out(record)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get(
    "/my-status",
    response_model=TodayDutyStatusOut,
    summary="Get Current User's Today Duty Status & Live Timer",
)
def get_my_status(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    service.ensure_default_shifts_and_locations(db)
    return service.get_today_duty_status(db=db, user=user)


@router.get(
    "/dashboard",
    response_model=TodayDutyStatusOut,
    summary="Any-Role Dashboard: Today's Punch In/Out (or N/A) & Live Working Hours",
)
def get_my_attendance_dashboard(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Universal role dashboard endpoint (works for every authenticated role).
    Resets daily at 12:00 AM IST (Midnight), runs Shift-Free by default unless HR
    assigns a shift, returns 'N/A' when punch-in or punch-out is missing,
    and counts live working hours until punch-out or midnight.
    """
    service.ensure_default_shifts_and_locations(db)
    return service.get_today_duty_status(db=db, user=user)


@router.get(
    "/my-history",
    response_model=List[AttendanceRecordOut],
    summary="Get Current User's Personal Attendance History",
)
def get_my_history(
    skip: int = Query(0, ge=0),
    limit: int = Query(30, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    service.close_stale_open_sessions(db, service.get_attendance_cycle_date(), user_id=user.id)
    records = (
        db.query(AttendanceRecord)
        .filter(AttendanceRecord.user_id == user.id, AttendanceRecord.is_deleted.is_(False))
        .order_by(AttendanceRecord.punch_in_time.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )
    return [service.format_record_out(r) for r in records]


@router.get(
    "/my-summary",
    response_model=MyMonthlySummaryOut,
    summary="Get Current User's Monthly Attendance Summary",
)
def get_my_summary(
    month: Optional[int] = Query(None, ge=1, le=12),
    year: Optional[int] = Query(None, ge=2020, le=2050),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    today_ist = service.get_attendance_cycle_date()
    m = month or today_ist.month
    y = year or today_ist.year
    return service.get_my_monthly_summary(db=db, user=user, month=m, year=y)


# ============================================================================
# 2. HR & ADMIN MANAGEMENT ENDPOINTS (Owner, Admin, HR)
# ============================================================================

@router.get(
    "/hr/dashboard",
    response_model=HRLiveDashboardSummaryOut,
    summary="HR Live Workforce Attendance Dashboard",
)
def hr_live_dashboard(
    target_date: Optional[date] = Query(None, description="Date to inspect (defaults to today)"),
    current_user: User = Depends(require_roles("owner", "admin", "hr")),
    db: Session = Depends(get_db),
):
    service.ensure_default_shifts_and_locations(db)
    d = target_date or service.get_attendance_cycle_date()
    return service.hr_get_live_dashboard(db=db, target_date=d)


@router.get(
    "/hr/records",
    summary="HR Search & Filter All Staff Attendance Records",
)
def hr_list_records(
    date_val: Optional[date] = Query(None, alias="date"),
    role: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    method: Optional[str] = Query(None, description="QR_SCAN, SELF_BUTTON, or HR_MANUAL"),
    status_val: Optional[str] = Query(None, alias="status"),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    current_user: User = Depends(require_roles("owner", "admin", "hr")),
    db: Session = Depends(get_db),
):
    records, total = service.hr_list_records(
        db=db,
        attendance_date=date_val,
        role=role,
        search=search,
        method=method,
        status=status_val,
        skip=skip,
        limit=limit,
    )
    return {
        "total": total,
        "skip": skip,
        "limit": limit,
        "records": [service.format_record_out(r) for r in records],
    }


@router.post(
    "/hr/manual-entry",
    response_model=AttendanceRecordOut,
    summary="HR Manual Attendance Entry for ANY User/Role (with mandatory reason)",
)
def hr_manual_entry(
    payload: HRManualEntryRequest,
    current_user: User = Depends(require_roles("owner", "admin", "hr")),
    db: Session = Depends(get_db),
):
    try:
        record = service.hr_manual_entry(db=db, hr_user=current_user, payload=payload)
        return service.format_record_out(record)
    except LookupError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.patch(
    "/hr/records/{record_id}/correct",
    response_model=AttendanceRecordOut,
    summary="HR Correct/Adjust an Existing Attendance Record (Audit Logged)",
)
def hr_correct_record(
    record_id: int,
    payload: HRAttendanceCorrectionRequest,
    current_user: User = Depends(require_roles("owner", "admin", "hr")),
    db: Session = Depends(get_db),
):
    try:
        record = service.hr_correct_record(db=db, hr_user=current_user, record_id=record_id, payload=payload)
        return service.format_record_out(record)
    except LookupError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


# ---------------- Shift Management ---------------- #

@router.get(
    "/hr/shifts",
    response_model=List[ShiftOut],
    summary="List All Mill Work Shifts",
)
def list_shifts(
    current_user: User = Depends(require_roles("owner", "admin", "hr")),
    db: Session = Depends(get_db),
):
    service.ensure_default_shifts_and_locations(db)
    shifts = db.query(AttendanceShift).filter(AttendanceShift.is_deleted.is_(False)).all()
    out = []
    for s in shifts:
        out.append(
            ShiftOut(
                id=s.id,
                name=s.name,
                code=s.code,
                start_time=s.start_time.strftime("%H:%M"),
                end_time=s.end_time.strftime("%H:%M"),
                is_overnight=s.is_overnight,
                grace_period_minutes=s.grace_period_minutes,
                break_duration_minutes=s.break_duration_minutes,
                full_day_minimum_minutes=s.full_day_minimum_minutes,
                half_day_minimum_minutes=s.half_day_minimum_minutes,
                is_active=s.is_active,
            )
        )
    return out


@router.post(
    "/hr/shifts",
    response_model=ShiftOut,
    summary="Create a New Shift Configuration",
)
def create_shift(
    payload: ShiftCreateRequest,
    current_user: User = Depends(require_roles("owner", "admin", "hr")),
    db: Session = Depends(get_db),
):
    try:
        h1, m1 = map(int, payload.start_time.split(":")[:2])
        h2, m2 = map(int, payload.end_time.split(":")[:2])
        st = time(h1, m1)
        et = time(h2, m2)
    except Exception:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid time format. Use HH:MM")

    existing = db.query(AttendanceShift).filter_by(code=payload.code).first()
    if existing:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Shift code already exists")

    shift = AttendanceShift(
        name=payload.name,
        code=payload.code,
        start_time=st,
        end_time=et,
        is_overnight=payload.is_overnight,
        grace_period_minutes=payload.grace_period_minutes,
        break_duration_minutes=payload.break_duration_minutes,
        full_day_minimum_minutes=payload.full_day_minimum_minutes,
        half_day_minimum_minutes=payload.half_day_minimum_minutes,
        is_active=True,
    )
    db.add(shift)
    db.commit()
    db.refresh(shift)
    return ShiftOut(
        id=shift.id,
        name=shift.name,
        code=shift.code,
        start_time=shift.start_time.strftime("%H:%M"),
        end_time=shift.end_time.strftime("%H:%M"),
        is_overnight=shift.is_overnight,
        grace_period_minutes=shift.grace_period_minutes,
        break_duration_minutes=shift.break_duration_minutes,
        full_day_minimum_minutes=shift.full_day_minimum_minutes,
        half_day_minimum_minutes=shift.half_day_minimum_minutes,
        is_active=shift.is_active,
    )


@router.patch(
    "/hr/shifts/{shift_id}",
    response_model=ShiftOut,
    summary="Edit an Existing Shift (HR & Admin)",
)
def update_shift(
    shift_id: int,
    payload: ShiftUpdateRequest,
    current_user: User = Depends(require_roles("owner", "admin", "hr")),
    db: Session = Depends(get_db),
):
    shift = db.query(AttendanceShift).filter(
        AttendanceShift.id == shift_id,
        AttendanceShift.is_deleted.is_(False),
    ).first()
    if not shift:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shift not found")

    if payload.name is not None:
        shift.name = payload.name.strip()
    if payload.start_time is not None:
        try:
            h1, m1 = map(int, payload.start_time.split(":")[:2])
            shift.start_time = time(h1, m1)
        except Exception:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid start_time format. Use HH:MM")
    if payload.end_time is not None:
        try:
            h2, m2 = map(int, payload.end_time.split(":")[:2])
            shift.end_time = time(h2, m2)
        except Exception:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid end_time format. Use HH:MM")

    if payload.is_overnight is not None:
        shift.is_overnight = payload.is_overnight
    elif payload.start_time is not None or payload.end_time is not None:
        shift.is_overnight = shift.end_time <= shift.start_time

    for field in (
        "grace_period_minutes",
        "break_duration_minutes",
        "full_day_minimum_minutes",
        "half_day_minimum_minutes",
        "is_active",
    ):
        val = getattr(payload, field)
        if val is not None:
            setattr(shift, field, val)

    db.commit()
    db.refresh(shift)
    return ShiftOut(
        id=shift.id,
        name=shift.name,
        code=shift.code,
        start_time=shift.start_time.strftime("%H:%M"),
        end_time=shift.end_time.strftime("%H:%M"),
        is_overnight=shift.is_overnight,
        grace_period_minutes=shift.grace_period_minutes,
        break_duration_minutes=shift.break_duration_minutes,
        full_day_minimum_minutes=shift.full_day_minimum_minutes,
        half_day_minimum_minutes=shift.half_day_minimum_minutes,
        is_active=shift.is_active,
    )


@router.get(
    "/hr/shift-assignments",
    response_model=List[ShiftAssignmentOut],
    summary="List Employee Shift Assignments (HR & Admin)",
)
def list_shift_assignments(
    user_id: Optional[int] = Query(default=None),
    shift_id: Optional[int] = Query(default=None),
    current_user: User = Depends(require_roles("owner", "admin", "hr")),
    db: Session = Depends(get_db),
):
    q = db.query(AttendanceShiftAssignment).filter(AttendanceShiftAssignment.is_deleted.is_(False))
    if user_id is not None:
        q = q.filter(AttendanceShiftAssignment.user_id == user_id)
    if shift_id is not None:
        q = q.filter(AttendanceShiftAssignment.shift_id == shift_id)
    rows = q.order_by(AttendanceShiftAssignment.id.desc()).all()
    out: list[ShiftAssignmentOut] = []
    for a in rows:
        u = a.user
        s = a.shift
        if not u or not s:
            continue
        out.append(
            ShiftAssignmentOut(
                id=a.id,
                user_id=a.user_id,
                user_name=u.full_name,
                user_role=u.role.name if u.role else "staff",
                shift_id=a.shift_id,
                shift_name=s.name,
                shift_code=s.code,
                shift_timings=f"{s.start_time.strftime('%H:%M')} - {s.end_time.strftime('%H:%M')}",
                effective_from=a.effective_from,
                effective_to=a.effective_to,
                assigned_by_name=a.assigner.full_name if a.assigner else None,
            )
        )
    return out


@router.post(
    "/hr/shift-assignments",
    summary="Assign a Shift to an Employee (HR & Admin)",
)
def assign_shift_to_employee(
    payload: ShiftAssignmentRequest,
    current_user: User = Depends(require_roles("owner", "admin", "hr")),
    db: Session = Depends(get_db),
):
    target = db.get(User, payload.user_id)
    if not target or target.is_deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    shift = db.get(AttendanceShift, payload.shift_id)
    if not shift or not shift.is_active:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shift not found or inactive")

    # Close any previous open-ended assignment so the employee has one clean active shift
    prev_open = (
        db.query(AttendanceShiftAssignment)
        .filter(
            AttendanceShiftAssignment.user_id == target.id,
            AttendanceShiftAssignment.is_deleted.is_(False),
            AttendanceShiftAssignment.effective_to.is_(None),
        )
        .all()
    )
    for prev in prev_open:
        if prev.effective_from >= payload.effective_from:
            prev.is_deleted = True
        else:
            prev.effective_to = payload.effective_from - timedelta(days=1)

    assignment = AttendanceShiftAssignment(
        user_id=target.id,
        shift_id=shift.id,
        effective_from=payload.effective_from,
        effective_to=payload.effective_to,
        assigned_by=current_user.id,
    )
    db.add(assignment)
    db.commit()
    db.refresh(assignment)
    return {
        "success": True,
        "assignment_id": assignment.id,
        "message": f"Assigned shift '{shift.name}' to user '{target.full_name}' effective from {payload.effective_from}",
    }


@router.delete(
    "/hr/shift-assignments/{assignment_id}",
    summary="Remove Shift Assignment (Reverts Worker to Shift-Free Mode)",
)
def delete_shift_assignment(
    assignment_id: int,
    current_user: User = Depends(require_roles("owner", "admin", "hr")),
    db: Session = Depends(get_db),
):
    assignment = db.query(AttendanceShiftAssignment).filter(
        AttendanceShiftAssignment.id == assignment_id,
        AttendanceShiftAssignment.is_deleted.is_(False),
    ).first()
    if not assignment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shift assignment not found")
    assignment.is_deleted = True
    db.commit()
    return {"success": True, "message": "Shift assignment removed."}


# ---------------- QR Location Management ---------------- #

@router.get(
    "/hr/qr-locations",
    response_model=List[QRLocationOut],
    summary="List Registered Mill QR Locations",
)
def list_qr_locations(
    current_user: User = Depends(require_roles("owner", "admin", "hr")),
    db: Session = Depends(get_db),
):
    service.ensure_default_shifts_and_locations(db)
    return db.query(AttendanceQRLocation).filter(AttendanceQRLocation.is_deleted.is_(False)).all()


@router.post(
    "/hr/qr-locations",
    response_model=QRLocationOut,
    summary="Register a New Mill QR Location",
)
def create_qr_location(
    payload: QRLocationCreateRequest,
    current_user: User = Depends(require_roles("owner", "admin", "hr")),
    db: Session = Depends(get_db),
):
    existing = db.query(AttendanceQRLocation).filter_by(location_code=payload.location_code).first()
    if existing:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Location code already registered")

    token = payload.qr_token or f"qr_token_{payload.location_code.lower()}"
    loc = AttendanceQRLocation(
        location_code=payload.location_code,
        location_name=payload.location_name,
        qr_token=token,
        permitted_departments=payload.permitted_departments or "all",
        is_active=True,
    )
    db.add(loc)
    db.commit()
    db.refresh(loc)
    return loc


# ---------------- Monthly Statements (HR Finalization) ---------------- #

@router.post(
    "/hr/statements/generate",
    response_model=MonthlyStatementOut,
    summary="HR Generate Monthly Consolidated Attendance Statement",
)
def generate_statement(
    payload: StatementGenerateRequest,
    current_user: User = Depends(require_roles("owner", "admin", "hr")),
    db: Session = Depends(get_db),
):
    try:
        stmt = service.generate_monthly_statement(
            db=db, hr_user=current_user, month=payload.month, year=payload.year, title=payload.title
        )
        items_out = [
            StatementItemOut(
                id=item.id,
                user_id=item.user_id,
                user_name=item.user.full_name if item.user else f"User {item.user_id}",
                user_role=item.user.role.name if item.user and item.user.role else "staff",
                present_days=float(item.present_days),
                absent_days=float(item.absent_days),
                half_days=item.half_days,
                approved_paid_leaves=float(item.approved_paid_leaves),
                overtime_hours=float(item.overtime_hours),
                total_working_hours=float(item.total_working_hours),
                payable_days=float(item.payable_days),
                notes=item.notes,
            )
            for item in stmt.items
        ]
        return MonthlyStatementOut(
            id=stmt.id,
            month=stmt.month,
            year=stmt.year,
            title=stmt.title,
            status=stmt.status,
            generated_by_name=stmt.generated_by.full_name if stmt.generated_by else "HR",
            approved_by_name=stmt.approved_by.full_name if stmt.approved_by else None,
            submitted_at=stmt.submitted_at,
            created_at=stmt.created_at,
            items=items_out,
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post(
    "/hr/statements/{statement_id}/submit",
    summary="HR Submit Finalized Statement to Accounts",
)
def submit_statement(
    statement_id: int,
    current_user: User = Depends(require_roles("owner", "admin", "hr")),
    db: Session = Depends(get_db),
):
    try:
        stmt = service.submit_statement_to_accounts(db=db, hr_user=current_user, statement_id=statement_id)
        return {
            "success": True,
            "message": f"Statement '{stmt.title}' successfully submitted to Accounts for payroll.",
            "statement_id": stmt.id,
            "status": stmt.status,
            "submitted_at": stmt.submitted_at,
        }
    except LookupError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


# ============================================================================
# 3. ACCOUNTS DEPARTMENT ENDPOINTS (Owner, Admin, HR, Accounts)
# ============================================================================

@router.get(
    "/accounts/statements",
    summary="Accounts Department View Submitted Monthly Statements for Payroll",
)
def accounts_list_statements(
    current_user: User = Depends(require_roles("owner", "admin", "hr", "accounts")),
    db: Session = Depends(get_db),
):
    stmts = (
        db.query(MonthlyAttendanceStatement)
        .filter(MonthlyAttendanceStatement.status.in_(["SUBMITTED_TO_ACCOUNTS", "LOCKED"]))
        .order_by(MonthlyAttendanceStatement.year.desc(), MonthlyAttendanceStatement.month.desc())
        .all()
    )
    return [
        {
            "id": s.id,
            "month": s.month,
            "year": s.year,
            "title": s.title,
            "status": s.status,
            "generated_by": s.generated_by.full_name if s.generated_by else None,
            "approved_by": s.approved_by.full_name if s.approved_by else None,
            "submitted_at": s.submitted_at,
            "total_employees": len(s.items),
        }
        for s in stmts
    ]


@router.get(
    "/accounts/statements/{statement_id}",
    response_model=MonthlyStatementOut,
    summary="Accounts Department Get Detailed Employee Statement with Payable Days & OT",
)
def accounts_get_statement_detail(
    statement_id: int,
    current_user: User = Depends(require_roles("owner", "admin", "hr", "accounts")),
    db: Session = Depends(get_db),
):
    stmt = db.get(MonthlyAttendanceStatement, statement_id)
    if not stmt:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Statement not found")

    items_out = [
        StatementItemOut(
            id=item.id,
            user_id=item.user_id,
            user_name=item.user.full_name if item.user else f"User {item.user_id}",
            user_role=item.user.role.name if item.user and item.user.role else "staff",
            present_days=float(item.present_days),
            absent_days=float(item.absent_days),
            half_days=item.half_days,
            approved_paid_leaves=float(item.approved_paid_leaves),
            overtime_hours=float(item.overtime_hours),
            total_working_hours=float(item.total_working_hours),
            payable_days=float(item.payable_days),
            notes=item.notes,
        )
        for item in stmt.items
    ]
    return MonthlyStatementOut(
        id=stmt.id,
        month=stmt.month,
        year=stmt.year,
        title=stmt.title,
        status=stmt.status,
        generated_by_name=stmt.generated_by.full_name if stmt.generated_by else "HR",
        approved_by_name=stmt.approved_by.full_name if stmt.approved_by else None,
        submitted_at=stmt.submitted_at,
        created_at=stmt.created_at,
        items=items_out,
    )
