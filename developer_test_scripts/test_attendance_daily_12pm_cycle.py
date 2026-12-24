import os
import sys
from datetime import date, datetime

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base
import app.core.all_models  # noqa: F401
from app.auth.models import Role, User
from app.core.security import hash_password
from app.attendance import service
from app.attendance.router import get_my_attendance_dashboard


def run_tests():
    print("\n========================================================")
    print("  TESTING 12 AM IST MIDNIGHT CYCLE & SHIFT-FREE MODE")
    print("========================================================\n")

    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = TestingSession()

    role_wb = Role(name="weighbridge", display_name="Weighbridge Incharge")
    role_gg = Role(name="gate_guard", display_name="Gate Guard")
    db.add_all([role_wb, role_gg])
    db.commit()

    wb_user = User(
        username="wb_test",
        full_name="Mohd demoweighbridge (Weighbridge)",
        email="wb_test@kongos.com",
        password_hash=hash_password("123456789"),
        role_id=role_wb.id,
        is_active=True,
    )
    gg_user = User(
        username="gg_test",
        full_name="demouser Guard",
        email="gg_test@kongos.com",
        password_hash=hash_password("123456789"),
        role_id=role_gg.id,
        is_active=True,
    )
    db.add_all([wb_user, gg_user])
    db.commit()
    db.refresh(wb_user)
    db.refresh(gg_user)

    IST = service.IST

    # 1. Midnight 12:00 AM IST cutoff check:
    # 2026-12-01 23:55 IST -> Dec 1; 2026-12-02 00:05 IST -> Dec 2; 2026-12-02 11:14 IST -> Dec 2
    t_dec1_night = datetime(2026, 12, 1, 23, 55, 0, tzinfo=IST)
    t_dec2_just_after_midnight = datetime(2026, 12, 2, 0, 5, 0, tzinfo=IST)
    t_dec2_morning = datetime(2026, 12, 2, 11, 14, 0, tzinfo=IST)
    assert service.get_attendance_cycle_date(t_dec1_night) == date(2026, 12, 1)
    assert service.get_attendance_cycle_date(t_dec2_just_after_midnight) == date(2026, 12, 2)
    assert service.get_attendance_cycle_date(t_dec2_morning) == date(2026, 12, 2)
    print("[PASS] 12:00 AM IST (Midnight) cycle cutoff verified")

    # 2. Simulate exact user scenario: demouser punched in at 4:50 PM IST on Dec 1 (Shift-Free!)
    t_dec1_punch_in = datetime(2026, 12, 1, 16, 50, 0, tzinfo=IST)
    rec = service.punch_in(db, gg_user, method="SELF_BUTTON", now_override=t_dec1_punch_in)
    assert rec.attendance_date == date(2026, 12, 1)
    assert rec.shift_id is None, "Shift-Free mode should NOT force General Shift!"
    assert rec.late_minutes == 0, "Shift-Free mode should NOT mark false Late Arrival!"
    assert rec.status == "ON_DUTY"
    print("[PASS] Shift-Free Punch-In at 04:50 PM IST recorded with shift_id=None and late_minutes=0")

    # 3. Check live working hours 2h 10m later on Dec 1 evening (7:00 PM IST)
    t_dec1_evening = datetime(2026, 12, 1, 19, 0, 0, tzinfo=IST)
    dash_live = service.get_today_duty_status(db, gg_user, now_override=t_dec1_evening)
    assert dash_live.shift_name is None
    assert dash_live.shift_timings is None
    assert dash_live.punch_in_display == "04:50 PM"
    assert dash_live.punch_out_display == "N/A"
    assert dash_live.is_live_counting is True
    assert dash_live.todays_working_formatted == "02h 10m 00s"
    print("[PASS] Live working hours count accurately on Dec 1 while ON_DUTY")

    # 4. Next morning (Dec 2, 11:14 AM IST) after midnight 12:00 AM cutoff:
    # Old forgotten session MUST auto-close as INCOMPLETE (0 hours, Punch Out N/A) and dashboard resets!
    dash_dec2 = service.get_today_duty_status(db, gg_user, now_override=t_dec2_morning)
    assert dash_dec2.attendance_date == date(2026, 12, 2)
    assert dash_dec2.status == "NOT_CHECKED_IN"
    assert dash_dec2.can_punch_in is True
    assert dash_dec2.can_punch_out is False
    assert dash_dec2.punch_in_display == "N/A"
    assert dash_dec2.punch_out_display == "N/A"
    assert dash_dec2.is_live_counting is False
    assert dash_dec2.todays_working_seconds == 0
    assert dash_dec2.todays_working_formatted == "00h 00m 00s"

    db.refresh(rec)
    assert rec.status == "INCOMPLETE"
    assert rec.punch_out_time is None
    assert rec.gross_duration_minutes == 0
    print("[PASS] After 12:00 AM IST midnight, forgotten Dec 1 session auto-closed (INCOMPLETE, 0 hrs) & Dec 2 dashboard reset to 00h 00m 00s with Punch In enabled!")

    # 5. User punches in on Dec 2 at 11:20 AM IST, punches out at 08:20 PM IST (9 hours worked)
    # Verify NO forced 60-minute shift break deduction!
    t_dec2_in = datetime(2026, 12, 2, 11, 20, 0, tzinfo=IST)
    t_dec2_out = datetime(2026, 12, 2, 20, 20, 0, tzinfo=IST)
    rec2 = service.punch_in(db, gg_user, method="SELF_BUTTON", now_override=t_dec2_in)
    assert rec2.attendance_date == date(2026, 12, 2)
    rec2_out = service.punch_out(db, gg_user, method="SELF_BUTTON", now_override=t_dec2_out)
    assert rec2_out.status == "PRESENT"
    assert rec2_out.gross_duration_minutes == 540
    assert rec2_out.net_duration_minutes == 540, f"Expected exact 540 mins without shift deduction, got {rec2_out.net_duration_minutes}"
    assert rec2_out.overtime_minutes == 60
    print("[PASS] Shift-Free Punch-Out preserves exact worked hours (540 mins = 9h 00m) with zero forced break deduction!")

    # 6. Exact calendar days in monthly summary (Dec 2026 = 31 days)
    summary = service.get_my_monthly_summary(db, gg_user, month=12, year=2026)
    assert summary.total_calendar_days == 31
    assert summary.late_arrivals == 0
    assert summary.total_net_hours == 9.0
    print("[PASS] Monthly summary reports real calendar days (31 for Dec) and 0 false late arrivals")

    # 7. Verify second punch-in in same Dec 2 cycle blocked until 12:00 AM IST
    try:
        service.punch_in(db, gg_user, method="SELF_BUTTON", now_override=t_dec2_out)
        assert False, "Second punch-in within same day should be blocked"
    except ValueError as err:
        assert "12:00 AM IST" in str(err)
        print(f"[PASS] Same-day repeat punch-in blocked cleanly: {err}")

    # 8. Universal /attendance/dashboard handler check
    wb_dash = get_my_attendance_dashboard(user=wb_user, db=db)
    assert wb_dash.role == "weighbridge"
    assert wb_dash.punch_in_display == "N/A"
    assert wb_dash.punch_out_display == "N/A"
    print("[PASS] Universal /attendance/dashboard works cleanly for all roles")

    db.close()
    print("\nALL 12 AM IST MIDNIGHT & SHIFT-FREE ATTENDANCE TESTS PASSED (100%)\n")


if __name__ == "__main__":
    run_tests()
