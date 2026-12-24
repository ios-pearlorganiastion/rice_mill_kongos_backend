import argparse
import getpass
import os
import sys
from pathlib import Path

# Add project root directory to sys.path so 'app' can be found
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.auth.models import Role, User
from app.core.database import SessionLocal
from app.core.security import hash_password

ROLES = [
    ("owner", "Owner / Super Admin"),
    ("admin", "Admin"),
    ("checker", "Superior / Checker"),
    ("accounts", "Accounts"),
    ("hr", "HR"),
    ("gate_guard", "Gate Guard"),
    ("godown_incharge", "Godown Incharge"),
    ("supervisor", "Supervisor"),
    ("packaging", "Packaging"),
    ("sales_dispatch_incharge", "Sales & Dispatch Incharge"),
    ("weighbridge", "Weighbridge Incharge"),
]


def get_db_session(db_url: str | None):
    if db_url:
        if db_url.startswith("postgres://"):
            db_url = db_url.replace("postgres://", "postgresql+psycopg://", 1)
        elif db_url.startswith("postgresql://") and not db_url.startswith("postgresql+"):
            db_url = db_url.replace("postgresql://", "postgresql+psycopg://", 1)
        engine = create_engine(db_url)
        CustomSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
        return CustomSession()
    return SessionLocal()


def seed(
    db_url: str | None = None,
    username: str | None = None,
    full_name: str | None = None,
    password: str | None = None,
    mobile: str | None = None,
) -> None:
    db = get_db_session(db_url)
    try:
        # Seed Roles
        for name, display_name in ROLES:
            if not db.query(Role).filter_by(name=name).first():
                db.add(Role(name=name, display_name=display_name))
        db.commit()
        print("Roles verified/seeded successfully.")

        owner_role = db.query(Role).filter_by(name="owner").one()
        existing_owner = db.query(User).filter_by(role_id=owner_role.id).first()
        if existing_owner:
            if mobile:
                existing_owner.mobile = mobile.strip()
                existing_owner.otp = "123456"
                db.commit()
                print(f"Existing Owner '{existing_owner.username}' mobile updated to {mobile} with default OTP 123456.")
            else:
                print(f"Owner '{existing_owner.username}' is already present in this database (mobile: {existing_owner.mobile}).")
            return

        # Interactive if not passed via args
        if not username:
            username = input("Owner username: ").strip().lower()
        if not full_name:
            full_name = input("Owner full Name: ").strip()
        if not mobile:
            mobile_input = input("Owner mobile (10 digits, optional): ").strip()
            mobile = mobile_input or None
        if not password:
            password = getpass.getpass("Password (at least 8 characters): ")
            confirm = getpass.getpass("Password again: ")
            if password != confirm:
                print("Error: Passwords do not match.")
                return

        if not username or not full_name:
            print("Error: Username and full name cannot be empty.")
            return
        if len(password) < 6 or len(password.encode("utf-8")) > 72:
            print("Error: Password must be between 6 and 72 characters.")
            return

        db.add(
            User(
                username=username.strip().lower(),
                full_name=full_name.strip(),
                password_hash=hash_password(password),
                role_id=owner_role.id,
                mobile=mobile.strip() if mobile else None,
                otp="123456",
            )
        )
        db.commit()
        print(f"Owner '{username}' successfully created with mobile '{mobile}' and default OTP '123456'!")
    finally:
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed roles and owner user")
    parser.add_argument("--db-url", type=str, help="Custom database URL (e.g. Render DB URL)", default=None)
    parser.add_argument("--username", type=str, help="Owner username", default=None)
    parser.add_argument("--fullname", type=str, help="Owner full name", default=None)
    parser.add_argument("--password", type=str, help="Owner password", default=None)
    parser.add_argument("--mobile", type=str, help="Owner mobile number", default=None)
    args = parser.parse_args()

    seed(
        db_url=args.db_url,
        username=args.username,
        full_name=args.fullname,
        password=args.password,
        mobile=args.mobile,
    )