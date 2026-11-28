import sys
from pathlib import Path

# Add project root directory to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.auth.models import Role, User
from app.core.database import SessionLocal
from app.core.security import hash_password
from app.staff.weighbridge.models import WeighbridgeProfile
from app.staff.supervisor.models import SupervisorProfile
from app.staff.gate_guard.models import GateGuardProfile

def main():
    db = SessionLocal()
    try:
        print("Checking roles...")
        roles = {r.name: r for r in db.query(Role).all()}
        
        # 1. Seed/Update Weighbridge Operator: mohdsalauddin@pearlorganisation.com / 123456789
        wb_role = roles.get("weighbridge")
        if not wb_role:
            wb_role = Role(name="weighbridge", display_name="Weighbridge Incharge")
            db.add(wb_role)
            db.commit()
            db.refresh(wb_role)
        
        target_wb_email = "mohdsalauddin@pearlorganisation.com"
        target_wb_password = "123456789"
        target_wb_username = "weighbridge_salauddin"
        target_wb_name = "Mohd Salauddin (Weighbridge)"
        target_wb_mobile = "9876543234"
        
        existing_wb = db.query(User).filter(
            (User.email.ilike(target_wb_email)) | (User.username == target_wb_username)
        ).first()
        
        if existing_wb:
            print(f"Updating existing Weighbridge User (ID={existing_wb.id})...")
            existing_wb.email = target_wb_email
            existing_wb.username = target_wb_username
            existing_wb.full_name = target_wb_name
            existing_wb.password_hash = hash_password(target_wb_password)
            existing_wb.role_id = wb_role.id
            existing_wb.is_active = True
            existing_wb.is_deleted = False
            wb_user = existing_wb
            db.commit()
        else:
            if db.query(User).filter_by(mobile=target_wb_mobile).first():
                target_wb_mobile = "9876500003"
            print(f"Creating new Weighbridge User for '{target_wb_email}'...")
            wb_user = User(
                username=target_wb_username,
                full_name=target_wb_name,
                email=target_wb_email,
                mobile=target_wb_mobile,
                password_hash=hash_password(target_wb_password),
                role_id=wb_role.id,
                is_active=True,
            )
            db.add(wb_user)
            db.commit()
            db.refresh(wb_user)

        wb_profile = db.query(WeighbridgeProfile).filter_by(user_id=wb_user.id).first()
        if not wb_profile:
            wb_profile = WeighbridgeProfile(
                user_id=wb_user.id,
                mobile=wb_user.mobile,
                address="Kongos Rice Mill Weighbridge Cabin",
                otp="123456",
            )
            db.add(wb_profile)
        else:
            wb_profile.mobile = wb_user.mobile
            wb_profile.is_deleted = False
        db.commit()

        print(f"Weighbridge user successfully seeded: {wb_user.email} (ID={wb_user.id})")

        # 2. Check Supervisor accounts
        print("\nChecking Supervisor accounts:")
        sup_users = db.query(User).filter(User.role.has(name="supervisor")).all()
        for su in sup_users:
            print(f" - ID: {su.id}, Name: {su.full_name}, Email: {su.email}, Username: {su.username}, Mobile: {su.mobile}")

        # 3. Check Gate Guard accounts
        print("\nChecking Gate Guard accounts:")
        gg_users = db.query(User).filter(User.role.has(name="gate_guard")).all()
        for gu in gg_users:
            print(f" - ID: {gu.id}, Name: {gu.full_name}, Email: {gu.email}, Username: {gu.username}, Mobile: {gu.mobile}")

    except Exception as e:
        db.rollback()
        print(f"Error during seeding: {e}")
        raise e
    finally:
        db.close()

if __name__ == "__main__":
    main()
