import os
import sys
from pathlib import Path

# Add project root directory to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.auth.models import Role, User
from app.core.database import SessionLocal
from app.core.security import hash_password
from app.staff.supervisor.models import SupervisorProfile


def seed_lavi_supervisor():
    db = SessionLocal()
    try:
        print("Connecting to database...")

        # 1. Ensure supervisor role exists
        sup_role = db.query(Role).filter_by(name="supervisor").first()
        if not sup_role:
            sup_role = Role(name="supervisor", display_name="Supervisor")
            db.add(sup_role)
            db.commit()
            print("Supervisor role created.")

        target_email = "lavi@pearlorganisation.com"
        target_password = "123456789"
        target_mobile = "9876543233"
        target_name = "Lavi (Supervisor)"
        target_username = "supervisor_lavi"

        # 2. Check if user already exists by email or username
        existing_user = db.query(User).filter(
            (User.email.ilike(target_email)) | (User.username == target_username)
        ).first()

        if existing_user:
            print(f"User found (ID={existing_user.id}). Updating details to Supervisor role...")
            existing_user.email = target_email
            existing_user.username = target_username
            existing_user.full_name = target_name
            existing_user.password_hash = hash_password(target_password)
            existing_user.role_id = sup_role.id
            existing_user.is_active = True
            existing_user.is_deleted = False
            user = existing_user
            db.commit()
        else:
            # Check if mobile taken, if so use alternative
            if db.query(User).filter_by(mobile=target_mobile).first():
                target_mobile = "9876500002"

            print(f"Creating new Supervisor user for '{target_email}'...")
            user = User(
                username=target_username,
                full_name=target_name,
                email=target_email,
                mobile=target_mobile,
                password_hash=hash_password(target_password),
                role_id=sup_role.id,
                is_active=True,
            )
            db.add(user)
            db.commit()
            db.refresh(user)
            print(f"Supervisor User created successfully (ID={user.id}).")

        # 3. Create or update SupervisorProfile
        profile = db.query(SupervisorProfile).filter_by(user_id=user.id).first()
        if not profile:
            profile = SupervisorProfile(
                user_id=user.id,
                mobile=user.mobile,
                address="Kongos Rice Mill Main Godown",
                otp="123456",
            )
            db.add(profile)
        else:
            profile.mobile = user.mobile
            profile.is_deleted = False

        db.commit()
        print("\n========================================================")
        print("SUCCESSFULLY SEEDED SUPERVISOR IN DATABASE:")
        print(f"User ID:   {user.id}")
        print(f"Role:      Supervisor")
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
    seed_lavi_supervisor()
