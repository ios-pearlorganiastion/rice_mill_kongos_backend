import os
import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base
import app.core.all_models  # noqa: F401
from app.auth.models import Role, User
from app.staff.gate_guard.models import GateInwardEntry
from app.staff.gate_guard.router import (
    router as gg_router,
    get_gate_guard_dashboard,
    edit_gate_entry,
    delete_gate_entry,
)
from app.staff.gate_guard.schemas import (
    GateGuardEntryUpdate,
    GateGuardVehicleEntryCreate,
)
from app.staff.inward_workflow_router import (
    gate_guard_complete_entry,
    gate_guard_dashboard,
    gate_guard_update_inward_entry,
    gate_guard_delete_inward_entry,
)
from app.staff.weighbridge.models import WeighmentRecord
from app.staff.weighbridge.schemas import WeighbridgeInwardRegisterCreate
from app.staff.weighbridge.service import weighment_service


def run_tests():
    print("\n========================================================")
    print("  TESTING GATE GUARD DASHBOARD, EDIT & DELETE APIS")
    print("========================================================\n")

    # 1. Verify route ordering before /{user_id}
    paths = [r.path for r in gg_router.routes]
    dash_idx = paths.index("/staff/gate_guard/dashboard")
    uid_idx = paths.index("/staff/gate_guard/{user_id}")
    assert dash_idx < uid_idx, "Gate Guard dashboard route MUST come before /{user_id}"
    print(f"[PASS] Route ordering verified: dashboard at {dash_idx} < {{user_id}} at {uid_idx}")

    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = TestingSession()

    role_wb = Role(id=1, name="weighbridge", display_name="Weighbridge")
    role_gg = Role(id=2, name="gate_guard", display_name="Gate Guard")
    role_sup = Role(id=3, name="supervisor", display_name="Supervisor")
    db.add_all([role_wb, role_gg, role_sup])
    db.commit()

    wb_user = User(
        id=10, username="wb1", full_name="WB Operator", email="wb1@kongos.com",
        password_hash="x", role_id=role_wb.id, is_active=True,
    )
    gg_a = User(
        id=11, username="gg_a", full_name="demouser Guard", email="gga@kongos.com",
        password_hash="x", role_id=role_gg.id, is_active=True,
    )
    gg_b = User(
        id=12, username="gg_b", full_name="Bahadur Guard", email="ggb@kongos.com",
        password_hash="x", role_id=role_gg.id, is_active=True,
    )
    db.add_all([wb_user, gg_a, gg_b])
    db.commit()

    today_dt = datetime.now(timezone.utc).replace(hour=10, minute=0, second=0, microsecond=0)
    today_date = today_dt.date()
    yesterday_dt = today_dt - timedelta(days=1)

    # 2. Empty Dashboard check
    empty = get_gate_guard_dashboard(target_date=today_date, db=db, current_user=gg_a)
    assert empty.total_gate_entries_done == 0
    assert empty.pending_gate_verification_count == 0
    assert empty.recent_gate_entries == []
    print("[PASS] Empty Gate Guard dashboard returns zero counts cleanly")

    # 3. Register 4 trucks at Weighbridge
    t1 = weighment_service.register_inward_truck(
        db,
        WeighbridgeInwardRegisterCreate(
            vehicle_number="UP32AA1001", driver_name="Raju", material_type="Paddy",
            procurement_channel="Government", gross_weight=Decimal("25000.00"),
            arrival_date_time=yesterday_dt,
        ),
        wb_user.id,
    )
    t2 = weighment_service.register_inward_truck(
        db,
        WeighbridgeInwardRegisterCreate(
            vehicle_number="UP32AA1002", driver_name="Sonu", material_type="Paddy",
            procurement_channel="Private", gross_weight=Decimal("20000.00"),
            arrival_date_time=today_dt,
        ),
        wb_user.id,
    )
    t3 = weighment_service.register_inward_truck(
        db,
        WeighbridgeInwardRegisterCreate(
            vehicle_number="UP32AA1003", driver_name="Monu", material_type="Wheat",
            procurement_channel="Government", gross_weight=Decimal("30000.00"),
            arrival_date_time=today_dt,
        ),
        wb_user.id,
    )
    t4 = weighment_service.register_inward_truck(
        db,
        WeighbridgeInwardRegisterCreate(
            vehicle_number="UP32AA1004", driver_name="Kallu", material_type="Paddy",
            procurement_channel="Private", gross_weight=Decimal("18000.00"),
            arrival_date_time=today_dt,
        ),
        wb_user.id,
    )

    # Complete gate entries for t1 (yesterday by gg_a -> later COMPLETED), t2 (today by gg_a), t3 (today by gg_b -> later SUPERVISOR_UPDATED)
    gate_guard_complete_entry(GateGuardVehicleEntryCreate(vehicle_number="UP32AA1001"), db, gg_a)
    e1 = db.query(GateInwardEntry).filter_by(gate_token=t1.gate_token).one()
    e1.gate_entry_date_time = yesterday_dt
    e1.status = "COMPLETED"
    db.commit()

    gate_guard_complete_entry(GateGuardVehicleEntryCreate(vehicle_number="UP32AA1002", remarks="Seal checked"), db, gg_a)
    gate_guard_complete_entry(GateGuardVehicleEntryCreate(vehicle_number="UP32AA1003"), db, gg_b)
    e3 = db.query(GateInwardEntry).filter_by(gate_token=t3.gate_token).one()
    e3.status = "SUPERVISOR_UPDATED"
    db.commit()

    # 4. Check Dashboard for Guard A today
    dash_a = gate_guard_dashboard(target_date=today_date, db=db, current_user=gg_a)
    assert dash_a.total_gate_entries_done == 3
    assert dash_a.today_gate_entries_done == 2
    assert dash_a.my_total_gate_entries_done == 2
    assert dash_a.my_today_gate_entries_done == 1
    assert dash_a.pending_gate_verification_count == 1  # t4 waiting outside gate
    assert dash_a.trucks_inside_mill_count == 2         # t2, t3 still active inside
    assert dash_a.completed_exited_trucks_count == 1    # t1 completed
    assert dash_a.government_channel_entries_count == 2 # t1, t3
    assert dash_a.private_channel_entries_count == 1    # t2
    assert dash_a.today_total_gross_weight_kg == Decimal("50000.00")
    assert dash_a.today_total_gross_weight_mt == Decimal("50.000")
    assert len(dash_a.recent_gate_entries) == 3
    print("[PASS] Gate Guard dashboard counts, queues, channels, weights & feed verified!")

    # 5. Edit Gate Entry when status == GATE_ENTRY_COMPLETED (t2)
    edited = gate_guard_update_inward_entry(
        t2.gate_token,
        GateGuardEntryUpdate(
            driver_name="Sonu Yadav",
            driver_mobile="9988776655",
            challan_number="PVT-4455",
            remarks="Verified seal + tarpaulin intact",
        ),
        db,
        gg_a,
    )
    assert edited.driver_name == "Sonu Yadav"
    assert edited.remarks == "Verified seal + tarpaulin intact"
    assert edited.status == "GATE_ENTRY_COMPLETED"
    print("[PASS] Edit Gate Entry succeeded while status=GATE_ENTRY_COMPLETED")

    # Alias /staff/gate_guard/inward/entry/{identifier} also works
    edited2 = edit_gate_entry(
        t2.vehicle_number,
        GateGuardEntryUpdate(transporter_name="Fast Grain Carriers"),
        db,
        gg_a,
    )
    assert edited2.transporter_name == "Fast Grain Carriers"
    print("[PASS] Edit Gate Entry alias by vehicle number succeeded")

    # Edit MUST fail when status == SUPERVISOR_UPDATED (t3)
    try:
        gate_guard_update_inward_entry(
            t3.gate_token,
            GateGuardEntryUpdate(remarks="Late edit attempt"),
            db,
            gg_b,
        )
        assert False, "Edit should be blocked once status is SUPERVISOR_UPDATED!"
    except HTTPException as exc:
        assert exc.status_code == 400
        assert "GATE_ENTRY_COMPLETED" in exc.detail
        print(f"[PASS] Edit blocked for status=SUPERVISOR_UPDATED: {exc.detail}")

    # 6. Delete Gate Entry MUST fail when status == SUPERVISOR_UPDATED (t3)
    try:
        gate_guard_delete_inward_entry(t3.gate_token, permanent=False, db=db, current_user=gg_b)
        assert False, "Delete should be blocked once status is SUPERVISOR_UPDATED!"
    except HTTPException as exc:
        assert exc.status_code == 400
        assert "GATE_ENTRY_COMPLETED" in exc.detail
        print(f"[PASS] Delete blocked for status=SUPERVISOR_UPDATED: {exc.detail}")

    # 7. Delete Gate Entry when status == GATE_ENTRY_COMPLETED (default: revert to WEIGHBRIDGE_REGISTERED)
    del_revert = gate_guard_delete_inward_entry(t2.gate_token, permanent=False, db=db, current_user=gg_a)
    assert del_revert["action_taken"] == "reverted_to_weighbridge_registered"
    assert del_revert["current_entry_status"] == "WEIGHBRIDGE_REGISTERED"

    dash_after_revert = get_gate_guard_dashboard(target_date=today_date, db=db, current_user=gg_a)
    assert dash_after_revert.total_gate_entries_done == 2
    assert dash_after_revert.pending_gate_verification_count == 2  # t2 + t4
    print("[PASS] Delete (revert) moved t2 back to WEIGHBRIDGE_REGISTERED & updated dashboard counts!")

    # Guard can re-complete gate entry on t2, then test permanent=True soft-delete
    gate_guard_complete_entry(GateGuardVehicleEntryCreate(vehicle_number=t2.vehicle_number), db, gg_a)
    del_perm = delete_gate_entry(t2.gate_token, permanent=True, db=db, current_user=gg_a)
    assert del_perm["action_taken"] == "soft_deleted"
    e2_db = db.query(GateInwardEntry).filter_by(gate_token=t2.gate_token).one()
    w2_db = db.query(WeighmentRecord).filter_by(gate_token=t2.gate_token).one()
    assert e2_db.is_deleted is True
    assert w2_db.is_deleted is True
    print("[PASS] Permanent soft-delete cleanly soft-deleted both inward & weighment records")

    db.close()
    print("\nALL GATE GUARD DASHBOARD, EDIT & DELETE TESTS PASSED (100%)\n")


if __name__ == "__main__":
    run_tests()
