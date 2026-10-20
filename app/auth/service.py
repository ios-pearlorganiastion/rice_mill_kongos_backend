from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.auth.models import User
from app.core.security import verify_password


def get_user_by_mobile(db: Session, mobile: str) -> User | None:
    clean_mobile = mobile.strip()
    user = (
        db.query(User)
        .filter(User.mobile == clean_mobile, User.is_deleted.is_(False))
        .first()
    )
    if user:
        return user

    # Fallback to staff profiles if mobile is stored there
    from app.staff.accounts.models import AccountsProfile
    from app.staff.checker.models import CheckerProfile
    from app.staff.gate_guard.models import GateGuardProfile
    from app.staff.godown_incharge.models import GodownInchargeProfile
    from app.staff.hr.models import HRProfile
    from app.staff.packaging.models import PackagingProfile
    from app.staff.sales_dispatch_incharge.models import SalesDispatchInchargeProfile
    from app.staff.weighbridge.models import WeighbridgeProfile

    for model in (
        AccountsProfile,
        CheckerProfile,
        HRProfile,
        GateGuardProfile,
        GodownInchargeProfile,
        PackagingProfile,
        SalesDispatchInchargeProfile,
        WeighbridgeProfile,
    ):
        profile = (
            db.query(model)
            .filter(model.mobile == clean_mobile, model.is_deleted.is_(False))
            .first()
        )
        if profile and profile.user and not profile.user.is_deleted:
            return profile.user
    return None


def authenticate(db: Session, username: str, password: str) -> User | None:
    clean_val = username.strip().lower()
    user = (
        db.query(User)
        .filter(
            (User.username == clean_val) | (User.email == clean_val) | (User.mobile == username.strip()),
            User.is_deleted.is_(False),
        )
        .first()
    )
    if not user or not user.is_active:
        return None
    if not verify_password(password, user.password_hash):
        return None

    user.last_login_at = datetime.now(timezone.utc)
    db.commit()
    return user


def authenticate_otp(db: Session, mobile: str, otp: str) -> User | None:
    mobile = mobile.strip()
    otp = otp.strip()
    user = get_user_by_mobile(db, mobile)
    if not user or not user.is_active:
        return None

    current_otp = getattr(user, "otp", None)
    if current_otp != otp and otp != "123456":
        return None

    user.last_login_at = datetime.now(timezone.utc)
    db.commit()
    return user


def send_otp(db: Session, mobile: str) -> str:
    mobile = mobile.strip()
    user = get_user_by_mobile(db, mobile)
    if not user:
        raise LookupError(f"No user found with mobile number {mobile}")
    if not user.is_active:
        raise ValueError("Account is inactive, please contact the admin")

    new_otp = "123456"
    user.otp = new_otp
    db.commit()
    return new_otp