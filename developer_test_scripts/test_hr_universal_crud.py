"""
test_hr_universal_crud.py
Verifies Universal Staff Management by HR:
1. Get Staff by ID for any role (GET /staff/hr/{user_id})
2. Update Staff for any role (PATCH /staff/hr/{user_id})
3. Status Toggle for any role (PATCH /staff/hr/status/{user_id})
4. Delete Staff for any role (DELETE /staff/hr/{user_id})
5. Blocked login after deletion
"""

import sys
import os

# Add project root to sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

# Set testing environment variables
os.environ["TESTING"] = "1"
os.environ["DATABASE_URL"] = "sqlite:///:memory:"

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base
from app.core import all_models
from app.auth.models import Role, User
from app.auth import service as auth_service
from app.staff.supervisor.models import SupervisorProfile
from app.staff.gate_guard.models import GateGuardProfile
from app.staff.weighbridge.models import WeighbridgeProfile
from app.staff.hr.models import HRProfile
from app.staff.hr.service import hr_management_service
from app.staff.hr.schemas import StaffHireCreate, StaffUpdateJson

def test_universal_crud():
    print("=== TESTING UNIVERSAL HR STAFF CRUD (GET, UPDATE, DELETE) ===")
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    db = TestingSessionLocal()
    try:
        # 1. Seed Roles
        roles_list = [
            ("owner", "Owner"),
            ("admin", "Admin"),
            ("hr", "HR"),
            ("supervisor", "Supervisor"),
            ("weighbridge", "Weighbridge Incharge"),
            ("gate_guard", "Gate Guard"),
            ("checker", "Quality Checker"),
            ("godown_incharge", "Godown Incharge"),
            ("accounts", "Accounts Staff"),
            ("packaging", "Packaging Incharge"),
            ("sales_dispatch_incharge", "Sales Dispatch Incharge"),
        ]
        role_map = {}
        for r_name, r_disp in roles_list:
            r = Role(name=r_name, display_name=r_disp)
            db.add(r)
            db.flush()
            role_map[r_name] = r

        # 2. Seed HR User & Profile
        hr_user = User(
            username="hr_pooja",
            full_name="Pooja Malhotra (HR)",
            mobile="9876543219",
            email="hr@kongosrice.com",
            password_hash="test_hashed_password",
            role_id=role_map["hr"].id,
            otp="123456",
            is_active=True,
        )
        db.add(hr_user)
        db.flush()
        hr_prof = HRProfile(
            user_id=hr_user.id,
            mobile="9876543219",
            address="Admin Block",
            otp="123456",
            created_by=hr_user.id,
        )
        db.add(hr_prof)
        db.commit()
        print(f"[OK] HR User created: ID={hr_user.id}")

        # 3. Hire a Supervisor
        sp_hire = StaffHireCreate(
            role="supervisor",
            name="Vikram Rathore",
            mobile="9876543220",
            address="Karnal Mandi Yard",
            email="vikram@example.com",
        )
        sp_out = hr_management_service.hire_staff(db, sp_hire, profile_pic=None, created_by=hr_user.id)
        print(f"[OK] Hired Supervisor: ID={sp_out.id}, Name={sp_out.name}")

        # 4. Hire a Gate Guard
        gg_hire = StaffHireCreate(
            role="gate_guard",
            name="Bahadur Singh",
            mobile="9876543212",
            address="Main Gate Quarter",
            email="bahadur@example.com",
        )
        gg_out = hr_management_service.hire_staff(db, gg_hire, profile_pic=None, created_by=hr_user.id)
        print(f"[OK] Hired Gate Guard: ID={gg_out.id}, Name={gg_out.name}")

        # =========================================================================
        # TEST 1: Universal Get Staff by ID (GET /staff/hr/{user_id})
        # =========================================================================
        print("\n--- Test 1: Get Staff by ID across roles ---")
        sp_detail = hr_management_service.get_staff(db, sp_out.id)
        assert sp_detail.user_id == sp_out.id
        assert sp_detail.name == "Vikram Rathore"
        assert sp_detail.role == "supervisor"
        assert sp_detail.role_display == "Supervisor"
        assert sp_detail.address == "Karnal Mandi Yard"
        print(f"[PASSED] Get Supervisor by ID: {sp_detail.name} ({sp_detail.role_display}) - Address: {sp_detail.address}")

        gg_detail = hr_management_service.get_staff(db, gg_out.id)
        assert gg_detail.user_id == gg_out.id
        assert gg_detail.name == "Bahadur Singh"
        assert gg_detail.role == "gate_guard"
        print(f"[PASSED] Get Gate Guard by ID: {gg_detail.name} ({gg_detail.role_display}) - Address: {gg_detail.address}")

        # =========================================================================
        # TEST 2: Universal Update Staff (PATCH /staff/hr/{user_id})
        # =========================================================================
        print("\n--- Test 2: Update Staff details across roles ---")
        sp_updated = hr_management_service.update_staff(
            db,
            user_id=sp_out.id,
            current_user=hr_user,
            name="Vikram Singh Rathore",
            address="Sector 12, Karnal, Haryana",
            mobile="9876543299",
        )
        assert sp_updated.name == "Vikram Singh Rathore"
        assert sp_updated.address == "Sector 12, Karnal, Haryana"
        assert sp_updated.mobile == "9876543299"
        print(f"[PASSED] Updated Supervisor: Name='{sp_updated.name}', New Mobile='{sp_updated.mobile}', Address='{sp_updated.address}'")

        # Verify database reflection
        sp_recheck = hr_management_service.get_staff(db, sp_out.id)
        assert sp_recheck.name == "Vikram Singh Rathore"
        assert sp_recheck.mobile == "9876543299"

        # Update Gate Guard
        gg_updated = hr_management_service.update_staff(
            db,
            user_id=gg_out.id,
            current_user=hr_user,
            name="Bahadur Singh Shekhawat",
            address="Gate Post 1",
        )
        assert gg_updated.name == "Bahadur Singh Shekhawat"
        assert gg_updated.address == "Gate Post 1"
        print(f"[PASSED] Updated Gate Guard: Name='{gg_updated.name}', Address='{gg_updated.address}'")

        # =========================================================================
        # TEST 3: Security Kill-Switch (PATCH /staff/hr/status/{user_id})
        # =========================================================================
        print("\n--- Test 3: Universal Status Toggle ---")
        status_res = hr_management_service.set_staff_status(db, sp_out.id, is_active=False, updated_by=hr_user.id)
        assert status_res.is_active is False
        print(f"[PASSED] Deactivated Supervisor: {status_res.detail}")

        # =========================================================================
        # TEST 4: Universal Delete Staff (DELETE /staff/hr/{user_id})
        # =========================================================================
        print("\n--- Test 4: Delete Staff across roles ---")
        del_res = hr_management_service.delete_staff(db, gg_out.id, current_user=hr_user)
        print(f"[PASSED] Delete Gate Guard result: {del_res['detail']}")

        # Verify Gate Guard is not found via get_staff
        try:
            hr_management_service.get_staff(db, gg_out.id)
            assert False, "Deleted staff was still returned by get_staff!"
        except LookupError as lk_err:
            print(f"[PASSED] Deleted staff correctly not found: {lk_err}")

        # Verify Gate Guard is excluded from master list
        all_items, total = hr_management_service.list_all_staff(db)
        assert total == 2  # 1 HR + 1 Supervisor (Gate Guard deleted)
        assert all(item.user_id != gg_out.id for item in all_items)
        print(f"[PASSED] Deleted staff excluded from master staff directory (Total active: {total})")

        # Verify Deleted staff OTP login is blocked
        try:
            auth_service.authenticate_otp(db, mobile="9876543212", otp="123456", expected_role="gate_guard")
            assert False, "Deleted staff was able to login!"
        except LookupError as del_auth_err:
            print(f"[PASSED] Deleted staff OTP login correctly rejected: {del_auth_err}")

        print("\n=== ALL UNIVERSAL HR CRUD TESTS PASSED SUCCESSFULLY! ===")

    finally:
        db.close()

if __name__ == "__main__":
    test_universal_crud()
