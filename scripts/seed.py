import getpass
import sys
from pathlib import Path

# Add project root directory to sys.path so 'app' can be found
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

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
]


def seed() -> None:
    db = SessionLocal()
    try:
        for name, display_name in ROLES:
            if not db.query(Role).filter_by(name=name).first():
                db.add(Role(name=name, display_name=display_name))
        db.commit()

        owner_role = db.query(Role).filter_by(name="owner").one()
        if db.query(User).filter_by(role_id=owner_role.id).first():
            print("Owner is already present.")
            return

        username = input("Owner username: ").strip().lower()
        full_name = input("Owner full Name: ").strip()
        password = getpass.getpass("Password (at least 8 characters): ")
        confirm = getpass.getpass("Password again: ")

        if not username or not full_name:
            print("Username and full name cannot be empty.")
            return
        if password != confirm:
            print("Both passwords do not match.")
            return
        if len(password) < 8 or len(password.encode("utf-8")) > 72:
            print("Password must be between 8 and 72 characters.")
            return

        db.add(
            User(
                username=username,
                full_name=full_name,
                password_hash=hash_password(password),
                role_id=owner_role.id,
            )
        )
        db.commit()
        print(f"Owner '{username}' ban gaya.")
    finally:
        db.close()


if __name__ == "__main__":
    seed()