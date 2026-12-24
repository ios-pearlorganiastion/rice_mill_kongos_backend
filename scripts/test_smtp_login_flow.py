"""
test_smtp_login_flow.py
Verifies the new 2-Step Email + Password Login with Brevo SMTP OTP dispatch:
1. POST /auth/login (Email + Password -> Generates 6-digit random OTP and dispatches email)
2. POST /auth/verify-otp (Email + 6-digit OTP -> Generates JWT Bearer Token)
3. Wrong password rejection
4. Wrong OTP rejection
5. Inactive user rejection
6. Mobile OTP backward compatibility
"""

import sys
import os
from unittest.mock import patch

# Ensure project root in sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

os.environ["TESTING"] = "1"
os.environ["DATABASE_URL"] = "sqlite:///:memory:"

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base
from app.core import all_models
from app.auth.models import Role, User
from app.core.security import hash_password
from app.staff.supervisor.models import SupervisorProfile
from app.staff.hr.models import HRProfile
from app.auth import service as auth_service
from app.auth.schemas import EmailLoginRequest, VerifyOtpRequest
from app.auth.router import login as login_route, verify_otp as verify_otp_route

def test_smtp_login():
    print("=== TESTING 2-STEP EMAIL + PASSWORD SMTP OTP LOGIN FLOW ===")
    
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
        role_supervisor = Role(name="supervisor", display_name="Supervisor")
        role_hr = Role(name="hr", display_name="HR")
        db.add(role_supervisor)
        db.add(role_hr)
        db.flush()

        # 2. Seed a test Supervisor user
        raw_pw = "SuperSecret@123"
        hashed = hash_password(raw_pw)
        sp_user = User(
            username="sp_vikram",
            full_name="Vikram Rathore",
            email="vikram.supervisor@kongosrice.com",
            mobile="9876543220",
            password_hash=hashed,
            role_id=role_supervisor.id,
            otp="000000",
            is_active=True,
        )
        db.add(sp_user)
        db.flush()

        sp_prof = SupervisorProfile(
            user_id=sp_user.id,
            mobile="9876543220",
            address="Mandi Yard Area, Karnal",
            otp="000000",
            created_by=sp_user.id,
        )
        db.add(sp_prof)
        db.commit()
        print(f"[OK] Test Supervisor created: ID={sp_user.id}, Email={sp_user.email}")

        # =========================================================================
        # TEST 1: Step 1 - POST /auth/login (Email + Password -> 6-digit random OTP)
        # =========================================================================
        print("\n--- Test 1: Step 1 POST /auth/login (Email + Password) ---")
        with patch("app.core.email.send_otp_email") as mock_send_email:
            mock_send_email.return_value = True

            req = EmailLoginRequest(
                email="vikram.supervisor@kongosrice.com",
                password=raw_pw,
                role="supervisor",
            )
            res = login_route(req, db=db)
            
            assert "successfully sent" in res.detail
            assert res.email == "vikram.supervisor@kongosrice.com"
            assert res.role == "supervisor"
            print(f"[PASSED] Login response: {res.detail}")

            # Verify OTP in database is a 6-digit random number
            db.refresh(sp_user)
            sent_otp = sp_user.otp
            assert len(sent_otp) == 6
            assert sent_otp.isdigit()
            assert sent_otp != "000000"
            print(f"[PASSED] Generated 6-digit Random OTP saved in DB: {sent_otp}")

            # Verify send_otp_email was invoked with correct arguments
            mock_send_email.assert_called_once_with(
                to_email="vikram.supervisor@kongosrice.com",
                recipient_name="Vikram Rathore",
                otp=sent_otp,
            )
            print(f"[PASSED] Brevo SMTP mailer invoked for: {sp_user.email}")

        # =========================================================================
        # TEST 2: Step 2 - POST /auth/verify-otp (Email + 6-digit OTP -> JWT Token)
        # =========================================================================
        print("\n--- Test 2: Step 2 POST /auth/verify-otp (Email + OTP) ---")
        verify_req = VerifyOtpRequest(
            email="vikram.supervisor@kongosrice.com",
            otp=sent_otp,
        )
        token_res = verify_otp_route(verify_req, db=db)
        assert token_res.access_token is not None
        assert token_res.role == "supervisor"
        assert token_res.user.full_name == "Vikram Rathore"
        assert token_res.profile.address == "Mandi Yard Area, Karnal"
        print(f"[PASSED] Token issued successfully: role='{token_res.role}', token_type='{token_res.token_type}'")

        # =========================================================================
        # TEST 3: Wrong Password Rejection (401 Unauthorized)
        # =========================================================================
        print("\n--- Test 3: Wrong Password Rejection ---")
        from fastapi import HTTPException
        bad_pw_req = EmailLoginRequest(
            email="vikram.supervisor@kongosrice.com",
            password="WrongPassword999!",
        )
        try:
            login_route(bad_pw_req, db=db)
            assert False, "Wrong password was NOT rejected!"
        except HTTPException as he:
            assert he.status_code == 401
            print(f"[PASSED] Wrong password correctly rejected with 401: {he.detail}")

        # =========================================================================
        # TEST 4: Wrong OTP Rejection (401 Unauthorized)
        # =========================================================================
        print("\n--- Test 4: Wrong OTP Rejection ---")
        bad_otp_req = VerifyOtpRequest(
            email="vikram.supervisor@kongosrice.com",
            otp="999999",
        )
        try:
            verify_otp_route(bad_otp_req, db=db)
            assert False, "Wrong OTP was NOT rejected!"
        except HTTPException as he:
            assert he.status_code == 401
            print(f"[PASSED] Wrong OTP correctly rejected with 401: {he.detail}")

        # =========================================================================
        # TEST 5: Inactive Account Rejection (400 Bad Request)
        # =========================================================================
        print("\n--- Test 5: Inactive Account Kill-Switch Rejection ---")
        sp_user.is_active = False
        db.commit()

        try:
            login_route(req, db=db)
            assert False, "Inactive user was able to request OTP!"
        except HTTPException as he:
            assert he.status_code == 400
            print(f"[PASSED] Inactive user login correctly rejected with 400: {he.detail}")

        # Reactivate user
        sp_user.is_active = True
        db.commit()

        # =========================================================================
        # TEST 6: Mobile OTP Backward Compatibility
        # =========================================================================
        print("\n--- Test 6: Mobile OTP Backward Compatibility ---")
        mob_verify_req = VerifyOtpRequest(
            mobile="9876543220",
            otp="123456",  # Dev/fallback OTP
        )
        mob_res = verify_otp_route(mob_verify_req, db=db)
        assert mob_res.access_token is not None
        assert mob_res.user.mobile == "9876543220"
        print(f"[PASSED] Mobile OTP verification still works seamlessly!")

        print("\n=== ALL 2-STEP SMTP OTP LOGIN TESTS PASSED (100%)! ===")

    finally:
        db.close()

if __name__ == "__main__":
    test_smtp_login()
