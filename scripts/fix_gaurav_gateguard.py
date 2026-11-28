import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.auth.models import Role, User
from app.core.database import SessionLocal
from app.core.security import hash_password
from app.staff.gate_guard.models import GateGuardProfile

def main():
    db = SessionLocal()
    try:
        users = db.query(User).filter(User.email.ilike("%gaurav-saini%")).all()
        for u in users:
            print(f"ID={u.id}, Email='{u.email}', Username='{u.username}', Role ID={u.role_id}, Deleted={u.is_deleted}")

        # The exact user with gaurav-saini@pearlorganisation.com
        target_user = db.query(User).filter(User.email == "gaurav-saini@pearlorganisation.com").first()
        if target_user:
            print(f"Target user found! ID={target_user.id}")
            gg_role = db.query(Role).filter_by(name="gate_guard").first()
            target_user.role_id = gg_role.id
            target_user.password_hash = hash_password("123456789")
            target_user.is_active = True
            target_user.is_deleted = False
            target_user.full_name = "Gaurav Saini (Gate Guard)"
            db.commit()
            
            # Ensure profile
            profile = db.query(GateGuardProfile).filter_by(user_id=target_user.id).first()
            if not profile:
                profile = GateGuardProfile(
                    user_id=target_user.id,
                    mobile=target_user.mobile or "9876543235",
                    address="Kongos Rice Mill Gate Security Post 1",
                    otp="123456",
                )
                db.add(profile)
            else:
                profile.is_deleted = False
            db.commit()
            print("Successfully updated target user to Gate Guard role!")
    finally:
        db.close()

if __name__ == "__main__":
    main()
