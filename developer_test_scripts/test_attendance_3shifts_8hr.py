import os
import sys
from datetime import date, datetime, timedelta, timezone

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.core.all_models  # noqa: F401
from app.auth.models import Role, User
from app.core.database import Base
from app.core.security import hash_password
from app.attendance import service
from app.attendance.router import (
    assign_shift_to_employee,
    delete_shift_assignment,
    list_shift_assignments,
    list_shifts,
    update_shift,
)
from app.attendance.schemas import ShiftAssignmentRequest, ShiftUpdateRequest


IST = timezone(timedelta(hours=5, minutes=30))


def run_tests():
    print("\n========================================================")
    print("  TESTING 3 x 8-HOUR EDITABLE SHIFTS & OVERNIGHT RESET")
    print("========================================================\n")

    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = TestingSession()

    try:
        role_hr = Role(name="hr", display_name="HR")
        role_adm = Role(name="admin", display_name="Admin")
        role_gg = Role(name="gate_guard", display_name="Gate Guard")
        db.add_all([role_hr, role_adm, role_gg])
        db.commit()

        hr_user = User(
            username="hr_shift",
            full_name="Pooja HR",
            email="hr_shift@kongos.com",
            password_hash=hash_password("123456789"),
            role_id=role_hr.id,
            is_active=True,
        )
        admin_user = User(
            username="admin_shift",
            full_name="demoadmin3 Admin",
            email="admin_shift@kongos.com",
            password_hash=hash_password("123456789"),
            role_id=role_adm.id,
            is_active=True,
        )
        guard1 = User(
            username="gg_morning",
            full_name="Morning Guard",
            email="gg_m@kongos.com",
            password_hash=hash_password("123456789"),
            role_id=role_gg.id,
            is_active=True,
        )
        guard2 = User(
            username="gg_night",
            full_name="Night Guard",
            email="gg_n@kongos.com",
            password_hash=hash_password("123456789"),
            role_id=role_gg.id,
            is_active=True,
        )
        db.add_all([hr_user, admin_user, guard1, guard2])
        db.commit()
        for u in (hr_user, admin_user, guard1, guard2):
            db.refresh(u)

        # 1. Verify 3 x 8-hour default shifts
        shifts = list_shifts(current_user=hr_user, db=db)
        assert len(shifts) == 3
        codes = {s.code: s for s in shifts}
        assert codes["SHIFT_MORNING"].start_time == "06:00" and codes["SHIFT_MORNING"].end_time == "14:00"
        assert codes["SHIFT_EVENING"].start_time == "14:00" and codes["SHIFT_EVENING"].end_time == "22:00"
        assert codes["SHIFT_NIGHT"].start_time == "22:00" and codes["SHIFT_NIGHT"].end_time == "06:00"
        assert codes["SHIFT_NIGHT"].is_overnight is True
        assert all(s.full_day_minimum_minutes == 480 for s in shifts)
        print("[PASS] 3 x 8-hour default shifts verified (06-14, 14-22, 22-06)")

        # 2. Both HR & Admin can edit shifts
        edited_hr = update_shift(
            shift_id=codes["SHIFT_MORNING"].id,
            payload=ShiftUpdateRequest(grace_period_minutes=10),
            current_user=hr_user,
            db=db,
        )
        assert edited_hr.grace_period_minutes == 10
        edited_admin = update_shift(
            shift_id=codes["SHIFT_MORNING"].id,
            payload=ShiftUpdateRequest(grace_period_minutes=15, name="Morning Shift A (8h)"),
            current_user=admin_user,
            db=db,
        )
        assert edited_admin.grace_period_minutes == 15
        assert edited_admin.name == "Morning Shift A (8h)"
        print("[PASS] Both HR and Admin can edit shifts cleanly")

        # 3. Assign Morning Shift to guard1 & Night Shift to guard2
        res1 = assign_shift_to_employee(
            payload=ShiftAssignmentRequest(
                user_id=guard1.id,
                shift_id=codes["SHIFT_MORNING"].id,
                effective_from=date(2026, 12, 7),
            ),
            current_user=hr_user,
            db=db,
        )
        assert res1["success"] is True

        res2 = assign_shift_to_employee(
            payload=ShiftAssignmentRequest(
                user_id=guard2.id,
                shift_id=codes["SHIFT_NIGHT"].id,
                effective_from=date(2026, 12, 7),
            ),
            current_user=admin_user,
            db=db,
        )
        assert res2["success"] is True

        listed = list_shift_assignments(user_id=None, shift_id=None, current_user=hr_user, db=db)
        assert len(listed) == 2
        print("[PASS] HR/Admin shift assignment & listing verified for multiple workers")

        # 4. Morning Shift calculation (06:30 IST in -> 30m late; 14:30 IST out -> PRESENT 8h)
        t_m_in = datetime(2026, 12, 7, 6, 30, tzinfo=IST)
        rec_m = service.punch_in(db, guard1, method="SELF_BUTTON", now_override=t_m_in)
        assert rec_m.shift_id == codes["SHIFT_MORNING"].id
        assert rec_m.late_minutes == 30

        t_m_out = datetime(2026, 12, 7, 14, 30, tzinfo=IST)
        rec_m_out = service.punch_out(db, guard1, method="SELF_BUTTON", now_override=t_m_out)
        assert rec_m_out.status == "PRESENT"
        assert rec_m_out.net_duration_minutes == 480
        print("[PASS] Morning Shift: 06:30 in -> 30m late; 14:30 out -> PRESENT (480 mins)")

        # 5. Night Shift crossing 12:00 AM IST midnight (22:25 IST Dec 7 -> 00:30 AM Dec 8 -> 06:25 AM Dec 8)
        t_n_in = datetime(2026, 12, 7, 22, 25, tzinfo=IST)
        rec_n = service.punch_in(db, guard2, method="SELF_BUTTON", now_override=t_n_in)
        assert rec_n.shift_id == codes["SHIFT_NIGHT"].id
        assert rec_n.late_minutes == 25
        assert rec_n.attendance_date == date(2026, 12, 7)

        t_after_midnight = datetime(2026, 12, 8, 0, 30, tzinfo=IST)
        dash_night = service.get_today_duty_status(db, guard2, now_override=t_after_midnight)
        assert dash_night.status == "ON_DUTY", f"Expected ON_DUTY after midnight, got {dash_night.status}"
        assert dash_night.can_punch_out is True
        assert dash_night.is_live_counting is True
        print("[PASS] Night Shift stays ON_DUTY past 12:00 AM IST midnight (not prematurely closed)")

        t_n_out = datetime(2026, 12, 8, 6, 25, tzinfo=IST)
        rec_n_out = service.punch_out(db, guard2, method="SELF_BUTTON", now_override=t_n_out)
        assert rec_n_out.status == "PRESENT"
        assert rec_n_out.net_duration_minutes == 480
        print("[PASS] Night Shift 06:25 AM punch-out completes Dec 7 duty as PRESENT (480 mins)")

        # 6. Remove shift assignment reverts worker cleanly
        del_res = delete_shift_assignment(assignment_id=res1["assignment_id"], current_user=hr_user, db=db)
        assert del_res["success"] is True
        assert service.get_user_effective_shift(db, guard1.id, datetime(2026, 12, 8, 9, 0, tzinfo=IST)) is None
        print("[PASS] Shift unassignment cleanly reverts worker to Shift-Free mode")

        print("\nALL 3 x 8-HOUR SHIFT & OVERNIGHT RESET TESTS PASSED (100%)\n")
    finally:
        db.close()


if __name__ == "__main__":
    run_tests()
