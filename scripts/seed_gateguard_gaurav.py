import sys
from pathlib import Path

# Add project root directory to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.auth.models import Role, User
from app.core.database import SessionLocal
from app.core.security import hash_password
from app.staff.gate_guard.models import GateGuardProfile

def main():
    db = SessionLocal()
    try:
        print("Checking gate_guard role...")
        gg_role = db.query(Role).filter_by(name="gate_guard").first()
        if not gg_role:
            gg_role = Role(name="gate_guard", display_name="Gate Guard")
            db.add(gg_role)
            db.commit()
            db.refresh(gg_role)

        target_email = "gaurav-saini@pearlorganisation.com"
        target_password = "123456789"
        target_username = "gateguard_gaurav"
        target_name = "Gaurav Saini (Gate Guard)"
        target_mobile = "9876543235"

        # Check existing user by email, deleted email, or username
        existing_user = db.query(User).filter(
            (User.email.ilike(target_email)) |
            (User.email.ilike(f"%{target_email}%")) |
            (User.username == target_username)
        ).first()

        if existing_user:
            print(f"User found (ID={existing_user.id}). Updating details to Gate Guard role...")
            existing_user.email = target_email
            existing_user.username = target_username
            existing_user.full_name = target_name
            existing_user.mobile = target_mobile
            existing_user.password_hash = hash_password(target_password)
            existing_user.role_id = gg_role.id
            existing_user.is_active = True
            existing_user.is_deleted = False
            user = existing_user
            db.commit()
        else:
            if db.query(User).filter_by(mobile=target_mobile).first():
                target_mobile = "9876500004"
            print(f"Creating new Gate Guard user for '{target_email}'...")
            user = User(
                username=target_username,
                full_name=target_name,
                email=target_email,
                mobile=target_mobile,
                password_hash=hash_password(target_password),
                role_id=gg_role.id,
                is_active=True,
                is_deleted=False,
            )
            db.add(user)
            db.commit()
            db.refresh(user)

        # Update or create GateGuardProfile
        profile = db.query(GateGuardProfile).filter_by(user_id=user.id).first()
        if not profile:
            profile = GateGuardProfile(
                user_id=user.id,
                mobile=user.mobile,
                address="Kongos Rice Mill Gate Security Post 1",
                otp="123456",
            )
            db.add(profile)
        else:
            profile.mobile = user.mobile
            profile.is_deleted = False
        db.commit()

        print("\n========================================================")
        print("GATE GUARD USER SEEDED SUCCESSFULLY:")
        print(f"User ID:   {user.id}")
        print(f"Role:      Gate Guard (gate_guard)")
        print(f"Name:      {user.full_name}")
        print(f"Email:     {user.email}")
        print(f"Username:  {user.username}")
        print(f"Password:  {target_password}")
        print(f"Mobile:    {user.mobile}")
        print(f"Status:    Active (is_active=True, is_deleted=False)")
        print("========================================================")

    except Exception as e:
        db.rollback()
        print(f"Error during seeding: {e}")
        raise e
    finally:
        db.close()

if __name__ == "__main__":
    main()
