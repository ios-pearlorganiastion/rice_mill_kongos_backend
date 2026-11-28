import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.auth.models import User
from app.core.database import SessionLocal
from app.core.security import hash_password

def main():
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == "gate@kongosrice.com").first()
        if user:
            user.password_hash = hash_password("123456789")
            user.is_active = True
            user.is_deleted = False
            db.commit()
            print("Successfully updated gate@kongosrice.com password to 123456789")
        else:
            print("gate@kongosrice.com not found")
    finally:
        db.close()

if __name__ == "__main__":
    main()
