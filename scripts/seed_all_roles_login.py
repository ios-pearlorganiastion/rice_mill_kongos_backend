"""Seed login accounts (email + password) for all 11 Kognos Rice Mill roles.

Usage:
    # Safe mode (creates missing roles/users, does NOT overwrite existing passwords):
    python scripts/seed_all_roles_login.py

    # Reset passwords & emails for all seeded role accounts:
    python scripts/seed_all_roles_login.py --reset-passwords

    # Target a custom database URL:
    python scripts/seed_all_roles_login.py --db-url "postgresql://..."
"""

import argparse
import sys
from pathlib import Path

# Add project root directory to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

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

ALL_ROLE_ACCOUNTS = [
    {
        "role": "owner",
        "display_name": "Owner / Super Admin",
        "username": "owner",
        "full_name": "Owner Admin",
        "email": "owner@kongosrice.com",
        "password": "Owner@123",
        "mobile": "9876543210",
        "profile_model": None,
    },
    {
        "role": "admin",
        "display_name": "Admin",
        "username": "admin",
        "full_name": "General Admin",
        "email": "admin@kongosrice.com",
        "password": "Admin@123",
        "mobile": "9876543211",
        "profile_model": None,
    },
    {
        "role": "gate_guard",
        "display_name": "Gate Guard",
        "username": "gate_guard",
        "full_name": "Bahadur Singh (Gate Guard)",
        "email": "gate@kongosrice.com",
        "password": "Gate@123",
        "mobile": "9876543212",
        "profile_model": GateGuardProfile,
    },
    {
        "role": "weighbridge",
        "display_name": "Weighbridge Incharge",
        "username": "weighbridge",
        "full_name": "Virender Sharma (Weighbridge)",
        "email": "weighbridge@kongosrice.com",
        "password": "Weigh@123",
        "mobile": "9876543213",
        "profile_model": WeighbridgeProfile,
    },
    {
        "role": "checker",
        "display_name": "Superior / Checker",
        "username": "checker",
        "full_name": "Sunil Verma (Quality Checker)",
        "email": "checker@kongosrice.com",
        "password": "Check@123",
        "mobile": "9876543214",
        "profile_model": CheckerProfile,
    },
    {
        "role": "godown_incharge",
        "display_name": "Godown Incharge",
        "username": "godown_incharge",
        "full_name": "Rajesh Kumar (Godown Incharge)",
        "email": "godown@kongosrice.com",
        "password": "Godown@123",
        "mobile": "9876543215",
        "profile_model": GodownInchargeProfile,
    },
    {
        "role": "accounts",
        "display_name": "Accounts",
        "username": "accounts",
        "full_name": "Amit Gupta (Accounts)",
        "email": "accounts@kongosrice.com",
        "password": "Accounts@123",
        "mobile": "9876543216",
        "profile_model": AccountsProfile,
    },
    {
        "role": "sales_dispatch_incharge",
        "display_name": "Sales & Dispatch Incharge",
        "username": "sales_dispatch",
        "full_name": "Manoj Tiwari (Sales Dispatch)",
        "email": "sales@kongosrice.com",
        "password": "Sales@123",
        "mobile": "9876543217",
        "profile_model": SalesDispatchInchargeProfile,
    },
    {
        "role": "packaging",
        "display_name": "Packaging",
        "username": "packaging",
        "full_name": "Deepak Yadav (Packaging)",
        "email": "packaging@kongosrice.com",
        "password": "Package@123",
        "mobile": "9876543218",
        "profile_model": PackagingProfile,
    },
    {
        "role": "hr",
        "display_name": "HR",
        "username": "hr",
        "full_name": "Pooja Malhotra (HR)",
        "email": "hr@kongosrice.com",
        "password": "Hr@123",
        "mobile": "9876543219",
        "profile_model": HRProfile,
    },
    {
        "role": "supervisor",
        "display_name": "Supervisor",
        "username": "supervisor",
        "full_name": "Vikram Rathore (Supervisor)",
        "email": "supervisor@kongosrice.com",
        "password": "Super@123",
        "mobile": "9876543220",
        "profile_model": SupervisorProfile,
    },
]


