import os
import sys
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def run_tests():
    print("========================================")
    print("STARTING APPOINTMENT / MEETING SCHEDULER TESTS")
    print("========================================")

    # 1. Login Gate Guard (Staff) & Owner (Admin)
    resp_gg = client.post("/auth/verify-otp", json={"mobile": "9123456780", "otp": "123456"})
    assert resp_gg.status_code == 200, f"Gate Guard login failed: {resp_gg.text}"
    gg_token = resp_gg.json()["access_token"]
    gg_headers = {"Authorization": f"Bearer {gg_token}"}
    print("Gate Guard logged in successfully. Token acquired.")

    resp_owner = client.post("/auth/verify-otp", json={"mobile": "9876543210", "otp": "123456"})
    assert resp_owner.status_code == 200, f"Owner login failed: {resp_owner.text}"
    owner_token = resp_owner.json()["access_token"]
    owner_headers = {"Authorization": f"Bearer {owner_token}"}
    print("Owner logged in successfully. Token acquired.")

    test_date = date.today() + timedelta(days=2)
    test_date_str = test_date.isoformat()
    print(f"Using test date: {test_date_str}")

    from app.core.database import SessionLocal
    from app.appointments.models import Appointment
    with SessionLocal() as db:
        db.query(Appointment).filter(Appointment.meeting_date == test_date).delete()
        db.commit()


    # 2. Check 24-hr available slots for test_date
    resp = client.get(
        f"/appointments/available-slots?date={test_date_str}&slot_minutes=30",
        headers=gg_headers,
    )
    print("Test 1 (Get Available Slots):", resp.status_code)
    assert resp.status_code == 200
    data = resp.json()
    assert data["meeting_date"] == test_date_str
    assert data["slot_duration_minutes"] == 30
    assert data["total_slots"] == 48  # 24 hours * 2
    assert data["available_slots"] == 48
    assert data["booked_slots"] == 0
    print(f"Total 24h slots generated: {data['total_slots']}, Available: {data['available_slots']}")

    # 3. Staff books a slot (e.g. 10:00 to 10:30) with type 'video_call'
    book_payload = {
        "meeting_date": test_date_str,
        "start_time": "10:00:00",
        "end_time": "10:30:00",
        "appointment_type": "video_call",
        "purpose": "Discuss gate pass automation and discrepancy with owner",
    }
    resp = client.post("/appointments/book", json=book_payload, headers=gg_headers)
    print("Test 2 (Staff Book Slot - Video Call):", resp.status_code, resp.json())
    assert resp.status_code == 201
    appt1 = resp.json()
    assert appt1["status"] == "SCHEDULED"
    assert appt1["appointment_type"] == "video_call"
    assert appt1["appointment_type_display"] == "Video Call"
    assert appt1["staff_role"] == "gate_guard"
    appt1_id = appt1["id"]

    # 4. Check available slots: 10:00-10:30 should now be BOOKED
    resp = client.get(
        f"/appointments/available-slots?date={test_date_str}&slot_minutes=30",
        headers=gg_headers,
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["booked_slots"] == 1
    assert data["available_slots"] == 47
    slot_10 = next(s for s in data["slots"] if s["start_time"] == "10:00")
    assert slot_10["is_available"] is False
    assert slot_10["status"] == "BOOKED"
    assert slot_10["appointment_id"] == appt1_id
    print("Test 3 (Slot successfully marked BOOKED):", slot_10)

    # 5. Try collision: double booking exact slot or overlapping slot (10:15 - 10:45)
    resp_conflict = client.post(
        "/appointments/book",
        json={
            "meeting_date": test_date_str,
            "start_time": "10:15:00",
            "end_time": "10:45:00",
            "appointment_type": "call",
            "purpose": "Trying to overlap",
        },
        headers=gg_headers,
    )
    print("Test 4 (Double Booking Overlap Prevention):", resp_conflict.status_code, resp_conflict.json())
    assert resp_conflict.status_code == 400
    assert "already booked" in resp_conflict.json()["detail"]

    # 6. Admin attempts to book meeting with themselves (must be rejected)
    resp_admin_book = client.post(
        "/appointments/book",
        json={
            "meeting_date": test_date_str,
            "start_time": "11:00:00",
            "end_time": "11:30:00",
            "appointment_type": "in_person",
            "purpose": "Admin self meeting",
        },
        headers=owner_headers,
    )
    print("Test 5 (Admin Self Booking Prevention):", resp_admin_book.status_code, resp_admin_book.json())
    assert resp_admin_book.status_code == 400
    assert "cannot book meetings with themselves" in resp_admin_book.json()["detail"]

    # 7. Admin blocks out slot as BUSY (e.g. 14:00 to 15:00)
    block_payload = {
        "meeting_date": test_date_str,
        "start_time": "14:00:00",
        "end_time": "15:00:00",
        "reason": "Out of office - Factory inspection",
    }
    resp_block = client.post(
        "/appointments/admin/block-slot", json=block_payload, headers=owner_headers
    )
    print("Test 6 (Admin Block Slot - Busy):", resp_block.status_code, resp_block.json())
    assert resp_block.status_code == 201
    assert resp_block.json()["status"] == "BUSY_BLOCKED"

    # 8. Staff attempts to book inside the admin blocked slot
    resp_staff_block_conflict = client.post(
        "/appointments/book",
        json={
            "meeting_date": test_date_str,
            "start_time": "14:30:00",
            "end_time": "15:00:00",
            "appointment_type": "in_person",
            "purpose": "Meeting during busy time",
        },
        headers=gg_headers,
    )
    print("Test 7 (Staff Booking in Busy Blocked Slot Prevention):", resp_staff_block_conflict.status_code)
    assert resp_staff_block_conflict.status_code == 400
    assert "busy / blocked" in resp_staff_block_conflict.json()["detail"]

    # 9. View My Appointments (Staff)
    resp_my = client.get("/appointments/my-appointments", headers=gg_headers)
    print("Test 8 (Staff My Appointments):", resp_my.status_code, len(resp_my.json()))
    assert resp_my.status_code == 200
    assert any(a["id"] == appt1_id for a in resp_my.json())

    # 10. Admin View All Appointments (Must ONLY contain staff bookings, NO admin/owner records)
    resp_admin_all = client.get(
        f"/appointments/admin/all?date={test_date_str}", headers=owner_headers
    )
    print("Test 9 (Admin View All - Staff Appointments only):", resp_admin_all.status_code, len(resp_admin_all.json()))
    assert resp_admin_all.status_code == 200
    for a in resp_admin_all.json():
        assert a["staff_role"] not in ("admin", "owner"), "Admin/Owner must NOT be in appointments list"
        assert a["status"] != "BUSY_BLOCKED", "BUSY_BLOCKED slots must NOT be in appointments list"

    # 10b. Admin View Blocked Slots (Separate Dedicated Endpoint)
    resp_blocked = client.get(
        f"/appointments/admin/blocked-slots?date={test_date_str}", headers=owner_headers
    )
    assert resp_blocked.status_code == 200
    assert len(resp_blocked.json()) >= 1
    assert any(b["status"] == "BUSY_BLOCKED" for b in resp_blocked.json())
    print("Test 9b (Admin View Blocked Slots Verified):", len(resp_blocked.json()))

    # 11. Staff cancels their own appointment
    resp_cancel = client.patch(
        f"/appointments/{appt1_id}/cancel",
        json={"reason": "Issues resolved internally, no meeting needed."},
        headers=gg_headers,
    )
    print("Test 10 (Staff Cancel Own Appointment):", resp_cancel.status_code, resp_cancel.json())
    assert resp_cancel.status_code == 200
    assert resp_cancel.json()["status"] == "CANCELLED"
    assert resp_cancel.json()["cancellation_reason"] == "Issues resolved internally, no meeting needed."

    # 12. Verify slot 10:00-10:30 is now AVAILABLE again after cancellation
    resp = client.get(
        f"/appointments/available-slots?date={test_date_str}&slot_minutes=30",
        headers=gg_headers,
    )
    data = resp.json()
    slot_10_after = next(s for s in data["slots"] if s["start_time"] == "10:00")
    assert slot_10_after["is_available"] is True
    assert slot_10_after["status"] == "AVAILABLE"
    print("Test 11 (Cancelled Slot is Free Again):", slot_10_after)

    # 13. Book another slot with in_person type and test Admin Cancel
    resp_new = client.post(
        "/appointments/book",
        json={
            "meeting_date": test_date_str,
            "start_time": "16:00:00",
            "end_time": "16:30:00",
            "appointment_type": "in_person",
            "purpose": "Quarterly gate security review",
        },
        headers=gg_headers,
    )
    assert resp_new.status_code == 201
    appt2_id = resp_new.json()["id"]

    resp_admin_cancel = client.patch(
        f"/appointments/admin/{appt2_id}/cancel",
        json={"reason": "Owner traveling out of station on this day"},
        headers=owner_headers,
    )
    print("Test 12 (Admin Cancel Appointment):", resp_admin_cancel.status_code, resp_admin_cancel.json())
    assert resp_admin_cancel.status_code == 200
    assert resp_admin_cancel.json()["status"] == "CANCELLED"
    assert "Owner traveling" in resp_admin_cancel.json()["cancellation_reason"]

    # 14. Admin updates an appointment status to COMPLETED
    resp_status = client.patch(
        f"/appointments/admin/{appt2_id}/status",
        json={"status": "COMPLETED"},
        headers=owner_headers,
    )
    print("Test 13 (Admin Update Status to COMPLETED):", resp_status.status_code, resp_status.json()["status"])
    assert resp_status.status_code == 200
    assert resp_status.json()["status"] == "COMPLETED"

    print("========================================")
    print("ALL 13 APPOINTMENT / MEETING TESTS PASSED!")
    print("========================================")


if __name__ == "__main__":
    run_tests()
