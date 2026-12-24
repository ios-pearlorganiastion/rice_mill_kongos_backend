import os
import sys
from pathlib import Path

# Add project root directory to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.auth.models import Role, User
from app.core.database import SessionLocal
from app.core.security import hash_password
from app.staff.accounts.models import AccountsProfile
from app.staff.checker.models import CheckerProfile
from app.staff.gate_guard.models import GateGuardProfile
from app.staff.godown_incharge.models import GodownInchargeProfile
from app.staff.hr.models import HRProfile
from app.staff.packaging.models import PackagingProfile
from app.staff.sales_dispatch_incharge.models import SalesDispatchInchargeProfile
from app.staff.supervisor.models import SupervisorProfile
from app.staff.weighbridge.models import WeighbridgeProfile

SEEDED_STAFF = [
    {
        "role": "owner",
        "display_name": "Owner / Super Admin",
        "username": "owner",
        "full_name": "Owner Admin",
        "password": "Owner@123",
        "mobile": "9876543210",
        "email": "owner@kongosrice.com",
        "profile_model": None,
    },
    {
        "role": "admin",
        "display_name": "Admin",
        "username": "admin",
        "full_name": "General Admin",
        "password": "Admin@123",
        "mobile": "9876543211",
        "email": "admin@kongosrice.com",
        "profile_model": None,
    },
    {
        "role": "gate_guard",
        "display_name": "Gate Guard",
        "username": "gate_guard",
        "full_name": "Bahadur Singh (Gate Guard)",
        "password": "Gate@123",
        "mobile": "9876543212",
        "email": "gate@kongosrice.com",
        "profile_model": GateGuardProfile,
    },
    {
        "role": "weighbridge",
        "display_name": "Weighbridge Incharge",
        "username": "weighbridge",
        "full_name": "Virender Sharma (Weighbridge)",
        "password": "Weigh@123",
        "mobile": "9876543213",
        "email": "weighbridge@kongosrice.com",
        "profile_model": WeighbridgeProfile,
    },
    {
        "role": "checker",
        "display_name": "Superior / Checker",
        "username": "checker",
        "full_name": "Sunil Verma (Quality Checker)",
        "password": "Check@123",
        "mobile": "9876543214",
        "email": "checker@kongosrice.com",
        "profile_model": CheckerProfile,
    },
    {
        "role": "godown_incharge",
        "display_name": "Godown Incharge",
        "username": "godown_incharge",
        "full_name": "Rajesh Kumar (Godown Incharge)",
        "password": "Godown@123",
        "mobile": "9876543215",
        "email": "godown@kongosrice.com",
        "profile_model": GodownInchargeProfile,
    },
    {
        "role": "accounts",
        "display_name": "Accounts",
        "username": "accounts",
        "full_name": "Amit Gupta (Accounts)",
        "password": "Accounts@123",
        "mobile": "9876543216",
        "email": "accounts@kongosrice.com",
        "profile_model": AccountsProfile,
    },
    {
        "role": "sales_dispatch_incharge",
        "display_name": "Sales & Dispatch Incharge",
        "username": "sales_dispatch",
        "full_name": "Manoj Tiwari (Sales Dispatch)",
        "password": "Sales@123",
        "mobile": "9876543217",
        "email": "sales@kongosrice.com",
        "profile_model": SalesDispatchInchargeProfile,
    },
    {
        "role": "packaging",
        "display_name": "Packaging",
        "username": "packaging",
        "full_name": "Deepak Yadav (Packaging)",
        "password": "Package@123",
        "mobile": "9876543218",
        "email": "packaging@kongosrice.com",
        "profile_model": PackagingProfile,
    },
    {
        "role": "hr",
        "display_name": "HR",
        "username": "hr",
        "full_name": "Pooja Malhotra (HR)",
        "password": "Hr@123",
        "mobile": "9876543219",
        "email": "hr@kongosrice.com",
        "profile_model": HRProfile,
    },
    {
        "role": "supervisor",
        "display_name": "Supervisor",
        "username": "supervisor",
        "full_name": "Vikram Rathore (Supervisor)",
        "password": "Super@123",
        "mobile": "9876543220",
        "email": "supervisor@kongosrice.com",
        "profile_model": SupervisorProfile,
    },
]


def seed_all():
    db = SessionLocal()
    try:
        print("--- 1. Checking / Creating Roles ---")
        role_map = {}
        for item in SEEDED_STAFF:
            role_name = item["role"]
            role = db.query(Role).filter_by(name=role_name).first()
            if not role:
                role = Role(name=role_name, display_name=item["display_name"])
                db.add(role)
                db.commit()
                db.refresh(role)
                print(f"[CREATED] Role: {role_name}")
            role_map[role_name] = role

        print("\n--- 2. Checking / Creating Users & Profiles ---")
        owner_user = None

        for item in SEEDED_STAFF:
            role = role_map[item["role"]]
            user = db.query(User).filter((User.username == item["username"]) | (User.mobile == item["mobile"])).first()

            if not user:
                user = User(
                    username=item["username"],
                    full_name=item["full_name"],
                    email=item["email"],
                    password_hash=hash_password(item["password"]),
                    role_id=role.id,
                    mobile=item["mobile"],
                    otp="123456",
                    is_active=True,
                    must_change_password=False,
                    created_by=owner_user.id if owner_user else None,
                )
                db.add(user)
                db.commit()
                db.refresh(user)
                print(f"[CREATED] User: {item['username']} ({item['role']})")
            else:
                # Update password and mobile so credentials work reliably
                user.password_hash = hash_password(item["password"])
                user.mobile = item["mobile"]
                user.otp = "123456"
                user.is_active = True
                db.commit()
                print(f"[UPDATED] User: {item['username']} ({item['role']})")

            if item["role"] == "owner":
                owner_user = user

            # Profile creation for staff
            ProfModel = item["profile_model"]
            if ProfModel:
                profile = db.query(ProfModel).filter_by(user_id=user.id).first()
                if not profile:
                    profile = ProfModel(
                        user_id=user.id,
                        mobile=item["mobile"],
                        address="Kongos Rice Mill Campus, Sitapur Road",
                        otp="123456",
                        created_by=owner_user.id if owner_user else user.id,
                    )
                    db.add(profile)
                    db.commit()
                    print(f"         + Profile created for {item['username']}")
                else:
                    profile.mobile = item["mobile"]
                    profile.otp = "123456"
                    db.commit()

        print("\n==========================================================================")
        print("ALL ROLES & CREDENTIALS SEEDED SUCCESSFULLY!")
        print("Default OTP for all accounts: 123456")
        print("==========================================================================")
    except Exception as e:
        db.rollback()
        print(f"Error seeding users: {e}")
    finally:
        db.close()


if __name__ == "__main__":
    seed_all()

