import os
import sys
from datetime import date, datetime, time, timedelta

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base
import app.core.all_models  # noqa: F401
from app.auth.models import Role, User
from app.appointments.models import Appointment
from app.appointments import service

def run_tests():
    print("\n========================================================")
    print("  TESTING APPOINTMENTS RESCHEDULE & ADMIN APPROVAL FLOW")
    print("========================================================\n")

    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = TestingSession()

    # 1. Setup Roles & Users
    role_admin = Role(id=1, name="admin", display_name="Admin")
    role_owner = Role(id=2, name="owner", display_name="Owner")
    role_guard = Role(id=3, name="gate_guard", display_name="Gate Guard")
    role_supervisor = Role(id=4, name="supervisor", display_name="Supervisor")
    db.add_all([role_admin, role_owner, role_guard, role_supervisor])
    db.commit()

    admin_user = User(
        id=1, username="admin", full_name="Mill Admin", email="admin@kongos.com", password_hash="dummy_hash", role_id=role_admin.id, is_active=True
    )
    guard_user = User(
        id=2, username="guard", full_name="demouser Guard", email="demouser@kongos.com", password_hash="dummy_hash", role_id=role_guard.id, is_active=True
    )
    sup_user = User(
        id=3, username="sup", full_name="demosupervisor Supervisor", email="demosupervisor@kongos.com", password_hash="dummy_hash", role_id=role_supervisor.id, is_active=True
    )
    db.add_all([admin_user, guard_user, sup_user])
    db.commit()

    test_date = date.today() + timedelta(days=2)
    next_date = date.today() + timedelta(days=3)
    print(f"Target test dates: {test_date} and {next_date}")

    # 2. Staff books appointment at 10:00 - 10:30 on test_date
    appt = service.book_appointment(
        db,
        user=guard_user,
        meeting_date=test_date,
        start_time=time(10, 0),
        end_time=time(10, 30),
        appointment_type="in_person",
        purpose="Discuss gate shift handover",
    )
    assert appt.id is not None
    assert appt.status == "SCHEDULED"
    print(f"Step 1: Appointment #{appt.id} booked successfully by Gate Guard ({appt.start_time} - {appt.end_time}).")

    # 3. Staff requests Reschedule to 11:00 - 11:30 on test_date
    appt, msg = service.reschedule_appointment(
        db,
        appointment_id=appt.id,
        user=guard_user,
        new_meeting_date=test_date,
        new_start_time=time(11, 0),
        new_end_time=time(11, 30),
        reason="Gate handover running late",
    )
    assert appt.status == "RESCHEDULE_REQUESTED"
    assert appt.reschedule_requested_date == test_date
    assert appt.reschedule_requested_start_time == time(11, 0)
    assert appt.reschedule_requested_end_time == time(11, 30)
    assert "Awaiting Admin confirmation" in msg
    print(f"Step 2: Reschedule requested by Staff. Status is now '{appt.status}'.")

    # 4. Verify Slot Availability Engine holds both original and requested slots
    slots_res = service.get_available_slots(db, meeting_date=test_date, current_user=guard_user)
    slot_10 = next(s for s in slots_res["slots"] if s["start_time"] == "10:00")
    slot_11 = next(s for s in slots_res["slots"] if s["start_time"] == "11:00")
    assert slot_10["is_available"] is False, "Original slot 10:00 must be held!"
    assert slot_11["is_available"] is False, "Requested slot 11:00 must be provisionally held!"
    print("Step 3: Verified both original (10:00) and requested provisional (11:00) slots are held.")

    # 5. Admin lists pending reschedules
    pending = service.list_pending_reschedules(db)
    assert len(pending) == 1
    assert pending[0].id == appt.id
    print(f"Step 4: Admin listed {len(pending)} pending reschedule request(s).")

    # 6. Admin REJECTS the reschedule request
    appt, rej_msg = service.review_reschedule_request(
        db,
        appointment_id=appt.id,
        admin=admin_user,
        action="REJECT",
        notes="Admin busy at 11:00, please keep original time",
    )
    assert appt.status == "SCHEDULED"
    assert appt.meeting_date == test_date
    assert appt.start_time == time(10, 0)
    assert appt.end_time == time(10, 30)
    assert appt.reschedule_requested_date is None
    print(f"Step 5: Admin rejected request. Reverted to original schedule ({appt.start_time} - {appt.end_time}).")

    # Verify provisional slot 11:00 is now released back to AVAILABLE
    slots_res2 = service.get_available_slots(db, meeting_date=test_date, current_user=guard_user)
    slot_11_after = next(s for s in slots_res2["slots"] if s["start_time"] == "11:00")
    assert slot_11_after["is_available"] is True, "Rejected slot 11:00 must be free again!"
    print("Step 6: Verified slot 11:00 is now AVAILABLE again.")

    # 7. Staff requests Reschedule to next_date at 14:00 - 14:30
    appt, msg2 = service.reschedule_appointment(
        db,
        appointment_id=appt.id,
        user=guard_user,
        new_meeting_date=next_date,
        new_start_time=time(14, 0),
        new_end_time=time(14, 30),
        reason="Moving to day after tomorrow afternoon",
    )
    assert appt.status == "RESCHEDULE_REQUESTED"
    print(f"Step 7: Staff requested new reschedule to {next_date} 14:00 - 14:30.")

    # 8. Admin APPROVES the reschedule request
    appt, app_msg = service.review_reschedule_request(
        db,
        appointment_id=appt.id,
        admin=admin_user,
        action="APPROVE",
        notes="Approved by Admin",
    )
    assert appt.status == "SCHEDULED"
    assert appt.meeting_date == next_date
    assert appt.start_time == time(14, 0)
    assert appt.end_time == time(14, 30)
    print(f"Step 8: Admin APPROVED request. Appointment successfully moved to {appt.meeting_date} ({appt.start_time} - {appt.end_time}).")

    # Old slot 10:00 on test_date must be completely free now
    slots_old_date = service.get_available_slots(db, meeting_date=test_date, current_user=guard_user)
    slot_10_old = next(s for s in slots_old_date["slots"] if s["start_time"] == "10:00")
    assert slot_10_old["is_available"] is True, "Old slot 10:00 must be free after approval!"
    print("Step 9: Verified old date slot 10:00 is now completely free.")

    # 9. Test Admin Direct 1-Click Instant Reschedule (Bypasses Approval)
    appt, direct_msg = service.reschedule_appointment(
        db,
        appointment_id=appt.id,
        user=admin_user,
        new_meeting_date=next_date,
        new_start_time=time(16, 0),
        new_end_time=time(16, 30),
        reason="Direct move by Admin",
    )
    assert appt.status == "SCHEDULED"
    assert appt.start_time == time(16, 0)
    assert "directly by Admin" in direct_msg
    print(f"Step 10: Admin direct instant reschedule succeeded ({appt.start_time} - {appt.end_time}).")

    # 10. Security & Permission Tests
    # Other staff (Supervisor) cannot reschedule Guard's appointment
    try:
        service.reschedule_appointment(
            db,
            appointment_id=appt.id,
            user=sup_user,
            new_meeting_date=next_date,
            new_start_time=time(17, 0),
            new_end_time=time(17, 30),
        )
        assert False, "Unauthorized user should not be able to reschedule!"
    except PermissionError:
        print("Step 11: Security check passed (Unauthorized staff cannot reschedule other's meeting).")

    # Cannot reschedule completed appointment
    appt.status = "COMPLETED"
    db.commit()
    try:
        service.reschedule_appointment(
            db,
            appointment_id=appt.id,
            user=guard_user,
            new_meeting_date=next_date,
            new_start_time=time(17, 0),
            new_end_time=time(17, 30),
        )
        assert False, "Completed appointment should not be rescheduled!"
    except ValueError:
        print("Step 12: Business rule passed (Cannot reschedule COMPLETED appointment).")

    print("\n========================================================")
    print("  ALL 12 APPOINTMENT RESCHEDULE TESTS PASSED (100% OK)  ")
    print("========================================================\n")

if __name__ == "__main__":
    run_tests()
