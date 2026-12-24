import os
import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base
import app.core.all_models  # noqa: F401
from app.auth.models import Role, User
from app.staff.gate_guard.models import GateInwardEntry
from app.staff.gate_guard.schemas import GateGuardVehicleEntryCreate
from app.staff.inward_workflow_router import (
    gate_guard_complete_entry,
    supervisor_inward_dashboard,
    supervisor_update_mandi,
)
from app.staff.supervisor.router import (
    router as sup_router,
    get_supervisor_dashboard,
)
from app.staff.weighbridge.models import WeighmentRecord
from app.staff.weighbridge.schemas import (
    SupervisorMandiUpdate,
    TareWeighmentCreate,
    WeighbridgeInwardRegisterCreate,
)
from app.staff.weighbridge.service import weighment_service


def run_tests():
    print("\n========================================================")
    print("  TESTING SUPERVISOR DASHBOARD API")
    print("========================================================\n")

    # 1. Verify route ordering before /{user_id}
    paths = [r.path for r in sup_router.routes]
    dash_idx = paths.index("/staff/supervisor/dashboard")
    uid_idx = paths.index("/staff/supervisor/{user_id}")
    assert dash_idx < uid_idx, "Supervisor dashboard route MUST be registered before /{user_id}"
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
    gg_user = User(
        id=11, username="gg1", full_name="Gate Guard", email="gg1@kongos.com",
        password_hash="x", role_id=role_gg.id, is_active=True,
    )
    sup_a = User(
        id=12, username="sup_a", full_name="demosupervisor Supervisor", email="demosupervisor@kongos.com",
        password_hash="x", role_id=role_sup.id, is_active=True,
    )
    sup_b = User(
        id=13, username="sup_b", full_name="Vikram Supervisor", email="vikram@kongos.com",
        password_hash="x", role_id=role_sup.id, is_active=True,
    )
    db.add_all([wb_user, gg_user, sup_a, sup_b])
    db.commit()

    today_dt = datetime.now(timezone.utc).replace(hour=10, minute=0, second=0, microsecond=0)
    today_date = today_dt.date()
    yesterday_dt = today_dt - timedelta(days=1)
    yesterday_date = yesterday_dt.date()

    # 2. Empty check
    empty = get_supervisor_dashboard(target_date=today_date, db=db, current_user=sup_a)
    assert empty.total_weighbridge_records == 0
    assert empty.total_gate_guard_entries == 0
    assert empty.total_mandi_updates == 0
    print("[PASS] Empty supervisor dashboard returns zero counts")

    # 3. Create 4 trucks via Weighbridge
    t1 = weighment_service.register_inward_truck(
        db,
        WeighbridgeInwardRegisterCreate(
            vehicle_number="UP32SP0001", driver_name="D1", material_type="Paddy",
            procurement_channel="Government", gross_weight=Decimal("25000.00"),
            arrival_date_time=yesterday_dt,
        ),
        wb_user.id,
    )
    t2 = weighment_service.register_inward_truck(
        db,
        WeighbridgeInwardRegisterCreate(
            vehicle_number="UP32SP0002", driver_name="D2", material_type="Paddy",
            procurement_channel="Government", gross_weight=Decimal("28000.00"),
            arrival_date_time=today_dt,
        ),
        wb_user.id,
    )
    t3 = weighment_service.register_inward_truck(
        db,
        WeighbridgeInwardRegisterCreate(
            vehicle_number="UP32SP0003", driver_name="D3", material_type="Wheat",
            procurement_channel="Private", gross_weight=Decimal("22000.00"),
            arrival_date_time=today_dt,
        ),
        wb_user.id,
    )
    t4 = weighment_service.register_inward_truck(
        db,
        WeighbridgeInwardRegisterCreate(
            vehicle_number="UP32SP0004", driver_name="D4", material_type="Paddy",
            procurement_channel="Government", gross_weight=Decimal("21000.00"),
            arrival_date_time=today_dt,
        ),
        wb_user.id,
    )
    # t4 stays WEIGHBRIDGE_REGISTERED (pending gate)

    # Gate Guard completes t1 (yesterday), t2 (today), t3 (today)
    gate_guard_complete_entry(GateGuardVehicleEntryCreate(vehicle_number=t1.vehicle_number), db, gg_user)
    e1 = db.query(GateInwardEntry).filter_by(gate_token=t1.gate_token).one()
    e1.gate_entry_date_time = yesterday_dt
    db.commit()

    gate_guard_complete_entry(GateGuardVehicleEntryCreate(vehicle_number=t2.vehicle_number), db, gg_user)
    gate_guard_complete_entry(GateGuardVehicleEntryCreate(vehicle_number=t3.vehicle_number), db, gg_user)
    # t3 stays GATE_ENTRY_COMPLETED (pending mandi update)

    # Supervisor updates Mandi on t1 (yesterday by sup_a, plus tare completed!) and t2 (today by sup_b)
    supervisor_update_mandi(t1.gate_token, SupervisorMandiUpdate(mandi_name="Karnal Mandi"), db, sup_a)
    e1 = db.query(GateInwardEntry).filter_by(gate_token=t1.gate_token).one()
    e1.mandi_updated_at = yesterday_dt
    db.commit()
    weighment_service.record_tare_weighment(
        db,
        TareWeighmentCreate(gate_token=t1.gate_token, tare_weight=Decimal("10000.00")),
        wb_user.id,
    )

    supervisor_update_mandi(t2.gate_token, SupervisorMandiUpdate(mandi_name="Sitapur Mandi"), db, sup_b)

    # 4. Cancelled & Soft-deleted records must be excluded
    e_del = GateInwardEntry(
        gate_token="GIN-DEL-001", vehicle_number="UP32DEL1", arrival_date_time=today_dt,
        gate_entry_date_time=today_dt, mandi_updated_at=today_dt, mandi_updated_by=sup_a.id,
        status="SUPERVISOR_UPDATED", is_deleted=True,
    )
    e_can = GateInwardEntry(
        gate_token="GIN-CAN-001", vehicle_number="UP32CAN1", arrival_date_time=today_dt,
        gate_entry_date_time=today_dt, mandi_updated_at=today_dt, mandi_updated_by=sup_a.id,
        status="CANCELLED", is_deleted=False,
    )
    db.add_all([e_del, e_can])
    db.flush()
    db.add(
        WeighmentRecord(
            inward_id=e_can.id, gate_token="GIN-CAN-001", vehicle_number="UP32CAN1",
            gross_weight=Decimal("15000.00"), gross_date_time=today_dt,
            gross_slip_number="WB-GR-CAN1", gross_operator_id=wb_user.id, status="CANCELLED",
        )
    )
    db.commit()

    # 5. Verify Supervisor A dashboard (Today)
    res_a = supervisor_inward_dashboard(target_date=today_date, db=db, current_user=sup_a)
    assert res_a.total_weighbridge_records == 4
    assert res_a.today_weighbridge_records == 3
    assert res_a.completed_weighbridge_records == 1
    assert res_a.pending_tare_weighbridge_records == 3

    assert res_a.total_gate_guard_entries == 3
    assert res_a.today_gate_guard_entries == 2
    assert res_a.pending_gate_verification_count == 1

    assert res_a.total_mandi_updates == 2
    assert res_a.today_mandi_updates == 1
    assert res_a.my_total_mandi_updates == 1
    assert res_a.my_today_mandi_updates == 0
    assert res_a.pending_mandi_update_count == 1
    print("[PASS] Supervisor A today dashboard counts verified!")

    # 6. Verify Supervisor B dashboard (Today & Yesterday)
    res_b_today = get_supervisor_dashboard(target_date=today_date, db=db, current_user=sup_b)
    assert res_b_today.my_total_mandi_updates == 1
    assert res_b_today.my_today_mandi_updates == 1

    res_a_yest = get_supervisor_dashboard(target_date=yesterday_date, db=db, current_user=sup_a)
    assert res_a_yest.today_weighbridge_records == 1
    assert res_a_yest.today_gate_guard_entries == 1
    assert res_a_yest.today_mandi_updates == 1
    assert res_a_yest.my_today_mandi_updates == 1
    print("[PASS] Historical date filter and Supervisor B personal counts verified!")

    db.close()
    print("\nALL SUPERVISOR DASHBOARD TESTS PASSED (100%)\n")


if __name__ == "__main__":
    run_tests()
