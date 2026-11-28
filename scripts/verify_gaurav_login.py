import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.auth.models import User
from app.core.database import SessionLocal
from app.core.security import verify_password

def main():
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == "gaurav-saini@pearlorganisation.com").first()
        if user:
            print(f"User ID: {user.id}")
            print(f"Email: {user.email}")
            print(f"Role: {user.role.name} ({user.role.display_name})")
            print(f"Full Name: {user.full_name}")
            print(f"Active: {user.is_active}")
            print(f"Deleted: {user.is_deleted}")
            is_valid = verify_password("123456789", user.password_hash)
            print(f"Password Check ('123456789'): {is_valid}")
        else:
            print("User not found!")
    finally:
        db.close()

if __name__ == "__main__":
    main()
