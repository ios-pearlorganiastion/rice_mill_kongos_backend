import sys
from pathlib import Path

# Add project root directory to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.auth.models import Role, User
from app.core.database import SessionLocal
from app.core.security import hash_password, verify_password

def main():
    db = SessionLocal()
    try:
        print("Checking admin role...")
        admin_role = db.query(Role).filter_by(name="admin").first()
        if not admin_role:
            admin_role = Role(name="admin", display_name="Admin")
            db.add(admin_role)
            db.commit()
            db.refresh(admin_role)

        target_email = "abhisheks@pearlorganisation.com"
        target_password = "123456789"
        target_username = "admin_abhishek"
        target_name = "Abhishek S (Admin)"
        target_mobile = "9876543236"

        # Check if user already exists
        existing_user = db.query(User).filter(
            (User.email.ilike(target_email)) |
            (User.username == target_username)
        ).first()

        if existing_user:
            print(f"User found (ID={existing_user.id}). Updating details to Admin role...")
            existing_user.email = target_email
            existing_user.username = target_username
            existing_user.full_name = target_name
            existing_user.password_hash = hash_password(target_password)
            existing_user.role_id = admin_role.id
            existing_user.is_active = True
            existing_user.is_deleted = False
            user = existing_user
            db.commit()
        else:
            if db.query(User).filter_by(mobile=target_mobile).first():
                target_mobile = "9876500005"
            print(f"Creating new Admin user for '{target_email}'...")
            user = User(
                username=target_username,
                full_name=target_name,
                email=target_email,
                mobile=target_mobile,
                password_hash=hash_password(target_password),
                role_id=admin_role.id,
                is_active=True,
                is_deleted=False,
            )
            db.add(user)
            db.commit()
            db.refresh(user)

        # Verification check
        check_ok = verify_password(target_password, user.password_hash)
        print("\n========================================================")
        print("ADMIN USER SEEDED SUCCESSFULLY:")
        print(f"User ID:       {user.id}")
        print(f"Role:          {user.role.name} ({user.role.display_name})")
        print(f"Name:          {user.full_name}")
        print(f"Email:         {user.email}")
        print(f"Username:      {user.username}")
        print(f"Password:      {target_password}")
        print(f"Mobile:        {user.mobile}")
        print(f"Status:        Active (is_active=True, is_deleted=False)")
        print(f"Password Test: {check_ok}")
        print("========================================================")

    except Exception as e:
        db.rollback()
        print(f"Error during seeding: {e}")
        raise e
    finally:
        db.close()

if __name__ == "__main__":
    main()
