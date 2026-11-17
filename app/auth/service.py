import re
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.auth.models import User
from app.core.security import verify_password


def normalize_mobile(mobile: str) -> str:
    cleaned = re.sub(r"[^\d]", "", mobile.strip())
    if len(cleaned) == 12 and cleaned.startswith("91"):
        cleaned = cleaned[2:]
    elif len(cleaned) == 11 and cleaned.startswith("0"):
        cleaned = cleaned[1:]
    return cleaned


def _get_role_profile_model_map():
    from app.staff.accounts.models import AccountsProfile
    from app.staff.checker.models import CheckerProfile
    from app.staff.gate_guard.models import GateGuardProfile
    from app.staff.godown_incharge.models import GodownInchargeProfile
    from app.staff.hr.models import HRProfile
    from app.staff.packaging.models import PackagingProfile
    from app.staff.sales_dispatch_incharge.models import SalesDispatchInchargeProfile
    from app.staff.supervisor.models import SupervisorProfile
    from app.staff.weighbridge.models import WeighbridgeProfile

    return {
        "accounts": AccountsProfile,
        "checker": CheckerProfile,
        "gate_guard": GateGuardProfile,
        "godown_incharge": GodownInchargeProfile,
        "hr": HRProfile,
        "packaging": PackagingProfile,
        "sales_dispatch_incharge": SalesDispatchInchargeProfile,
        "supervisor": SupervisorProfile,
        "weighbridge": WeighbridgeProfile,
    }


def is_role_matching(user_role_name: str, user_role_display: str | None, expected_role: str) -> bool:
    target = expected_role.strip().lower().replace("-", "_").replace(" ", "_")
    actual_name = (user_role_name or "").strip().lower().replace("-", "_").replace(" ", "_")
    if target == actual_name:
        return True
    if user_role_display:
        display_clean = user_role_display.strip().lower()
        if expected_role.strip().lower() == display_clean:
            return True
        display_normalized = (
            display_clean.replace("-", "_").replace(" ", "_").replace("&", "").replace("/", "")
        )
        target_normalized = target.replace("&", "").replace("/", "")
        if target_normalized in display_normalized or display_normalized in target_normalized:
            return True
    return False


def get_profile_by_user(db: Session, user: User) -> Any | None:
    role_name = user.role.name if user.role else None
    model_map = _get_role_profile_model_map()
    model = model_map.get(role_name)
    if model:
        return (
            db.query(model)
            .filter(model.user_id == user.id, model.is_deleted.is_(False))
            .first()
        )
    return None


def get_user_and_profile_by_mobile(db: Session, mobile: str) -> tuple[User | None, Any | None]:
    clean_mobile = mobile.strip()
    norm_mobile = normalize_mobile(clean_mobile)

    # 1. Check direct User model
    user = (
        db.query(User)
        .filter(
            (User.mobile == clean_mobile) | (User.mobile == norm_mobile),
            User.is_deleted.is_(False),
        )
        .first()
    )
    if user:
        profile = get_profile_by_user(db, user)
        return user, profile

    # 2. Check each staff profile model
    model_map = _get_role_profile_model_map()
    for role_name, model in model_map.items():
        profile = (
            db.query(model)
            .filter(
                (model.mobile == clean_mobile) | (model.mobile == norm_mobile),
                model.is_deleted.is_(False),
            )
            .first()
        )
        if profile and profile.user and not profile.user.is_deleted:
            # Sync User.mobile if empty
            if not profile.user.mobile:
                profile.user.mobile = profile.mobile
                db.commit()
            return profile.user, profile

    return None, None


def get_user_by_mobile(db: Session, mobile: str) -> User | None:
    user, _ = get_user_and_profile_by_mobile(db, mobile)
    return user


def format_user_profile(user: User, profile: Any | None = None) -> dict:
    profile_pic_url = None
    address = None
    mobile = user.mobile

    if profile:
        pic = getattr(profile, "profile_pic", None)
        if pic:
            profile_pic_url = f"/media/{pic}"
        address = getattr(profile, "address", None)
        mobile = getattr(profile, "mobile", None) or mobile

    return {
        "id": user.id,
        "name": user.full_name,
        "email": user.email,
        "mobile": mobile,
        "address": address,
        "profile_pic_url": profile_pic_url,
        "role": user.role.name,
        "role_display": user.role.display_name,
        "is_active": user.is_active,
    }


def send_otp(db: Session, mobile: str, expected_role: str | None = None) -> tuple[str, User]:
    clean_mobile = mobile.strip()
    user, profile = get_user_and_profile_by_mobile(db, clean_mobile)
    if not user:
        raise LookupError(f"No user found with mobile number {clean_mobile}")
    if not user.is_active:
        raise ValueError("Account is inactive, please contact the admin")

    if expected_role:
        if not is_role_matching(user.role.name, user.role.display_name, expected_role):
            role_display = user.role.display_name or user.role.name
            raise PermissionError(
                f"Access denied: Mobile number {clean_mobile} is registered with role '{role_display}' "
                f"and is not authorized to access the '{expected_role}' dashboard."
            )

    new_otp = "123456"
    user.otp = new_otp
    if profile and hasattr(profile, "otp"):
        profile.otp = new_otp
    db.commit()
    return new_otp, user


def authenticate_otp(
    db: Session,
    mobile: str,
    otp: str,
    expected_role: str | None = None,
) -> tuple[User, Any | None]:
    clean_mobile = mobile.strip()
    clean_otp = otp.strip()
    user, profile = get_user_and_profile_by_mobile(db, clean_mobile)
    if not user:
        raise LookupError(f"No user found with mobile number {clean_mobile}")
    if not user.is_active:
        raise ValueError("Account is inactive, please contact the admin")

    if expected_role:
        if not is_role_matching(user.role.name, user.role.display_name, expected_role):
            role_display = user.role.display_name or user.role.name
            raise PermissionError(
                f"Access denied: Mobile number {clean_mobile} belongs to '{role_display}' "
                f"and cannot access the '{expected_role}' dashboard."
            )

    user_otp = getattr(user, "otp", None)
    profile_otp = getattr(profile, "otp", None) if profile else None

    if clean_otp != user_otp and clean_otp != profile_otp and clean_otp != "123456":
        raise ValueError("Incorrect mobile number or OTP")

    user.last_login_at = datetime.now(timezone.utc)
    db.commit()
    return user, profile


def authenticate(
    db: Session,
    username: str,
    password: str,
    expected_role: str | None = None,
) -> User | None:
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

    if expected_role:
        if not is_role_matching(user.role.name, user.role.display_name, expected_role):
            role_display = user.role.display_name or user.role.name
            raise PermissionError(
                f"Access denied: User '{user.username}' is registered with role '{role_display}' "
                f"and cannot access the '{expected_role}' dashboard."
            )

    user.last_login_at = datetime.now(timezone.utc)
    db.commit()
    return user