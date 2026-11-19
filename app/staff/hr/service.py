from fastapi import UploadFile
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.auth.models import Role, User
from app.auth.service import _get_role_profile_model_map
from app.staff.base_service import StaffService, clean_optional, profile_fields
from app.staff.hr.models import HRProfile
from app.staff.hr.schemas import (
    MasterStaffListItem,
    StaffHireCreate,
    StaffHireOut,
    UniversalStaffDetailOut,
    UniversalStaffStatusOut,
)

hr_service = StaffService(
    role_name="hr",
    profile_model=HRProfile,
    username_prefix="hr",
    label="HR",
)


def get_service_for_role(role_name: str) -> StaffService:
    from app.staff.accounts.service import accounts_service
    from app.staff.checker.service import checker_service
    from app.staff.gate_guard.service import gate_guard_service
    from app.staff.godown_incharge.service import godown_incharge_service
    from app.staff.packaging.service import packaging_service
    from app.staff.sales_dispatch_incharge.service import sales_dispatch_incharge_service
    from app.staff.supervisor.service import supervisor_service
    from app.staff.weighbridge.service import weighbridge_service

    clean = role_name.strip().lower().replace("-", "_").replace(" ", "_")
    mapping = {
        "accounts": accounts_service,
        "checker": checker_service,
        "gate_guard": gate_guard_service,
        "godown_incharge": godown_incharge_service,
        "hr": hr_service,
        "packaging": packaging_service,
        "sales_dispatch_incharge": sales_dispatch_incharge_service,
        "sales_dispatch": sales_dispatch_incharge_service,
        "supervisor": supervisor_service,
        "weighbridge": weighbridge_service,
    }
    if clean not in mapping:
        valid = ", ".join([k for k in mapping.keys() if k != "sales_dispatch"])
        raise ValueError(f"Invalid staff role '{role_name}'. Allowed roles are: {valid}")
    return mapping[clean]


