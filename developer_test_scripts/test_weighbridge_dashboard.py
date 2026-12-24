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
from app.staff.weighbridge.models import WeighmentRecord
from app.staff.weighbridge.router import router as wb_router, get_weighbridge_dashboard
from app.staff.weighbridge.service import weighment_service


def run_tests():
    print("\n========================================================")
    print("  TESTING WEIGHBRIDGE OPERATOR DASHBOARD API")
    print("========================================================\n")

    # 1. Verify FastAPI route registration & ordering (before /{user_id})
    paths = [r.path for r in wb_router.routes]
    dash_idx = paths.index("/staff/weighbridge/dashboard")
    uid_idx = paths.index("/staff/weighbridge/{user_id}")
    assert dash_idx < uid_idx, "Dashboard route MUST be registered before /{user_id} route"
    print(f"[PASS] Route ordering verified: dashboard at index {dash_idx} < {{user_id}} at {uid_idx}")

    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = TestingSession()

    # 2. Setup Roles & Users
    role_wb = Role(id=1, name="weighbridge", display_name="Weighbridge Incharge")
    role_sup = Role(id=2, name="supervisor", display_name="Supervisor")
    db.add_all([role_wb, role_sup])
    db.commit()

    op_a = User(
        id=10,
        username="wb_op_a",
        full_name="Mohd demoweighbridge (Weighbridge)",
        email="wb_a@kongos.com",
        password_hash="dummy",
        role_id=role_wb.id,
        is_active=True,
    )
    op_b = User(
        id=11,
        username="wb_op_b",
        full_name="Second Operator",
        email="wb_b@kongos.com",
        password_hash="dummy",
        role_id=role_wb.id,
        is_active=True,
    )
    db.add_all([op_a, op_b])
    db.commit()

    today_dt = datetime.now(timezone.utc).replace(hour=10, minute=0, second=0, microsecond=0)
    today_date = today_dt.date()
    yesterday_dt = today_dt - timedelta(days=1)
    yesterday_date = yesterday_dt.date()

    # 3. Empty DB check
    empty_res = weighment_service.get_dashboard_summary(db, current_user=op_a, target_date=today_date)
    assert empty_res.total_completed_weighments == 0
    assert empty_res.pending_gross_count == 0
    assert empty_res.total_net_weight_kg == Decimal("0.00")
    print("[PASS] Empty dashboard returns zero counts cleanly")

    # 4. Create realistic GateInwardEntry + WeighmentRecord scenarios
    def add_inward(idx: int, vnum: str, status: str, deleted: bool = False) -> GateInwardEntry:
        e = GateInwardEntry(
            id=idx,
            gate_token=f"GIN-TEST-{idx:04d}",
            arrival_date_time=today_dt,
            vehicle_number=vnum,
            status=status,
            is_deleted=deleted,
        )
        db.add(e)
        return e

    # Entry 1: Yesterday completed by op_a (Gross 25000, Tare 10000 => Net 15000 kg)
    add_inward(1, "UP32AA0001", "COMPLETED")
    db.add(
        WeighmentRecord(
            id=1,
            inward_id=1,
            gate_token="GIN-TEST-0001",
            vehicle_number="UP32AA0001",
            gross_weight=Decimal("25000.00"),
            gross_date_time=yesterday_dt,
            gross_slip_number="WB-GR-Y1",
            gross_operator_id=op_a.id,
            tare_weight=Decimal("10000.00"),
            tare_date_time=yesterday_dt + timedelta(hours=2),
            tare_slip_number="WB-TR-Y1",
            tare_operator_id=op_a.id,
            net_weight_kg=Decimal("15000.00"),
            status="COMPLETED",
        )
    )

    # Entry 2: Today completed by op_a (Gross 30000, Tare 10000 => Net 20000 kg, flagged discrepancy)
    add_inward(2, "UP32AA0002", "TARE_WEIGHED")
    db.add(
        WeighmentRecord(
            id=2,
            inward_id=2,
            gate_token="GIN-TEST-0002",
            vehicle_number="UP32AA0002",
            gross_weight=Decimal("30000.00"),
            gross_date_time=today_dt,
            gross_slip_number="WB-GR-T1",
            gross_operator_id=op_a.id,
            tare_weight=Decimal("10000.00"),
            tare_date_time=today_dt + timedelta(hours=1),
            tare_slip_number="WB-TR-T1",
            tare_operator_id=op_a.id,
            net_weight_kg=Decimal("20000.00"),
            has_discrepancy=True,
            discrepancy_status="FLAGGED",
            status="TARE_RECORDED",
        )
    )

    # Entry 3: Today completed by op_b (Gross 22000, Tare 9000 => Net 13000 kg; net_weight_kg intentionally None to test fallback)
    add_inward(3, "UP32AA0003", "WEIGHMENT_TARE_DONE")
    db.add(
        WeighmentRecord(
            id=3,
            inward_id=3,
            gate_token="GIN-TEST-0003",
            vehicle_number="UP32AA0003",
            gross_weight=Decimal("22000.00"),
            gross_date_time=today_dt,
            gross_slip_number="WB-GR-T2",
            gross_operator_id=op_b.id,
            tare_weight=Decimal("9000.00"),
            tare_date_time=today_dt + timedelta(hours=1),
            tare_slip_number="WB-TR-T2",
            tare_operator_id=op_b.id,
            net_weight_kg=None,
            status="TARE_RECORDED",
        )
    )

    # Entry 4: Today Gross only (Pending Tare) by op_a
    add_inward(4, "UP32AA0004", "WEIGHMENT_GROSS_DONE")
    db.add(
        WeighmentRecord(
            id=4,
            inward_id=4,
            gate_token="GIN-TEST-0004",
            vehicle_number="UP32AA0004",
            gross_weight=Decimal("24000.00"),
            gross_date_time=today_dt,
            gross_slip_number="WB-GR-T3",
            gross_operator_id=op_a.id,
            status="GROSS_RECORDED",
        )
    )

    # Entry 5: Pending Gross (REGISTERED at gate)
    add_inward(5, "UP32AA0005", "REGISTERED")

    # Entry 6: Cancelled WeighmentRecord (should not count as completed/gross)
    add_inward(6, "UP32AA0006", "CANCELLED")
    db.add(
        WeighmentRecord(
            id=6,
            inward_id=6,
            gate_token="GIN-TEST-0006",
            vehicle_number="UP32AA0006",
            gross_weight=Decimal("18000.00"),
            gross_date_time=today_dt,
            gross_slip_number="WB-GR-C1",
            gross_operator_id=op_a.id,
            tare_weight=Decimal("8000.00"),
            tare_date_time=today_dt,
            tare_slip_number="WB-TR-C1",
            tare_operator_id=op_a.id,
            net_weight_kg=Decimal("10000.00"),
            status="CANCELLED",
        )
    )

    # Entry 7: Soft-deleted WeighmentRecord (excluded from everything)
    add_inward(7, "UP32AA0007", "COMPLETED", deleted=True)
    db.add(
        WeighmentRecord(
            id=7,
            inward_id=7,
            gate_token="GIN-TEST-0007",
            vehicle_number="UP32AA0007",
            gross_weight=Decimal("19000.00"),
            gross_date_time=today_dt,
            gross_slip_number="WB-GR-D1",
            gross_operator_id=op_a.id,
            tare_weight=Decimal("9000.00"),
            tare_date_time=today_dt,
            tare_slip_number="WB-TR-D1",
            tare_operator_id=op_a.id,
            net_weight_kg=Decimal("10000.00"),
            status="COMPLETED",
            is_deleted=True,
        )
    )

    db.commit()

    # 5. Call router function directly as Operator A for today_date
    res_a = get_weighbridge_dashboard(target_date=today_date, db=db, current_user=op_a)
    assert res_a.operator_id == op_a.id
    assert res_a.role == "weighbridge"

    # Overall counts: entries 1, 2, 3 completed; entries 1, 2, 3, 4 gross
    assert res_a.total_completed_weighments == 3, f"Expected 3, got {res_a.total_completed_weighments}"
    assert res_a.total_gross_weighments == 4, f"Expected 4, got {res_a.total_gross_weighments}"
    assert res_a.total_tare_weighments == 3

    # Today counts: entries 2, 3 completed; entries 2, 3, 4 gross
    assert res_a.today_completed_weighments == 2, f"Expected 2, got {res_a.today_completed_weighments}"
    assert res_a.today_gross_weighments == 3, f"Expected 3, got {res_a.today_gross_weighments}"
    assert res_a.today_tare_weighments == 2

    # Operator A personal counts: completed = entries 1 & 2 (2 overall, 1 today); gross = entries 1, 2, 4 (3 overall, 2 today)
    assert res_a.my_completed_weighments == 2, f"Expected 2, got {res_a.my_completed_weighments}"
    assert res_a.my_gross_weighments == 3, f"Expected 3, got {res_a.my_gross_weighments}"
    assert res_a.my_today_completed_weighments == 1, f"Expected 1, got {res_a.my_today_completed_weighments}"
    assert res_a.my_today_gross_weighments == 2, f"Expected 2, got {res_a.my_today_gross_weighments}"

    # Queues & Flags
    assert res_a.pending_gross_count == 1
    assert res_a.pending_tare_count == 1
    assert res_a.discrepancy_flagged_count == 1
    assert res_a.cancelled_count == 1

    # Net weights: total = 15000 + 20000 + 13000 = 48000 kg; today = 20000 + 13000 = 33000 kg
    assert res_a.total_net_weight_kg == Decimal("48000.00"), f"Expected 48000.00, got {res_a.total_net_weight_kg}"
    assert res_a.total_net_weight_quintals == Decimal("480.00")
    assert res_a.total_net_weight_mt == Decimal("48.000")
    assert res_a.today_net_weight_kg == Decimal("33000.00"), f"Expected 33000.00, got {res_a.today_net_weight_kg}"
    assert res_a.today_net_weight_quintals == Decimal("330.00")
    assert res_a.today_net_weight_mt == Decimal("33.000")
    print("[PASS] Operator A today dashboard counts & weights verified!")

    # 6. Check yesterday date filter
    res_yest = get_weighbridge_dashboard(target_date=yesterday_date, db=db, current_user=op_a)
    assert res_yest.today_completed_weighments == 1
    assert res_yest.today_gross_weighments == 1
    assert res_yest.today_net_weight_kg == Decimal("15000.00")
    assert res_yest.total_completed_weighments == 3
    print("[PASS] Historical date filter verified!")

    # 7. Check Operator B personal counts
    res_b = get_weighbridge_dashboard(target_date=today_date, db=db, current_user=op_b)
    assert res_b.my_completed_weighments == 1
    assert res_b.my_gross_weighments == 1
    assert res_b.my_today_completed_weighments == 1
    assert res_b.total_completed_weighments == 3
    print("[PASS] Operator B personal vs overall counts verified!")

    print("\nALL WEIGHBRIDGE DASHBOARD TESTS PASSED (100%)\n")


if __name__ == "__main__":
    run_tests()
