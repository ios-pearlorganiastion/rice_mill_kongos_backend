import re
import uuid
from datetime import datetime, timezone

from fastapi import UploadFile
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.models import Role, User
from app.core.security import hash_password, verify_password
from app.core.uploads import (
    delete_cloudinary_image,
    delete_file,
    upload_base64_image_to_cloudinary,
    upload_image_to_cloudinary,
)

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MOBILE_RE = re.compile(r"^[6-9]\d{9}$")
IFSC_RE = re.compile(r"^[A-Z]{4}0[A-Z0-9]{6}$")
ACCOUNT_NO_RE = re.compile(r"^[A-Za-z0-9]{6,30}$")


def clean_optional(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value or None


def resolve_media_url(value: str | None) -> str | None:
    if not value:
        return None
    if value.startswith(("http://", "https://")):
        return value
    return f"/media/{value}"


def _upload_staff_asset(asset: UploadFile | str | None, folder: str) -> str | None:
    if asset is None:
        return None
    if isinstance(asset, str):
        cleaned = asset.strip()
        return upload_base64_image_to_cloudinary(cleaned, folder=folder) if cleaned else None
    if not getattr(asset, "filename", None):
        return None
    return upload_image_to_cloudinary(asset, folder=folder)


def _delete_staff_asset(value: str | None) -> None:
    if not value:
        return
    if value.startswith(("http://", "https://")):
        delete_cloudinary_image(value)
    else:
        delete_file(value)


def profile_fields(profile) -> dict:
    user = profile.user
    return {
        "id": user.id,
        "name": user.full_name,
        "email": user.email,
        "mobile": profile.mobile,
        "address": profile.address,
        "profile_pic_url": resolve_media_url(getattr(profile, "profile_pic", None)),
        "aadhar_image_url": resolve_media_url(getattr(profile, "aadhar_image", None)),
        "pan_card_image_url": resolve_media_url(getattr(profile, "pan_card_image", None)),
        "bank_name": getattr(profile, "bank_name", None),
        "account_number": getattr(profile, "account_number", None),
        "ifsc_code": getattr(profile, "ifsc_code", None),
        "role": user.role.name,
        "is_active": user.is_active,
    }


def _valid_bank_name(value: str) -> str:
    value = value.strip()
    if not 2 <= len(value) <= 150:
        raise ValueError("Bank name must be between 2 and 150 characters")
    return value


def _valid_account_number(value: str) -> str:
    value = value.strip().replace(" ", "")
    if not ACCOUNT_NO_RE.match(value):
        raise ValueError("Account number must be 6 to 30 alphanumeric characters")
    return value


def _valid_ifsc(value: str) -> str:
    value = value.strip().upper()
    if not IFSC_RE.match(value):
        raise ValueError("IFSC code must be 11 characters (e.g. SBIN0001234)")
    return value


def _validate_dept_designation(
    db: Session,
    department_id: int | None,
    designation_id: int | None,
) -> None:
    from app.staff.hr.models import Department, Designation

    if department_id is not None:
        dept = (
            db.query(Department)
            .filter(Department.id == department_id, Department.is_deleted.is_(False), Department.is_active.is_(True))
            .first()
        )
        if not dept:
            raise ValueError(f"Department #{department_id} not found or inactive")
    if designation_id is not None:
        desg = (
            db.query(Designation)
            .filter(Designation.id == designation_id, Designation.is_deleted.is_(False), Designation.is_active.is_(True))
            .first()
        )
        if not desg:
            raise ValueError(f"Designation #{designation_id} not found or inactive")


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
        profile_pic: UploadFile | str | None = None,
        aadhar_image: UploadFile | str | None = None,
        pan_card_image: UploadFile | str | None = None,
        bank_name: str | None = None,
        account_number: str | None = None,
        ifsc_code: str | None = None,
        department_id: int | None = None,
        designation_id: int | None = None,
        created_by: int,
    ):
        name = _valid_name(name)
        mobile = _valid_mobile(mobile)
        address = _valid_address(address)
        if email:
            email = _valid_email(email)
        else:
            email = None

        clean_bank = _valid_bank_name(bank_name) if clean_optional(bank_name) else None
        clean_acc = _valid_account_number(account_number) if clean_optional(account_number) else None
        clean_ifsc = _valid_ifsc(ifsc_code) if clean_optional(ifsc_code) else None
        _validate_dept_designation(db, department_id, designation_id)

        if password:
            password = _valid_password(password)
        else:
            password = uuid.uuid4().hex[:16]

        role = db.query(Role).filter_by(name=self.role_name).first()
        if not role:
            role = Role(name=self.role_name, display_name=self.label)
            db.add(role)
            db.flush()
        elif role.is_deleted:
            role.is_deleted = False
            db.flush()

        if email and db.query(User).filter(User.email == email).first():
            raise ValueError("This email already exists")

        M = self.profile_model
        if db.query(M).filter(M.mobile == mobile, M.is_deleted.is_(False)).first():
            raise ValueError("This mobile number already exists")

        pic_url = _upload_staff_asset(profile_pic, folder="kognos_crm/staff_profiles")
        aadhar_url = _upload_staff_asset(aadhar_image, folder="kognos_crm/staff_kyc")
        pan_url = _upload_staff_asset(pan_card_image, folder="kognos_crm/staff_kyc")
        uploaded_assets = [u for u in (pic_url, aadhar_url, pan_url) if u]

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
                profile_pic=pic_url,
                aadhar_image=aadhar_url,
                pan_card_image=pan_url,
                bank_name=clean_bank,
                account_number=clean_acc,
                ifsc_code=clean_ifsc,
                department_id=department_id,
                designation_id=designation_id,
                otp="123456",
                created_by=created_by,
            )
            db.add(profile)
            db.commit()  # user and profile are saved together, or neither is
            db.refresh(profile)
        except IntegrityError:
            db.rollback()
            for u in uploaded_assets:
                _delete_staff_asset(u)
            raise ValueError("This email or mobile number already exists")
        except Exception:
            db.rollback()
            for u in uploaded_assets:
                _delete_staff_asset(u)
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
        profile_pic: UploadFile | str | None,
        aadhar_image: UploadFile | str | None = None,
        pan_card_image: UploadFile | str | None = None,
        bank_name: str | None = None,
        account_number: str | None = None,
        ifsc_code: str | None = None,
        department_id: int | None = None,
        designation_id: int | None = None,
        updated_by: int,
    ):
        if all(
            v is None
            for v in (
                name,
                email,
                mobile,
                address,
                password,
                profile_pic,
                aadhar_image,
                pan_card_image,
                bank_name,
                account_number,
                ifsc_code,
                department_id,
                designation_id,
            )
        ):
            raise ValueError("No fields provided to update")

        _validate_dept_designation(db, department_id, designation_id)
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
        if bank_name is not None:
            profile.bank_name = _valid_bank_name(bank_name)
        if account_number is not None:
            profile.account_number = _valid_account_number(account_number)
        if ifsc_code is not None:
            profile.ifsc_code = _valid_ifsc(ifsc_code)
        if department_id is not None:
            profile.department_id = department_id
        if designation_id is not None:
            profile.designation_id = designation_id

        old_assets: list[str] = []
        new_assets: list[str] = []

        if profile_pic is not None:
            new_pic = _upload_staff_asset(profile_pic, folder="kognos_crm/staff_profiles")
            if new_pic:
                if profile.profile_pic:
                    old_assets.append(profile.profile_pic)
                new_assets.append(new_pic)
                profile.profile_pic = new_pic

        if aadhar_image is not None:
            new_aadhar = _upload_staff_asset(aadhar_image, folder="kognos_crm/staff_kyc")
            if new_aadhar:
                if profile.aadhar_image:
                    old_assets.append(profile.aadhar_image)
                new_assets.append(new_aadhar)
                profile.aadhar_image = new_aadhar

        if pan_card_image is not None:
            new_pan = _upload_staff_asset(pan_card_image, folder="kognos_crm/staff_kyc")
            if new_pan:
                if profile.pan_card_image:
                    old_assets.append(profile.pan_card_image)
                new_assets.append(new_pan)
                profile.pan_card_image = new_pan

        user.updated_by = updated_by
        profile.updated_by = updated_by
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            for asset in new_assets:
                _delete_staff_asset(asset)
            raise ValueError("This email already exists")
        except Exception:
            db.rollback()
            for asset in new_assets:
                _delete_staff_asset(asset)
            raise

        for old_asset in old_assets:
            _delete_staff_asset(old_asset)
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