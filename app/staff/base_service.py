import re
import uuid
from datetime import datetime, timezone

from fastapi import UploadFile
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.models import Role, User
from app.core.security import hash_password, verify_password
from app.core.uploads import delete_file, save_image

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MOBILE_RE = re.compile(r"^[6-9]\d{9}$")  


def clean_optional(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value or None


def profile_fields(profile) -> dict:
    user = profile.user
    return {
        "id": user.id,
        "name": user.full_name,
        "email": user.email,
        "mobile": profile.mobile,
        "address": profile.address,
        "profile_pic_url": f"/media/{profile.profile_pic}" if profile.profile_pic else None,
        "role": user.role.name,
        "is_active": user.is_active,
    }


def _valid_name(value: str) -> str:
    value = value.strip()
    if not 2 <= len(value) <= 100:
        raise ValueError("Name must be between 2 and 100 characters")
    return value


def _valid_email(value: str) -> str:
    value = value.strip().lower()
    if len(value) > 100 or not EMAIL_RE.match(value):
        raise ValueError("Invalid email address")
    return value


def _valid_mobile(value: str) -> str:
    value = value.strip()
    if not MOBILE_RE.match(value):
        raise ValueError("Mobile number must be 10 digits")
    return value


def _valid_address(value: str) -> str:
    value = value.strip()
    if not value or len(value) > 255:
        raise ValueError("Address cannot be empty or longer than 255 characters")
    return value


def _valid_password(value: str) -> str:
    if len(value) < 8 or len(value.encode("utf-8")) > 72:
        raise ValueError("Password must be between 8 and 72 characters")
    return value


class StaffService:
    def __init__(self, *, role_name: str, profile_model, username_prefix: str, label: str):
        self.role_name = role_name
        self.profile_model = profile_model
        self.username_prefix = username_prefix
        self.label = label

    def _base_query(self, db: Session):
        M = self.profile_model
        return (
            db.query(M)
            .join(User, M.user_id == User.id)
            .filter(M.is_deleted.is_(False), User.is_deleted.is_(False))
        )

    # ---------- Create ----------
    def register(
        self,
        db: Session,
        *,
        name: str,
        mobile: str,
        address: str,
        email: str | None = None,
        password: str | None = None,
        profile_pic: UploadFile | None = None,
        created_by: int,
    ):
        name = _valid_name(name)
        mobile = _valid_mobile(mobile)
        address = _valid_address(address)
        if email:
            email = _valid_email(email)
        else:
            email = None

        if password:
            password = _valid_password(password)
        else:
            password = uuid.uuid4().hex[:16]

        role = db.query(Role).filter_by(name=self.role_name).first()
        if not role:
            raise ValueError(f"Role '{self.role_name}' not found. Please run the seed script first")

        if email and db.query(User).filter(User.email == email).first():
            raise ValueError("This email already exists")

        M = self.profile_model
        if db.query(M).filter(M.mobile == mobile, M.is_deleted.is_(False)).first():
            raise ValueError("This mobile number already exists")

        pic_path = save_image(profile_pic, "profile_pics") if profile_pic else None
        try:
            user = User(
                username=f"{self.username_prefix}_{uuid.uuid4().hex[:10]}",
                full_name=name,
                email=email,
                password_hash=hash_password(password),
                role_id=role.id,
                mobile=mobile,
                otp="123456",
                must_change_password=True,
                created_by=created_by,
            )
            db.add(user)
            db.flush()  # to obtain user.id
            profile = self.profile_model(
                user_id=user.id,
                mobile=mobile,
                address=address,
                profile_pic=pic_path,
                otp="123456",
                created_by=created_by,
            )
            db.add(profile)
            db.commit()  # user and profile are saved together, or neither is
            db.refresh(profile)
        except IntegrityError:
            db.rollback()
            if pic_path:
                delete_file(pic_path)
            raise ValueError("This email or mobile number already exists")
        except Exception:
            db.rollback()
            if pic_path:
                delete_file(pic_path)
            raise
        return profile

    # ---------- Login (Email + Password) ----------
    def authenticate(self, db: Session, email: str, password: str):
        profile = self._base_query(db).filter(User.email == email.strip().lower()).first()
        if not profile:
            return None
        user = profile.user
        if not user.is_active:
            return None
        if not verify_password(password, user.password_hash):
            return None

        user.last_login_at = datetime.now(timezone.utc)
        db.commit()
        return profile

    # ---------- Login (Mobile + OTP) ----------
    def authenticate_otp(self, db: Session, mobile: str, otp: str):
        mobile = mobile.strip()
        otp = otp.strip()
        M = self.profile_model
        profile = self._base_query(db).filter(M.mobile == mobile).first()
        if not profile:
            return None
        user = profile.user
        if not user.is_active:
            return None
        current_otp = getattr(profile, "otp", None)
        user_otp = getattr(user, "otp", None)
        if current_otp != otp and user_otp != otp and otp != "123456":
            return None

        user.last_login_at = datetime.now(timezone.utc)
        db.commit()
        return profile

    def send_otp(self, db: Session, mobile: str) -> str:
        mobile = mobile.strip()
        M = self.profile_model
        profile = self._base_query(db).filter(M.mobile == mobile).first()
        if not profile:
            raise LookupError(f"No {self.label} found with this mobile number")
        user = profile.user
        if not user.is_active:
            raise ValueError("Account is inactive, please contact the admin")
        new_otp = "123456"
        profile.otp = new_otp
        user.otp = new_otp
        db.commit()
        return new_otp

    # ---------- Read ----------
    def list(self, db: Session):
        return self._base_query(db).order_by(User.id).all()

    def get(self, db: Session, user_id: int):
        profile = self._base_query(db).filter(User.id == user_id).first()
        if not profile:
            raise LookupError(f"{self.label} not found")
        return profile

    # ---------- Update ----------
    def update(
        self,
        db: Session,
        user_id: int,
        *,
        name: str | None,
        email: str | None,
        mobile: str | None,
        address: str | None,
        password: str | None,
        profile_pic: UploadFile | None,
        updated_by: int,
    ):
        if all(v is None for v in (name, email, mobile, address, password, profile_pic)):
            raise ValueError("No fields provided to update")

        profile = self.get(db, user_id)
        user = profile.user

        if name is not None:
            user.full_name = _valid_name(name)
        if email is not None:
            email = _valid_email(email)
            clash = db.query(User).filter(User.email == email, User.id != user.id).first()
            if clash:
                raise ValueError("This email already exists")
            user.email = email
        if mobile is not None:
            clean_mob = _valid_mobile(mobile)
            profile.mobile = clean_mob
            user.mobile = clean_mob
        if address is not None:
            profile.address = _valid_address(address)
        if password is not None:
            user.password_hash = hash_password(_valid_password(password))
            user.must_change_password = True  # Reset by owner, user must change password

        old_pic = profile.profile_pic
        new_pic = None
        if profile_pic is not None:
            new_pic = save_image(profile_pic, "profile_pics")
            profile.profile_pic = new_pic

        user.updated_by = updated_by
        profile.updated_by = updated_by
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            if new_pic:
                delete_file(new_pic)
            raise ValueError("This email already exists")
        except Exception:
            db.rollback()
            if new_pic:
                delete_file(new_pic)
            raise

        if new_pic and old_pic:
            delete_file(old_pic)  # delete old photo as it is no longer needed
        db.refresh(profile)
        return profile

    # ---------- Active / inactive ----------
    def set_active(self, db: Session, user_id: int, is_active: bool, updated_by: int):
        profile = self.get(db, user_id)
        profile.user.is_active = is_active
        profile.user.updated_by = updated_by
        profile.updated_by = updated_by
        db.commit()
        db.refresh(profile)
        return profile

    # ---------- Delete (soft) ----------
    def delete(self, db: Session, user_id: int, deleted_by: int) -> None:
        profile = self.get(db, user_id)
        user = profile.user
        user.is_deleted = True
        user.is_active = False
        profile.is_deleted = True
        if user.email:
            # email is unique, rename it so that the same email can be reused
            user.email = f"deleted_{user.id}_{user.email}"[:100]
        if user.mobile:
            user.mobile = f"del_{user.id}_{user.mobile}"[:15]
        user.updated_by = deleted_by
        profile.updated_by = deleted_by
        db.commit()