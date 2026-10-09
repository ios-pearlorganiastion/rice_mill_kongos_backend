from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.auth.models import User
from app.core.security import verify_password


def authenticate(db: Session, username: str, password: str) -> User | None:
    user = (
        db.query(User)
        .filter(User.username == username.strip().lower(), User.is_deleted.is_(False))
        .first()
    )
    if not user or not user.is_active:
        return None
    if not verify_password(password, user.password_hash):
        return None

    user.last_login_at = datetime.now(timezone.utc)
    db.commit()
    return user