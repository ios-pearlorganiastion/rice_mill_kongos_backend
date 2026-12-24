import os
import sys
from datetime import datetime, timezone
from decimal import Decimal

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base
import app.core.all_models  # noqa: F401
from app.auth.models import Role, User
from app.staff.gate_guard.models import GateInwardEntry
from app.staff.inward.router import (
    router as inward_router,
    list_all_inward_tokens_and_vehicles,
    list_godown_unloading_tokens_and_vehicles,
)
from app.staff.inward.schemas import GodownUnloadingCreate
from app.staff.inward.service import inward_service


def run_tests():
    print("\n========================================================")
    print("  TESTING INWARD & GODOWN UNLOADING TOKENS DROPDOWN API")
    print("========================================================\n")

    paths = [r.path for r in inward_router.routes]
    assert "/inward/tokens" in paths
    assert "/inward/godown-unloading/tokens" in paths
    print("[PASS] Both /inward/tokens and /inward/godown-unloading/tokens routes registered cleanly")

    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = TestingSession()

    role_sup = Role(id=1, name="supervisor", display_name="Supervisor")
    db.add(role_sup)
    db.commit()

    sup_user = User(
        id=1, username="sup", full_name="demosupervisor (Supervisor)", email="demosupervisor@kongos.com",
        password_hash="x", role_id=role_sup.id, is_active=True,
    )
    db.add(sup_user)
    db.commit()

    now = datetime.now(timezone.utc)
    e1 = GateInwardEntry(
        gate_token="GIN-20261201-0001", vehicle_number="UP32AB1234",
        driver_name="Ramesh", material_type="Paddy", procurement_channel="Government",
        mandi_name="Sitapur Mandi", status="SUPERVISOR_UPDATED", arrival_date_time=now,
    )
    e2 = GateInwardEntry(
        gate_token="GIN-20261201-0002", vehicle_number="HR45UUUU",
        driver_name="Ravi", material_type="Wheat", procurement_channel="Private",
        status="WEIGHBRIDGE_REGISTERED", arrival_date_time=now,
    )
    e_can = GateInwardEntry(
        gate_token="GIN-20261201-0003", vehicle_number="DL01CC9999",
        driver_name="Cancelled", material_type="Paddy", procurement_channel="Government",
        status="CANCELLED", arrival_date_time=now,
    )
    e_del = GateInwardEntry(
        gate_token="GIN-20261201-0004", vehicle_number="UK07DD1111",
        driver_name="Deleted", material_type="Paddy", procurement_channel="Government",
        status="WEIGHBRIDGE_REGISTERED", arrival_date_time=now, is_deleted=True,
    )
    db.add_all([e1, e2, e_can, e_del])
    db.commit()

    # Record godown unloading for e1
    inward_service.record_godown_unloading(
        db,
        e1.gate_token,
        GodownUnloadingCreate(high_let_bags=80, low_let_bags=20, godown_number="Godown-1"),
        sup_user.id,
    )

    # 1. Default list: returns active non-cancelled, non-deleted tokens (e2 + e1)
    all_res = list_all_inward_tokens_and_vehicles(
        search=None, status_filter=None, pending_unloading_only=False, include_cancelled=False,
        skip=0, limit=100, db=db, current_user=sup_user,
    )
    assert all_res.total == 2, f"Expected 2, got {all_res.total}"
    assert all_res.items[0].gate_token == "GIN-20261201-0002"
    assert all_res.items[0].vehicle_number == "HR45UUUU"
    assert all_res.items[0].label == "GIN-20261201-0002 — HR45UUUU"
    assert all_res.items[0].is_godown_unloaded is False
    assert all_res.items[1].gate_token == "GIN-20261201-0001"
    assert all_res.items[1].is_godown_unloaded is True
    print("[PASS] Default /inward/tokens returns all active gate_tokens & vehicle_numbers with unloading flag")

    # 2. Godown unloading alias with pending_unloading_only=True
    pending_res = list_godown_unloading_tokens_and_vehicles(
        search=None, status_filter=None, pending_unloading_only=True, include_cancelled=False,
        skip=0, limit=100, db=db, current_user=sup_user,
    )
    assert pending_res.total == 1
    assert pending_res.items[0].gate_token == "GIN-20261201-0002"
    print("[PASS] /inward/godown-unloading/tokens?pending_unloading_only=true filters cleanly")

    # 3. Search by vehicle number
    search_res = list_all_inward_tokens_and_vehicles(
        search="UP32", status_filter=None, pending_unloading_only=False, include_cancelled=False,
        skip=0, limit=100, db=db, current_user=sup_user,
    )
    assert search_res.total == 1
    assert search_res.items[0].vehicle_number == "UP32AB1234"
    print("[PASS] Search by vehicle_number works cleanly")

    db.close()
    print("\nALL INWARD TOKEN & VEHICLE DROPDOWN TESTS PASSED (100%)\n")


if __name__ == "__main__":
    run_tests()