def get_db_session(db_url: str | None):
    if db_url:
        if db_url.startswith("postgres://"):
            db_url = db_url.replace("postgres://", "postgresql+psycopg://", 1)
        elif db_url.startswith("postgresql://") and not db_url.startswith("postgresql+"):
            db_url = db_url.replace("postgresql://", "postgresql+psycopg://", 1)
        engine = create_engine(db_url)
        return sessionmaker(autocommit=False, autoflush=False, bind=engine)()
    return SessionLocal()


def seed_all_roles_login(db_url: str | None = None, reset_passwords: bool = False) -> None:
    db = get_db_session(db_url)
    try:
        print("=== 1. Ensuring all 11 Roles exist ===")
        role_map: dict[str, Role] = {}
        for item in ALL_ROLE_ACCOUNTS:
            role_name = item["role"]
            role = db.query(Role).filter_by(name=role_name).first()
            if not role:
                role = Role(name=role_name, display_name=item["display_name"])
                db.add(role)
                db.commit()
                db.refresh(role)
                print(f"[CREATED] Role: {role_name}")
            else:
                print(f"[OK]      Role: {role_name}")
            role_map[role_name] = role

        print("\n=== 2. Creating / Checking Users & Profiles ===")
        owner_user: User | None = None

        for item in ALL_ROLE_ACCOUNTS:
            role = role_map[item["role"]]
            user = (
                db.query(User)
                .filter(
                    (User.email == item["email"])
                    | (User.username == item["username"])
                    | (User.mobile == item["mobile"])
                )
                .first()
            )

            if not user:
                user = User(
                    username=item["username"],
                    full_name=item["full_name"],
                    email=item["email"],
                    password_hash=hash_password(item["password"]),
                    role_id=role.id,
                    mobile=item["mobile"],
                    otp=None,
                    is_active=True,
                    must_change_password=False,
                    created_by=owner_user.id if owner_user else None,
                )
                db.add(user)
                db.commit()
                db.refresh(user)
                print(f"[CREATED] {item['role']:<24} -> {item['email']}")
            else:
                changed = False
                if not user.email:
                    user.email = item["email"]
                    changed = True
                if reset_passwords:
                    user.email = item["email"]
                    user.password_hash = hash_password(item["password"])
                    user.mobile = item["mobile"]
                    user.is_active = True
                    user.otp = None
                    changed = True
                if changed:
                    db.commit()
                    action = "[UPDATED]" if reset_passwords else "[FILLED] "
                    print(f"{action} {item['role']:<24} -> {user.email}")
                else:
                    print(f"[SKIPPED] {item['role']:<24} -> {user.email} (already exists)")

            if item["role"] == "owner":
                owner_user = user

            profile_model = item["profile_model"]
            if profile_model:
                profile = db.query(profile_model).filter_by(user_id=user.id).first()
                if not profile:
                    profile = profile_model(
                        user_id=user.id,
                        mobile=user.mobile or item["mobile"],
                        address="Kongos Rice Mill Campus, Sitapur Road",
                        otp=None,
                        created_by=owner_user.id if owner_user else user.id,
                    )
                    db.add(profile)
                    db.commit()
                    print(f"          + Profile created ({profile_model.__tablename__})")

        print("\n" + "=" * 78)
        print("ALL ROLE LOGIN CREDENTIALS (for POST /auth/direct-login)")
        print("=" * 78)
        print(f"{'Role':<25} {'Email':<28} {'Password':<15} {'Username'}")
        print("-" * 78)
        for item in ALL_ROLE_ACCOUNTS:
            print(
                f"{item['role']:<25} {item['email']:<28} {item['password']:<15} {item['username']}"
            )
        print("=" * 78)
        if not reset_passwords:
            print("Note: Existing user passwords were NOT overwritten.")
            print("      Run with --reset-passwords to reset them to the passwords above.")
    except Exception as exc:
        db.rollback()
        print(f"Error seeding role login accounts: {exc}")
        raise
    finally:
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Seed email + password login accounts for all 11 roles (safe by default)."
    )
    parser.add_argument(
        "--db-url",
        type=str,
        default=None,
        help="Optional custom database URL (defaults to DATABASE_URL from .env).",
    )
    parser.add_argument(
        "--reset-passwords",
        action="store_true",
        help="Overwrite email, mobile, active status, and password for existing users.",
    )
    args = parser.parse_args()

    seed_all_roles_login(db_url=args.db_url, reset_passwords=args.reset_passwords)