class HRManagementService:
    def hire_staff(
        self,
        db: Session,
        data: StaffHireCreate,
        profile_pic: UploadFile | None,
        created_by: int,
    ) -> StaffHireOut:
        target_service = get_service_for_role(data.role)
        profile = target_service.register(
            db,
            name=data.name,
            mobile=data.mobile,
            address=data.address,
            email=clean_optional(data.email),
            password=clean_optional(data.password),
            profile_pic=profile_pic,
            created_by=created_by,
        )
        fields = profile_fields(profile)
        user = profile.user
        return StaffHireOut(
            id=fields["id"],
            name=fields["name"],
            email=fields["email"],
            mobile=fields["mobile"],
            address=fields["address"],
            profile_pic_url=fields["profile_pic_url"],
            role=fields["role"],
            role_display=user.role.display_name if user and user.role else fields["role"],
            is_active=fields["is_active"],
        )

    def list_all_staff(
        self,
        db: Session,
        role_filter: str | None = None,
        status_filter: bool | None = None,
        search: str | None = None,
        skip: int = 0,
        limit: int = 100,
    ) -> tuple[list[MasterStaffListItem], int]:
        q = db.query(User).join(Role, User.role_id == Role.id).filter(User.is_deleted.is_(False))

        if role_filter and isinstance(role_filter, str):
            clean_rf = role_filter.strip().lower().replace("-", "_").replace(" ", "_")
            q = q.filter(Role.name == clean_rf)

        if status_filter is not None and isinstance(status_filter, bool):
            q = q.filter(User.is_active == status_filter)

        if search and isinstance(search, str):
            s = f"%{search.strip()}%"
            q = q.filter(
                or_(
                    User.full_name.ilike(s),
                    User.mobile.ilike(s),
                    User.email.ilike(s),
                    User.username.ilike(s),
                    Role.display_name.ilike(s),
                )
            )

        total = q.count()
        users = q.order_by(User.id.desc()).offset(skip).limit(limit).all()

        profile_model_map = _get_role_profile_model_map()
        items: list[MasterStaffListItem] = []

        for u in users:
            role_name = u.role.name if u.role else "staff"
            role_disp = u.role.display_name if u.role else role_name
            addr = None
            pic = None

            model_cls = profile_model_map.get(role_name)
            if model_cls:
                prof = (
                    db.query(model_cls)
                    .filter(model_cls.user_id == u.id, model_cls.is_deleted.is_(False))
                    .first()
                )
                if prof:
                    addr = getattr(prof, "address", None)
                    p_pic = getattr(prof, "profile_pic", None)
                    pic = f"/media/{p_pic}" if p_pic else None

            items.append(
                MasterStaffListItem(
                    user_id=u.id,
                    username=u.username,
                    full_name=u.full_name,
                    role=role_name,
                    role_display=role_disp,
                    mobile=u.mobile,
                    email=u.email,
                    address=addr,
                    profile_pic_url=pic,
                    is_active=u.is_active,
                    created_at=u.created_at,
                )
            )

        return items, total

    def set_staff_status(
        self,
        db: Session,
        user_id: int,
        is_active: bool,
        updated_by: int,
    ) -> UniversalStaffStatusOut:
        user = db.query(User).filter(User.id == user_id, User.is_deleted.is_(False)).first()
        if not user:
            raise LookupError(f"Staff member with user_id {user_id} not found")

        role_name = user.role.name if user.role else "staff"
        role_disp = user.role.display_name if user.role else role_name

        # Update core user status
        user.is_active = is_active
        user.updated_by = updated_by

        # Update role profile status if profile model exists
        profile_model_map = _get_role_profile_model_map()
        model_cls = profile_model_map.get(role_name)
        if model_cls:
            prof = (
                db.query(model_cls)
                .filter(model_cls.user_id == user.id, model_cls.is_deleted.is_(False))
                .first()
            )
            if prof:
                if hasattr(prof, "is_active"):
                    prof.is_active = is_active
                if hasattr(prof, "updated_by"):
                    prof.updated_by = updated_by

        db.commit()
        db.refresh(user)

        action_word = "reactivated" if is_active else "deactivated"
        detail_msg = f"Staff member '{user.full_name}' ({role_disp}) has been successfully {action_word}."

        return UniversalStaffStatusOut(
            user_id=user.id,
            name=user.full_name,
            username=user.username,
            role=role_name,
            role_display=role_disp,
            mobile=user.mobile,
            email=user.email,
            is_active=user.is_active,
            detail=detail_msg,
        )

    def _format_staff_detail(self, profile) -> UniversalStaffDetailOut:
        user = profile.user
        role_name = user.role.name if user.role else "staff"
        role_disp = user.role.display_name if user.role else role_name
        pic_url = f"/media/{profile.profile_pic}" if getattr(profile, "profile_pic", None) else None
        return UniversalStaffDetailOut(
            user_id=user.id,
            name=user.full_name,
            username=user.username,
            role=role_name,
            role_display=role_disp,
            mobile=profile.mobile,
            email=user.email,
            address=getattr(profile, "address", None),
            profile_pic_url=pic_url,
            is_active=user.is_active,
            created_at=user.created_at,
            updated_at=user.updated_at,
        )

    def get_staff(self, db: Session, user_id: int) -> UniversalStaffDetailOut:
        user = db.query(User).filter(User.id == user_id, User.is_deleted.is_(False)).first()
        if not user:
            raise LookupError(f"Staff member with user_id {user_id} not found")

        role_name = user.role.name if user.role else "staff"
        target_service = get_service_for_role(role_name)
        profile = target_service.get(db, user_id)
        return self._format_staff_detail(profile)

    def update_staff(
        self,
        db: Session,
        user_id: int,
        current_user: User,
        *,
        name: str | None = None,
        email: str | None = None,
        mobile: str | None = None,
        address: str | None = None,
        password: str | None = None,
        profile_pic: UploadFile | None = None,
    ) -> UniversalStaffDetailOut:
        user = db.query(User).filter(User.id == user_id, User.is_deleted.is_(False)).first()
        if not user:
            raise LookupError(f"Staff member with user_id {user_id} not found")

        role_name = user.role.name if user.role else "staff"
        if role_name in ("owner", "admin") and current_user.role.name not in ("owner", "admin"):
            raise ValueError("HR cannot modify Owner or Admin accounts")

        target_service = get_service_for_role(role_name)
        profile = target_service.update(
            db,
            user_id,
            name=clean_optional(name),
            email=clean_optional(email),
            mobile=clean_optional(mobile),
            address=clean_optional(address),
            password=clean_optional(password),
            profile_pic=profile_pic,
            updated_by=current_user.id,
        )
        return self._format_staff_detail(profile)

    def delete_staff(self, db: Session, user_id: int, current_user: User) -> dict:
        user = db.query(User).filter(User.id == user_id, User.is_deleted.is_(False)).first()
        if not user:
            raise LookupError(f"Staff member with user_id {user_id} not found")

        role_name = user.role.name if user.role else "staff"
        if role_name in ("owner", "admin"):
            raise ValueError("Owner and Admin accounts cannot be deleted by HR")

        if user.id == current_user.id:
            raise ValueError("You cannot delete your own account")

        user_name = user.full_name
        role_disp = user.role.display_name if user.role else role_name

        target_service = get_service_for_role(role_name)
        target_service.delete(db, user_id, deleted_by=current_user.id)
        return {"detail": f"Staff member '{user_name}' ({role_disp}) deleted successfully"}


hr_management_service = HRManagementService()
