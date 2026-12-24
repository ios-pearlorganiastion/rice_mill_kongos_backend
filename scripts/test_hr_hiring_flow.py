import os
import sys
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# Ensure project root in sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.core.database import Base
from app.auth.models import Role, User
from app.auth import service as auth_service
from app.staff.hr.schemas import StaffHireCreate
from app.staff.hr.service import hr_management_service
from app.staff.supervisor.models import SupervisorProfile
from app.staff.weighbridge.models import WeighbridgeProfile
from app.staff.gate_guard.models import GateGuardProfile

def test_hr_hiring():
    print("=== STARTING HR HIRING & STAFF LIFECYCLE TESTS ===")
    
    # 1. Setup in-memory SQLite database
    engine = create_engine("sqlite:///:memory:", echo=False)
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = TestingSession()

    try:
        # 2. Seed all required roles
        roles_data = [
            ("owner", "Owner / Super Admin"),
            ("admin", "Admin"),
            ("hr", "HR"),
            ("weighbridge", "Weighbridge Incharge"),
            ("gate_guard", "Gate Guard"),
            ("supervisor", "Supervisor"),
            ("godown_incharge", "Godown Incharge"),
            ("checker", "Quality Checker"),
            ("accounts", "Accounts"),
            ("packaging", "Packaging"),
            ("sales_dispatch_incharge", "Sales Dispatch Incharge"),
        ]
        role_objs = {}
        for r_name, r_disp in roles_data:
            r = Role(name=r_name, display_name=r_disp)
            db.add(r)
            role_objs[r_name] = r
        db.commit()

        # Create HR User
        hr_user = User(
            full_name="Pooja Malhotra (HR)",
            username="hr_pooja",
            mobile="9876543219",
            email="hr@example.com",
            password_hash="hash",
            is_active=True,
            role_id=role_objs["hr"].id
        )
        db.add(hr_user)
        db.commit()
        db.refresh(hr_user)
        print(f"[OK] HR User created: ID={hr_user.id}, Role={hr_user.role.name}")

        # =========================================================================
        # TEST 1: HR Hires Weighbridge Operator
        # =========================================================================
        print("\n--- Testing 1: HR Hires Weighbridge Operator ---")
        hire_wb = StaffHireCreate(
            role="weighbridge",
            name="Virender Sharma",
            mobile="9876543213",
            address="House 12, GT Road, Karnal",
            email="virender.wb@example.com",
            password="Password@123",
        )
        wb_out = hr_management_service.hire_staff(db, hire_wb, profile_pic=None, created_by=hr_user.id)
        assert wb_out.role == "weighbridge"
        assert wb_out.name == "Virender Sharma"
        assert wb_out.mobile == "9876543213"
        print(f"[PASSED] Hired Weighbridge Operator -> User ID: {wb_out.id}, Role: {wb_out.role}")

        # =========================================================================
        # TEST 2: HR Hires Supervisor (New Role Profile Test)
        # =========================================================================
        print("\n--- Testing 2: HR Hires Supervisor ---")
        hire_sp = StaffHireCreate(
            role="supervisor",
            name="Vikram Rathore",
            mobile="9876543220",
            address="Mandi Yard Area, Karnal",
            email="vikram.sp@example.com",
            password="Password@123",
        )
        sp_out = hr_management_service.hire_staff(db, hire_sp, profile_pic=None, created_by=hr_user.id)
        assert sp_out.role == "supervisor"
        assert sp_out.name == "Vikram Rathore"
        assert sp_out.mobile == "9876543220"

        # Verify SupervisorProfile row created
        sp_profile = db.query(SupervisorProfile).filter(SupervisorProfile.user_id == sp_out.id).first()
        assert sp_profile is not None
        assert sp_profile.address == "Mandi Yard Area, Karnal"
        print(f"[PASSED] Hired Supervisor with SupervisorProfile -> User ID: {sp_out.id}, Role: {sp_out.role}")

        # =========================================================================
        # TEST 3: HR Hires Gate Guard
        # =========================================================================
        print("\n--- Testing 3: HR Hires Gate Guard ---")
        hire_gg = StaffHireCreate(
            role="gate_guard",
            name="Bahadur Singh",
            mobile="9876543212",
            address="Village Taraori, Karnal",
            email="bahadur.gg@example.com",
        )
        gg_out = hr_management_service.hire_staff(db, hire_gg, profile_pic=None, created_by=hr_user.id)
        assert gg_out.role == "gate_guard"
        print(f"[PASSED] Hired Gate Guard -> User ID: {gg_out.id}, Role: {gg_out.role}")

        # =========================================================================
        # TEST 4: Duplicate Mobile Prevention
        # =========================================================================
        print("\n--- Testing 4: Duplicate Mobile Block ---")
        try:
            hr_management_service.hire_staff(db, hire_wb, profile_pic=None, created_by=hr_user.id)
            assert False, "Duplicate mobile was NOT blocked!"
        except ValueError as dup_err:
            print(f"[PASSED] Duplicate mobile correctly blocked: {dup_err}")

        # =========================================================================
        # TEST 5: Hired Staff OTP Login & Profile Resolution
        # =========================================================================
        print("\n--- Testing 5: Unified OTP Login for Newly Hired Staff ---")
        # Authenticate Supervisor
        user_auth, prof_auth = auth_service.authenticate_otp(db, mobile="9876543220", otp="123456", expected_role="supervisor")
        assert user_auth.id == sp_out.id
        assert user_auth.role.name == "supervisor"
        assert prof_auth is not None
        assert prof_auth.address == "Mandi Yard Area, Karnal"
        print(f"[PASSED] Supervisor authenticated via OTP -> Role: {user_auth.role.name}")

        # Authenticate Weighbridge
        wb_auth, wb_prof = auth_service.authenticate_otp(db, mobile="9876543213", otp="123456", expected_role="weighbridge")
        assert wb_auth.role.name == "weighbridge"
        print(f"[PASSED] Weighbridge authenticated via OTP -> Role: {wb_auth.role.name}")

        # =========================================================================
        # TEST 6: HR Master List & Search/Filter
        # =========================================================================
        print("\n--- Testing 6: HR Master Employee List ---")
        items, total = hr_management_service.list_all_staff(db, limit=50)
        # 1 HR + 3 hired = 4 users
        assert total == 4, f"Expected 4 employees, got {total}"
        print(f"[PASSED] Total staff returned in master list: {total}")

        # Filter by role
        wb_items, wb_count = hr_management_service.list_all_staff(db, role_filter="weighbridge")
        assert wb_count == 1
        assert wb_items[0].full_name == "Virender Sharma"
        print(f"[PASSED] Filter by role='weighbridge' returned {wb_count} item: {wb_items[0].full_name}")

        # Search by name
        search_items, search_count = hr_management_service.list_all_staff(db, search="Vikram")
        assert search_count == 1
        assert search_items[0].role == "supervisor"
        print(f"[PASSED] Search by name='Vikram' returned: {search_items[0].full_name} ({search_items[0].role})")

        # =========================================================================
        # TEST 7: Universal Single Status Toggle (Deactivate & Reactivate across roles)
        # =========================================================================
        print("\n--- Testing 7: Universal Single Status Toggle (/staff/hr/status/{user_id}) ---")
        
        # 7.1 Deactivate Supervisor using the universal single API
        sp_deact = hr_management_service.set_staff_status(db, sp_out.id, is_active=False, updated_by=hr_user.id)
        assert sp_deact.is_active is False
        assert sp_deact.role == "supervisor"
        print(f"[PASSED] Universal API deactivated Supervisor: {sp_deact.name} -> {sp_deact.detail}")

        # Verify supervisor login is blocked
        try:
            auth_service.authenticate_otp(db, mobile="9876543220", otp="123456", expected_role="supervisor")
            assert False, "Deactivated supervisor was able to login!"
        except ValueError as deact_err:
            print(f"[PASSED] Deactivated supervisor login correctly blocked: {deact_err}")

        # 7.2 Deactivate Gate Guard using the EXACT SAME universal single API
        gg_deact = hr_management_service.set_staff_status(db, gg_out.id, is_active=False, updated_by=hr_user.id)
        assert gg_deact.is_active is False
        assert gg_deact.role == "gate_guard"
        print(f"[PASSED] Universal API deactivated Gate Guard: {gg_deact.name} -> {gg_deact.detail}")

        # Verify gate guard login is blocked
        try:
            auth_service.authenticate_otp(db, mobile="9876543212", otp="123456", expected_role="gate_guard")
            assert False, "Deactivated gate guard was able to login!"
        except ValueError as deact_err:
            print(f"[PASSED] Deactivated gate guard login correctly blocked: {deact_err}")

        # 7.3 Reactivate Supervisor using the EXACT SAME universal single API
        sp_react = hr_management_service.set_staff_status(db, sp_out.id, is_active=True, updated_by=hr_user.id)
        assert sp_react.is_active is True
        print(f"[PASSED] Universal API reactivated Supervisor: {sp_react.name} -> {sp_react.detail}")

        # Verify supervisor can login again
        auth_user_sp, _ = auth_service.authenticate_otp(db, mobile="9876543220", otp="123456", expected_role="supervisor")
        assert auth_user_sp.is_active is True
        print(f"[PASSED] Reactivated supervisor login passed successfully!")

        # 7.4 Reactivate Gate Guard using the EXACT SAME universal single API
        gg_react = hr_management_service.set_staff_status(db, gg_out.id, is_active=True, updated_by=hr_user.id)
        assert gg_react.is_active is True
        print(f"[PASSED] Universal API reactivated Gate Guard: {gg_react.name} -> {gg_react.detail}")

        # Verify gate guard can login again
        auth_user_gg, _ = auth_service.authenticate_otp(db, mobile="9876543212", otp="123456", expected_role="gate_guard")
        assert auth_user_gg.is_active is True
        print(f"[PASSED] Reactivated gate guard login passed successfully!")

        print("\n=== ALL HR HIRING & UNIVERSAL STAFF STATUS TESTS PASSED! ===")

    finally:
        db.close()

if __name__ == "__main__":
    test_hr_hiring()
