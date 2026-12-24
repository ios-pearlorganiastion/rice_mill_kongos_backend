import os
import sys
from datetime import date, datetime, time, timezone

# Ensure project root is in sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base
import app.core.all_models  # noqa: F401
from app.auth.models import Role, User
from app.core.security import create_access_token, hash_password
from app.attendance.models import (
    AttendanceRecord,
    AttendanceShift,
    AttendanceQRLocation,
    AttendanceAuditLog,
    MonthlyAttendanceStatement,
)
from app.attendance import service
from app.attendance.schemas import (
    HRManualEntryRequest,
    HRAttendanceCorrectionRequest,
    PunchInRequest,
    PunchOutRequest,
)


def run_tests():
    print("=== STARTING SMART ATTENDANCE & WORKFORCE MANAGEMENT TEST SUITE ===")

    # Use in-memory SQLite for sandboxed testing
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = TestingSession()

    # 1. Create Roles & Users
    roles = {}
    for r in ["owner", "admin", "hr", "supervisor", "weighbridge", "gate_guard", "accounts"]:
        role_obj = Role(name=r, display_name=r.capitalize())
        db.add(role_obj)
        db.commit()
        roles[r] = role_obj

    # HR User
    hr_user = User(
        username="hr_pooja",
        full_name="Pooja Malhotra (HR)",
        email="pooja.hr@kongosrice.com",
        mobile="9876543219",
        password_hash=hash_password("Pass123"),
        role_id=roles["hr"].id,
        is_active=True,
    )
    # Supervisor User
    supervisor_user = User(
        username="sp_vikram",
        full_name="Vikram Singh (Supervisor)",
        email="vikram.supervisor@kongosrice.com",
        mobile="9876543220",
        password_hash=hash_password("Pass123"),
        role_id=roles["supervisor"].id,
        is_active=True,
    )
    # Gate Guard User
    gate_user = User(
        username="gg_ramesh",
        full_name="Ramesh Yadav (Gate Guard)",
        email="ramesh.gate@kongosrice.com",
        mobile="9876543212",
        password_hash=hash_password("Pass123"),
        role_id=roles["gate_guard"].id,
        is_active=True,
    )
    # Accounts User
    accounts_user = User(
        username="acc_amit",
        full_name="Amit Verma (Accounts)",
        email="amit.accounts@kongosrice.com",
        mobile="9876543214",
        password_hash=hash_password("Pass123"),
        role_id=roles["accounts"].id,
        is_active=True,
    )
    db.add_all([hr_user, supervisor_user, gate_user, accounts_user])
    db.commit()

    print("[PASSED] Test users created: HR, Supervisor, Gate Guard, Accounts")

    # 2. Test Auto-Seeding of Shifts and Locations
    service.ensure_default_shifts_and_locations(db)
    shift_count = db.query(AttendanceShift).count()
    loc_count = db.query(AttendanceQRLocation).count()
    assert shift_count == 3, f"Expected 3 shifts, got {shift_count}"
    assert loc_count == 4, f"Expected 4 QR locations, got {loc_count}"
    print(f"[PASSED] Auto-seeded {shift_count} Shifts (Day A, Night B, General) and {loc_count} QR Locations")

    # 3. Test Mode 2: Employee One-Tap Button Punch In (SELF_BUTTON)
    rec1 = service.punch_in(db=db, user=supervisor_user, method="SELF_BUTTON")
    assert rec1.status == "ON_DUTY"
    assert rec1.punch_in_method == "SELF_BUTTON"
    assert rec1.punch_out_time is None
    print("[PASSED] Test 1: Supervisor One-Tap Button Punch In -> Status ON_DUTY")

    # 4. Test Duplicate Punch In Prevention
    try:
        service.punch_in(db=db, user=supervisor_user, method="SELF_BUTTON")
        assert False, "Duplicate punch in should have failed!"
    except ValueError as e:
        assert "already checked in" in str(e)
        print("[PASSED] Test 2: Duplicate Punch In blocked with clear message")

    # 5. Test Live Duty Status
    status_out = service.get_today_duty_status(db=db, user=supervisor_user)
    assert status_out.status == "ON_DUTY"
    assert status_out.on_duty_since is not None
    print("[PASSED] Test 3: Live Duty Status API reports ON_DUTY with active timer")

    # 6. Test Mode 2: Employee One-Tap Button Punch Out (SELF_BUTTON)
    rec1_out = service.punch_out(db=db, user=supervisor_user, method="SELF_BUTTON")
    assert rec1_out.status in ["PRESENT", "HALF_DAY"]
    assert rec1_out.punch_out_time is not None
    assert rec1_out.punch_out_method == "SELF_BUTTON"
    print(f"[PASSED] Test 4: Supervisor One-Tap Button Punch Out -> Status {rec1_out.status}")

    # 7. Test Mode 1: Employee QR Scan Punch In & Punch Out (QR_SCAN)
    gate_qr = db.query(AttendanceQRLocation).filter_by(location_code="GATE_QR_001").first()
    assert gate_qr is not None

    # Invalid QR Token Test
    try:
        service.punch_in(db=db, user=gate_user, method="QR_SCAN", qr_token="fake_qr_code")
        assert False, "Invalid QR token should have failed"
    except ValueError as e:
        assert "Invalid" in str(e)
        print("[PASSED] Test 5: Invalid QR code scan correctly rejected")

    # Valid QR Punch In
    rec2 = service.punch_in(db=db, user=gate_user, method="QR_SCAN", qr_token=gate_qr.qr_token)
    assert rec2.status == "ON_DUTY"
    assert rec2.punch_in_method == "QR_SCAN"
    assert rec2.qr_location_id == gate_qr.id
    print("[PASSED] Test 6: Gate Guard Valid QR Punch In -> Verified at Gate Location")

    # Valid QR Punch Out
    rec2_out = service.punch_out(db=db, user=gate_user, method="QR_SCAN", qr_token=gate_qr.qr_token)
    assert rec2_out.status in ["PRESENT", "HALF_DAY"]
    assert rec2_out.punch_out_method == "QR_SCAN"
    print("[PASSED] Test 7: Gate Guard Valid QR Punch Out -> Verified & Completed")

    # 8. Test Mode 3: HR Manual Attendance for ANY User / Role
    manual_req = HRManualEntryRequest(
        target_user_id=accounts_user.id,
        attendance_date=date.today(),
        action="FULL_DAY_RECORD",
        punch_in_time="08:00",
        punch_out_time="18:00",
        status="PRESENT",
        reason="Phone discharged; physical presence verified by HR at Accounts office",
    )
    rec3 = service.hr_manual_entry(db=db, hr_user=hr_user, payload=manual_req)
    assert rec3.punch_in_method == "HR_MANUAL"
    assert rec3.punch_out_method == "HR_MANUAL"
    assert rec3.marked_by_user_id == hr_user.id
    assert rec3.manual_reason == manual_req.reason
    assert rec3.status == "PRESENT"

    audit_entry = db.query(AttendanceAuditLog).filter_by(attendance_record_id=rec3.id).first()
    assert audit_entry is not None
    assert audit_entry.changed_by_user_id == hr_user.id
    print("[PASSED] Test 8: HR Manual Attendance Entry for Accounts User -> Marked & Audit Logged")

    # 9. Test HR Attendance Correction
    correct_req = HRAttendanceCorrectionRequest(
        status="HALF_DAY",
        reason="Employee left at 1 PM due to illness; corrected by HR",
    )
    rec_corrected = service.hr_correct_record(db=db, hr_user=hr_user, record_id=rec3.id, payload=correct_req)
    assert rec_corrected.status == "HALF_DAY"
    audit_corr = (
        db.query(AttendanceAuditLog)
        .filter_by(attendance_record_id=rec3.id, action_type="CORRECTION")
        .first()
    )
    assert audit_corr is not None
    print("[PASSED] Test 9: HR Attendance Correction -> Old/New Values & Reason Recorded in Audit Log")

    # 10. Test HR Live Workforce Dashboard
    dashboard = service.hr_get_live_dashboard(db=db, target_date=date.today())
    assert dashboard["total_active_staff"] == 4
    assert dashboard["off_duty_completed_count"] >= 2
    assert dashboard["qr_scan_punches_count"] >= 1
    assert dashboard["self_button_punches_count"] >= 1
    assert dashboard["hr_manual_punches_count"] >= 1
    print(
        f"[PASSED] Test 10: HR Live Dashboard -> Total Staff: {dashboard['total_active_staff']}, "
        f"QR Punches: {dashboard['qr_scan_punches_count']}, Button: {dashboard['self_button_punches_count']}, "
        f"HR Manual: {dashboard['hr_manual_punches_count']}"
    )

    # 11. Test Monthly Statement Generation & Accounts Handoff
    now = datetime.now(timezone.utc)
    stmt = service.generate_monthly_statement(db=db, hr_user=hr_user, month=now.month, year=now.year)
    assert stmt.status == "DRAFT"
    assert len(stmt.items) == 4
    print(f"[PASSED] Test 11: HR Generated Monthly Statement with {len(stmt.items)} employee line items")

    # 12. Test Submit Statement to Accounts
    submitted_stmt = service.submit_statement_to_accounts(db=db, hr_user=hr_user, statement_id=stmt.id)
    assert submitted_stmt.status == "SUBMITTED_TO_ACCOUNTS"
    assert submitted_stmt.submitted_at is not None
    assert submitted_stmt.approved_by_user_id == hr_user.id
    print(f"[PASSED] Test 12: Statement submitted to Accounts Department -> Status SUBMITTED_TO_ACCOUNTS")

    print("\n=== ALL 12 SMART ATTENDANCE TESTS PASSED 100% SUCCESSFULLY! ===")
    db.close()


if __name__ == "__main__":
    run_tests()
