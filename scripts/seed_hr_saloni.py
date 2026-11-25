import os
import sys
from pathlib import Path

# Add project root directory to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.auth.models import Role, User
from app.core.database import SessionLocal
from app.core.security import hash_password
from app.staff.hr.models import HRProfile


def seed_saloni_hr():
    db = SessionLocal()
    try:
        print("Connecting to database...")

        # 1. Ensure HR role exists
        hr_role = db.query(Role).filter_by(name="hr").first()
        if not hr_role:
            hr_role = Role(name="hr", display_name="HR")
            db.add(hr_role)
            db.commit()
            print("HR role created.")

        target_email = "saloninegi@pearlorganisation.com"
        target_password = "123456789"
        target_mobile = "9876543299"
        target_name = "Saloni Negi (HR)"
        target_username = "hr_saloni"

        # 2. Check if user already exists by email or username
        existing_user = db.query(User).filter(
            (User.email.ilike(target_email)) | (User.username == target_username)
        ).first()

        if existing_user:
            print(f"User found (ID={existing_user.id}). Updating details to HR role...")
            existing_user.email = target_email
            existing_user.username = target_username
            existing_user.full_name = target_name
            existing_user.password_hash = hash_password(target_password)
            existing_user.role_id = hr_role.id
            existing_user.is_active = True
            existing_user.is_deleted = False
            user = existing_user
            db.commit()
        else:
            # Check if mobile taken, if so use alternative
            if db.query(User).filter_by(mobile=target_mobile).first():
                target_mobile = "9876500001"

            print(f"Creating new HR user for '{target_email}'...")
            user = User(
                username=target_username,
                full_name=target_name,
                email=target_email,
                mobile=target_mobile,
                password_hash=hash_password(target_password),
                role_id=hr_role.id,
                is_active=True,
            )
            db.add(user)
            db.commit()
            db.refresh(user)
            print(f"HR User created successfully (ID={user.id}).")

        # 3. Create or update HRProfile
        profile = db.query(HRProfile).filter_by(user_id=user.id).first()
        if not profile:
            profile = HRProfile(
                user_id=user.id,
                mobile=user.mobile,
                address="Kongos Rice Mill Head Office",
                otp="123456",
            )
            db.add(profile)
        else:
            profile.mobile = user.mobile
            profile.is_deleted = False

        db.commit()
        print("\n========================================================")
        print("SUCCESSFULLY SEEDED HR USER IN REMOTE PRODUCTION DATABASE:")
        print(f"User ID:   {user.id}")
        print(f"Role:      HR")
        print(f"Name:      {user.full_name}")
        print(f"Email:     {user.email}")
        print(f"Password:  {target_password}")
        print(f"Mobile:    {user.mobile}")
        print(f"Status:    Active (is_active=True)")
        print("========================================================")

    except Exception as e:
        db.rollback()
        print(f"Error during seeding: {e}")
        raise e
    finally:
        db.close()


if __name__ == "__main__":
    seed_saloni_hr()
