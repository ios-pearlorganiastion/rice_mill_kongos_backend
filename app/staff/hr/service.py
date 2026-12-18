from fastapi import UploadFile
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.auth.models import Role, User
from app.auth.service import _get_role_profile_model_map
from app.core.security import hash_password
from app.staff.base_service import StaffService, clean_optional, profile_fields, resolve_media_url
from app.staff.hr.models import Department, Designation, HRProfile
from app.staff.hr.schemas import (
    DepartmentCreate,
    DepartmentOut,
    DepartmentUpdate,
    DesignationCreate,
    DesignationOut,
    DesignationUpdate,
    MasterStaffListItem,
    RoleCreate,
    RoleOut,
    RoleUpdate,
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
        aadhar_image: UploadFile | None = None,
        pan_card_image: UploadFile | None = None,
    ) -> StaffHireOut:
        clean_role = data.role.strip().lower().replace("-", "_").replace(" ", "_")
        try:
            target_service = get_service_for_role(clean_role)
        except ValueError:
            target_service = None

        if target_service is not None:
            profile = target_service.register(
                db,
                name=data.name,
                mobile=data.mobile,
                address=data.address,
                email=clean_optional(data.email),
                password=clean_optional(data.password),
                profile_pic=profile_pic or clean_optional(data.profile_pic),
                aadhar_image=aadhar_image or clean_optional(data.aadhar_image),
                pan_card_image=pan_card_image or clean_optional(data.pan_card_image),
                bank_name=clean_optional(data.bank_name),
                account_number=clean_optional(data.account_number),
                ifsc_code=clean_optional(data.ifsc_code),
                department_id=data.department_id,
                designation_id=data.designation_id,
                created_by=created_by,
            )
            fields = profile_fields(profile)
            dept_name, desg_name = self._resolve_dept_desg_names(
                db, getattr(profile, "department_id", None), getattr(profile, "designation_id", None)
            )
            user = profile.user
            return StaffHireOut(
                id=fields["id"],
                name=fields["name"],
                email=fields["email"],
                mobile=fields["mobile"],
                address=fields["address"],
                profile_pic_url=fields["profile_pic_url"],
                aadhar_image_url=fields["aadhar_image_url"],
                pan_card_image_url=fields["pan_card_image_url"],
                bank_name=fields["bank_name"],
                account_number=fields["account_number"],
                ifsc_code=fields["ifsc_code"],
                department_id=getattr(profile, "department_id", None),
                department_name=dept_name,
                designation_id=getattr(profile, "designation_id", None),
                designation_name=desg_name,
                role=fields["role"],
                role_display=user.role.display_name if user and user.role else fields["role"],
                is_active=fields["is_active"],
            )

        # Support custom roles created via POST /staff/hr/roles
        role_row = db.query(Role).filter(Role.name == clean_role, Role.is_deleted.is_(False)).first()
        if not role_row or clean_role in ("owner", "admin"):
            raise ValueError(f"Role '{data.role}' not found. Add it via POST /staff/hr/roles first.")

        import uuid
        clean_email = clean_optional(data.email)
        if clean_email:
            clean_email = clean_email.lower()
            if db.query(User).filter(User.email == clean_email).first():
                raise ValueError("This email already exists")
        clean_mobile = data.mobile.strip()
        if db.query(User).filter(User.mobile == clean_mobile, User.is_deleted.is_(False)).first():
            raise ValueError("This mobile number already exists")

        raw_pwd = clean_optional(data.password) or uuid.uuid4().hex[:16]
        user = User(
            username=f"{clean_role[:8]}_{uuid.uuid4().hex[:10]}",
            full_name=data.name.strip(),
            email=clean_email,
            mobile=clean_mobile,
            password_hash=hash_password(raw_pwd),
            role_id=role_row.id,
            is_active=True,
            created_by=created_by,
            updated_by=created_by,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        dept_name, desg_name = self._resolve_dept_desg_names(db, data.department_id, data.designation_id)
        return StaffHireOut(
            id=user.id,
            name=user.full_name,
            email=user.email,
            mobile=user.mobile or clean_mobile,
            address=data.address.strip(),
            department_id=data.department_id,
            department_name=dept_name,
            designation_id=data.designation_id,
            designation_name=desg_name,
            role=role_row.name,
            role_display=role_row.display_name or role_row.name,
            is_active=user.is_active,
        )

    def _resolve_dept_desg_names(
        self, db: Session, department_id: int | None, designation_id: int | None
    ) -> tuple[str | None, str | None]:
        dept_name = None
        desg_name = None
        if department_id is not None:
            dept = db.get(Department, department_id)
            dept_name = dept.name if dept else None
        if designation_id is not None:
            desg = db.get(Designation, designation_id)
            desg_name = desg.name if desg else None
        return dept_name, desg_name

    def list_all_staff(
        self,
        db: Session,
        role_filter: str | None = None,
        status_filter: bool | None = None,
        search: str | None = None,
        department_id: int | None = None,
        designation_id: int | None = None,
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

        has_dept_filter = isinstance(department_id, int)
        has_desg_filter = isinstance(designation_id, int)
        total_all = q.count()
        users = (
            q.order_by(User.id.desc()).all()
            if (has_dept_filter or has_desg_filter)
            else q.order_by(User.id.desc()).offset(skip).limit(limit).all()
        )

        profile_model_map = _get_role_profile_model_map()
        dept_names = {d.id: d.name for d in db.query(Department).all()}
        desg_names = {g.id: g.name for g in db.query(Designation).all()}
        items: list[MasterStaffListItem] = []

        for u in users:
            role_name = u.role.name if u.role else "staff"
            role_disp = u.role.display_name if u.role else role_name
            addr = None
            pic = None
            aadhar_url = None
            pan_url = None
            bank_name = None
            account_number = None
            ifsc_code = None
            dept_id = None
            desg_id = None

            model_cls = profile_model_map.get(role_name)
            if model_cls:
                prof = (
                    db.query(model_cls)
                    .filter(model_cls.user_id == u.id, model_cls.is_deleted.is_(False))
                    .first()
                )
                if prof:
                    addr = getattr(prof, "address", None)
                    pic = resolve_media_url(getattr(prof, "profile_pic", None))
                    aadhar_url = resolve_media_url(getattr(prof, "aadhar_image", None))
                    pan_url = resolve_media_url(getattr(prof, "pan_card_image", None))
                    bank_name = getattr(prof, "bank_name", None)
                    account_number = getattr(prof, "account_number", None)
                    ifsc_code = getattr(prof, "ifsc_code", None)
                    dept_id = getattr(prof, "department_id", None)
                    desg_id = getattr(prof, "designation_id", None)

            if has_dept_filter and dept_id != department_id:
                continue
            if has_desg_filter and desg_id != designation_id:
                continue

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
                    aadhar_image_url=aadhar_url,
                    pan_card_image_url=pan_url,
                    bank_name=bank_name,
                    account_number=account_number,
                    ifsc_code=ifsc_code,
                    department_id=dept_id,
                    department_name=dept_names.get(dept_id) if dept_id is not None else None,
                    designation_id=desg_id,
                    designation_name=desg_names.get(desg_id) if desg_id is not None else None,
                    is_active=u.is_active,
                    created_at=u.created_at,
                )
            )

        if has_dept_filter or has_desg_filter:
            return items[skip : skip + limit], len(items)
        return items, total_all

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

    def _format_staff_detail(self, profile, db: Session | None = None) -> UniversalStaffDetailOut:
        user = profile.user
        role_name = user.role.name if user.role else "staff"
        role_disp = user.role.display_name if user.role else role_name
        dept_id = getattr(profile, "department_id", None)
        desg_id = getattr(profile, "designation_id", None)
        dept_name, desg_name = (
            self._resolve_dept_desg_names(db, dept_id, desg_id) if db is not None else (None, None)
        )
        return UniversalStaffDetailOut(
            user_id=user.id,
            name=user.full_name,
            username=user.username,
            role=role_name,
            role_display=role_disp,
            mobile=profile.mobile,
            email=user.email,
            address=getattr(profile, "address", None),
            profile_pic_url=resolve_media_url(getattr(profile, "profile_pic", None)),
            aadhar_image_url=resolve_media_url(getattr(profile, "aadhar_image", None)),
            pan_card_image_url=resolve_media_url(getattr(profile, "pan_card_image", None)),
            bank_name=getattr(profile, "bank_name", None),
            account_number=getattr(profile, "account_number", None),
            ifsc_code=getattr(profile, "ifsc_code", None),
            department_id=dept_id,
            department_name=dept_name,
            designation_id=desg_id,
            designation_name=desg_name,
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
        return self._format_staff_detail(profile, db=db)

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
        profile_pic: UploadFile | str | None = None,
        aadhar_image: UploadFile | str | None = None,
        pan_card_image: UploadFile | str | None = None,
        bank_name: str | None = None,
        account_number: str | None = None,
        ifsc_code: str | None = None,
        department_id: int | None = None,
        designation_id: int | None = None,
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
            aadhar_image=aadhar_image,
            pan_card_image=pan_card_image,
            bank_name=clean_optional(bank_name),
            account_number=clean_optional(account_number),
            ifsc_code=clean_optional(ifsc_code),
            department_id=department_id,
            designation_id=designation_id,
            updated_by=current_user.id,
        )
        return self._format_staff_detail(profile, db=db)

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

    # ---------------- Department & Designation Master Management ---------------- #

    def ensure_default_departments_and_designations(self, db: Session) -> None:
        if db.query(Department).count() == 0:
            default_depts = [
                ("Gate Security", "DEPT_GATE", "Truck entry/exit gate operations"),
                ("Weighbridge", "DEPT_WEIGH", "Gross and tare weighment operations"),
                ("Quality Control", "DEPT_QC", "Moisture, ratio, and grain quality inspection"),
                ("Godown & Milling", "DEPT_GODOWN", "Storage, unloading, and mill floor supervision"),
                ("Accounts", "DEPT_ACC", "Settlement, invoicing, and finance"),
                ("Human Resources", "DEPT_HR", "Manpower, attendance, and staff records"),
                ("Packaging", "DEPT_PACK", "Rice bagging and packaging"),
                ("Sales & Dispatch", "DEPT_SALES", "Order dispatch and outward logistics"),
            ]
            for name, code, desc in default_depts:
                db.add(Department(name=name, code=code, description=desc, is_active=True))
            db.commit()

        if db.query(Designation).count() == 0:
            dept_map = {d.code: d.id for d in db.query(Department).all()}
            default_desgs = [
                ("Security Guard", "DESG_GUARD", dept_map.get("DEPT_GATE")),
                ("Weighbridge Operator", "DESG_WB_OP", dept_map.get("DEPT_WEIGH")),
                ("Quality Inspector", "DESG_QC_INSP", dept_map.get("DEPT_QC")),
                ("Floor Supervisor", "DESG_SUP", dept_map.get("DEPT_GODOWN")),
                ("Godown Incharge", "DESG_GODOWN", dept_map.get("DEPT_GODOWN")),
                ("Accountant", "DESG_ACC", dept_map.get("DEPT_ACC")),
                ("HR Executive", "DESG_HR", dept_map.get("DEPT_HR")),
                ("Packaging Operator", "DESG_PACK", dept_map.get("DEPT_PACK")),
                ("Dispatch Incharge", "DESG_SALES", dept_map.get("DEPT_SALES")),
            ]
            for name, code, dept_id in default_desgs:
                db.add(Designation(name=name, code=code, department_id=dept_id, is_active=True))
            db.commit()

    def list_departments(self, db: Session, active_only: bool = False) -> list[DepartmentOut]:
        self.ensure_default_departments_and_designations(db)
        q = db.query(Department).filter(Department.is_deleted.is_(False))
        if active_only:
            q = q.filter(Department.is_active.is_(True))
        return [DepartmentOut.model_validate(d) for d in q.order_by(Department.name.asc()).all()]

    def create_department(self, db: Session, data: DepartmentCreate, user_id: int) -> DepartmentOut:
        name = data.name.strip()
        code = (data.code or f"DEPT_{name[:12]}").strip().upper().replace(" ", "_")
        clash = db.query(Department).filter(
            or_(func.lower(Department.name) == name.lower(), func.lower(Department.code) == code.lower()),
            Department.is_deleted.is_(False),
        ).first()
        if clash:
            raise ValueError(f"Department '{name}' or code '{code}' already exists.")
        dept = Department(name=name, code=code, description=clean_optional(data.description), is_active=True, created_by=user_id)
        db.add(dept)
        db.commit()
        db.refresh(dept)
        return DepartmentOut.model_validate(dept)

    def update_department(self, db: Session, dept_id: int, data: DepartmentUpdate, user_id: int) -> DepartmentOut:
        dept = db.query(Department).filter(Department.id == dept_id, Department.is_deleted.is_(False)).first()
        if not dept:
            raise LookupError(f"Department #{dept_id} not found.")
        if data.name is not None:
            dept.name = data.name.strip()
        if data.code is not None:
            dept.code = data.code.strip().upper().replace(" ", "_")
        if data.description is not None:
            dept.description = clean_optional(data.description)
        if data.is_active is not None:
            dept.is_active = data.is_active
        dept.updated_by = user_id
        db.commit()
        db.refresh(dept)
        return DepartmentOut.model_validate(dept)

    def delete_department(self, db: Session, dept_id: int, user_id: int) -> dict:
        dept = db.query(Department).filter(Department.id == dept_id, Department.is_deleted.is_(False)).first()
        if not dept:
            raise LookupError(f"Department #{dept_id} not found.")
        dept.is_deleted = True
        dept.is_active = False
        dept.updated_by = user_id
        db.commit()
        return {"detail": f"Department '{dept.name}' deleted successfully"}

    def _desg_out(self, d: Designation) -> DesignationOut:
        return DesignationOut(
            id=d.id,
            name=d.name,
            code=d.code,
            department_id=d.department_id,
            department_name=d.department.name if d.department else None,
            description=d.description,
            is_active=d.is_active,
            created_at=d.created_at,
        )

    def list_designations(
        self, db: Session, department_id: int | None = None, active_only: bool = False
    ) -> list[DesignationOut]:
        self.ensure_default_departments_and_designations(db)
        q = db.query(Designation).filter(Designation.is_deleted.is_(False))
        if department_id is not None:
            q = q.filter(Designation.department_id == department_id)
        if active_only:
            q = q.filter(Designation.is_active.is_(True))
        return [self._desg_out(d) for d in q.order_by(Designation.name.asc()).all()]

    def create_designation(self, db: Session, data: DesignationCreate, user_id: int) -> DesignationOut:
        if data.department_id is not None:
            dept = db.query(Department).filter(Department.id == data.department_id, Department.is_deleted.is_(False)).first()
            if not dept:
                raise ValueError(f"Department #{data.department_id} not found.")
        name = data.name.strip()
        code = (data.code or f"DESG_{name[:12]}").strip().upper().replace(" ", "_")
        clash = db.query(Designation).filter(
            or_(func.lower(Designation.name) == name.lower(), func.lower(Designation.code) == code.lower()),
            Designation.is_deleted.is_(False),
        ).first()
        if clash:
            raise ValueError(f"Designation '{name}' or code '{code}' already exists.")
        desg = Designation(
            name=name,
            code=code,
            department_id=data.department_id,
            description=clean_optional(data.description),
            is_active=True,
            created_by=user_id,
        )
        db.add(desg)
        db.commit()
        db.refresh(desg)
        return self._desg_out(desg)

    def update_designation(self, db: Session, desg_id: int, data: DesignationUpdate, user_id: int) -> DesignationOut:
        desg = db.query(Designation).filter(Designation.id == desg_id, Designation.is_deleted.is_(False)).first()
        if not desg:
            raise LookupError(f"Designation #{desg_id} not found.")
        if data.department_id is not None:
            dept = db.query(Department).filter(Department.id == data.department_id, Department.is_deleted.is_(False)).first()
            if not dept:
                raise ValueError(f"Department #{data.department_id} not found.")
            desg.department_id = data.department_id
        if data.name is not None:
            desg.name = data.name.strip()
        if data.code is not None:
            desg.code = data.code.strip().upper().replace(" ", "_")
        if data.description is not None:
            desg.description = clean_optional(data.description)
        if data.is_active is not None:
            desg.is_active = data.is_active
        desg.updated_by = user_id
        db.commit()
        db.refresh(desg)
        return self._desg_out(desg)

    def delete_designation(self, db: Session, desg_id: int, user_id: int) -> dict:
        desg = db.query(Designation).filter(Designation.id == desg_id, Designation.is_deleted.is_(False)).first()
        if not desg:
            raise LookupError(f"Designation #{desg_id} not found.")
        desg.is_deleted = True
        desg.is_active = False
        desg.updated_by = user_id
        db.commit()
        return {"detail": f"Designation '{desg.name}' deleted successfully"}

    # ---------------- Role Management (Admin / HR / Owner) ---------------- #

    SYSTEM_ROLES = [
        ("owner", "Owner / Super Admin"),
        ("admin", "Admin"),
        ("checker", "Superior / Checker"),
        ("accounts", "Accounts"),
        ("hr", "HR"),
        ("gate_guard", "Gate Guard"),
        ("godown_incharge", "Godown Incharge"),
        ("supervisor", "Supervisor"),
        ("packaging", "Packaging"),
        ("sales_dispatch_incharge", "Sales & Dispatch Incharge"),
        ("weighbridge", "Weighbridge Incharge"),
    ]

    def ensure_builtin_roles(self, db: Session) -> None:
        existing = {r.name: r for r in db.query(Role).all()}
        changed = False
        for rname, dname in self.SYSTEM_ROLES:
            if rname not in existing:
                db.add(Role(name=rname, display_name=dname))
                changed = True
            elif existing[rname].is_deleted:
                existing[rname].is_deleted = False
                changed = True
        if changed:
            db.commit()

    def _role_out(self, r: Role) -> RoleOut:
        sys_names = {n for n, _ in self.SYSTEM_ROLES}
        return RoleOut(
            id=r.id,
            name=r.name,
            display_name=r.display_name,
            is_system=r.name in sys_names,
            created_at=r.created_at,
        )

    def list_roles(self, db: Session) -> list[RoleOut]:
        self.ensure_builtin_roles(db)
        rows = db.query(Role).filter(Role.is_deleted.is_(False)).order_by(Role.id.asc()).all()
        return [self._role_out(r) for r in rows]

    def create_role(self, db: Session, data: RoleCreate, user_id: int) -> RoleOut:
        clean_name = data.name.strip().lower().replace("-", "_").replace(" ", "_")
        if not clean_name:
            raise ValueError("Role name cannot be empty")
        display = clean_optional(data.display_name) or clean_name.replace("_", " ").title()
        existing = db.query(Role).filter(Role.name == clean_name).first()
        if existing:
            if not existing.is_deleted:
                raise ValueError(f"Role '{clean_name}' already exists.")
            existing.is_deleted = False
            existing.display_name = display
            existing.updated_by = user_id
            db.commit()
            db.refresh(existing)
            return self._role_out(existing)

        role = Role(
            name=clean_name,
            display_name=display,
            created_by=user_id,
            updated_by=user_id,
        )
        db.add(role)
        db.commit()
        db.refresh(role)
        return self._role_out(role)

    def update_role(self, db: Session, role_id: int, data: RoleUpdate, user_id: int) -> RoleOut:
        role = db.query(Role).filter(Role.id == role_id, Role.is_deleted.is_(False)).first()
        if not role:
            raise LookupError(f"Role #{role_id} not found.")
        if data.display_name is not None:
            role.display_name = data.display_name.strip()
        role.updated_by = user_id
        db.commit()
        db.refresh(role)
        return self._role_out(role)

    def delete_role(self, db: Session, role_id: int, user_id: int) -> dict:
        role = db.query(Role).filter(Role.id == role_id, Role.is_deleted.is_(False)).first()
        if not role:
            raise LookupError(f"Role #{role_id} not found.")
        if role.name in {n for n, _ in self.SYSTEM_ROLES}:
            raise ValueError(f"Built-in system role '{role.name}' cannot be deleted.")
        active_users = db.query(User).filter(User.role_id == role.id, User.is_deleted.is_(False)).count()
        if active_users > 0:
            raise ValueError(f"Cannot delete role '{role.name}' because {active_users} active user(s) are assigned to it.")
        role.is_deleted = True
        role.updated_by = user_id
        db.commit()
        return {"detail": f"Role '{role.name}' deleted successfully"}


hr_management_service = HRManagementService()
