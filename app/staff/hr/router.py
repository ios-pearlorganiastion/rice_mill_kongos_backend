from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.auth.deps import require_roles
from app.auth.models import User
from app.core.database import get_db
from app.staff.base_schemas import StaffStatusRequest
from app.staff.base_service import clean_optional, profile_fields
from app.staff.hr.models import HRProfile
from app.staff.hr.schemas import (
    DepartmentCreate,
    DepartmentOut,
    DepartmentUpdate,
    DesignationCreate,
    DesignationOut,
    DesignationUpdate,
    HRProfileOut,
    HRStatusRequest,
    MasterStaffListItem,
    RoleCreate,
    RoleOut,
    RoleUpdate,
    StaffHireCreate,
    StaffHireOut,
    StaffMappingUpdate,
    StaffUpdateJson,
    UniversalStaffDetailOut,
    UniversalStaffStatusOut,
)
from app.staff.hr.service import hr_management_service, hr_service

router = APIRouter(prefix="/staff/hr", tags=["Staff - HR"])


def _out(profile: HRProfile) -> HRProfileOut:
    return HRProfileOut(**profile_fields(profile))


def _not_found(e: Exception) -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


def _bad_request(e: Exception) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


# ========================================================
# Centralized HR Hiring & Staff Management
# ========================================================

@router.post("/hire", response_model=StaffHireOut, status_code=status.HTTP_201_CREATED)
def hire_employee(
    role: str = Form(..., description="Role key: weighbridge, gate_guard, supervisor, godown_incharge, checker, accounts, packaging, sales_dispatch_incharge"),
    name: str = Form(...),
    mobile: str = Form(...),
    address: str = Form(...),
    email: str | None = Form(default=None),
    password: str | None = Form(default=None),
    bank_name: str | None = Form(default=None),
    account_number: str | None = Form(default=None),
    ifsc_code: str | None = Form(default=None),
    department_id: int | None = Form(default=None),
    designation_id: int | None = Form(default=None),
    profile_pic: UploadFile | None = File(default=None),
    aadhar_image: UploadFile | None = File(default=None),
    pan_card_image: UploadFile | None = File(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("owner", "admin", "hr")),
):
    """
    Centralized hiring endpoint for HR/Owner/Admin (Multipart Form).
    Auto-provisions user account, role profile, KYC images (Cloudinary), and bank details.
    """
    if profile_pic is not None and not profile_pic.filename:
        profile_pic = None
    if aadhar_image is not None and not aadhar_image.filename:
        aadhar_image = None
    if pan_card_image is not None and not pan_card_image.filename:
        pan_card_image = None
    data = StaffHireCreate(
        role=role,
        name=name,
        mobile=mobile,
        address=address,
        email=clean_optional(email),
        password=clean_optional(password),
        bank_name=clean_optional(bank_name),
        account_number=clean_optional(account_number),
        ifsc_code=clean_optional(ifsc_code),
        department_id=department_id if isinstance(department_id, int) else None,
        designation_id=designation_id if isinstance(designation_id, int) else None,
    )
    try:
        return hr_management_service.hire_staff(
            db,
            data,
            profile_pic,
            current_user.id,
            aadhar_image=aadhar_image,
            pan_card_image=pan_card_image,
        )
    except ValueError as e:
        raise _bad_request(e)


@router.post("/hire-json", response_model=StaffHireOut, status_code=status.HTTP_201_CREATED)
def hire_employee_json(
    data: StaffHireCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("owner", "admin", "hr")),
):
    """
    Centralized hiring endpoint for HR/Owner/Admin (JSON payload).
    """
    try:
        return hr_management_service.hire_staff(db, data, None, current_user.id)
    except ValueError as e:
        raise _bad_request(e)


@router.get("/all")
def list_all_employees(
    role: str | None = Query(default=None, description="Filter by role name e.g. weighbridge, gate_guard, supervisor"),
    is_active: bool | None = Query(default=None, description="Filter by active status"),
    search: str | None = Query(default=None, description="Search by name, mobile, email, username"),
    department_id: int | None = Query(default=None, description="Filter by Department ID"),
    designation_id: int | None = Query(default=None, description="Filter by Designation ID"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("owner", "admin", "hr")),
):
    """
    Master list of all staff across all departments for HR management.
    """
    items, total = hr_management_service.list_all_staff(
        db,
        role_filter=role,
        status_filter=is_active,
        search=search,
        department_id=department_id,
        designation_id=designation_id,
        skip=skip,
        limit=limit,
    )
    return {"total": total, "items": items}


# ---------- Department Master CRUD (HR, Admin, Owner) ----------
@router.get("/departments", response_model=list[DepartmentOut])
def list_departments(
    active_only: bool = Query(default=False),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("owner", "admin", "hr")),
):
    return hr_management_service.list_departments(db, active_only=active_only)


@router.post("/departments", response_model=DepartmentOut, status_code=status.HTTP_201_CREATED)
def create_department(
    data: DepartmentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("owner", "admin", "hr")),
):
    try:
        return hr_management_service.create_department(db, data, current_user.id)
    except ValueError as e:
        raise _bad_request(e)


@router.patch("/departments/{dept_id}", response_model=DepartmentOut)
def update_department(
    dept_id: int,
    data: DepartmentUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("owner", "admin", "hr")),
):
    try:
        return hr_management_service.update_department(db, dept_id, data, current_user.id)
    except LookupError as e:
        raise _not_found(e)
    except ValueError as e:
        raise _bad_request(e)


@router.delete("/departments/{dept_id}")
def delete_department(
    dept_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("owner", "admin", "hr")),
):
    try:
        return hr_management_service.delete_department(db, dept_id, current_user.id)
    except LookupError as e:
        raise _not_found(e)


# ---------- Designation Master CRUD (HR, Admin, Owner) ----------
@router.get("/designations", response_model=list[DesignationOut])
def list_designations(
    department_id: int | None = Query(default=None, description="Optional filter by Department ID"),
    active_only: bool = Query(default=False),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("owner", "admin", "hr")),
):
    return hr_management_service.list_designations(db, department_id=department_id, active_only=active_only)


@router.post("/designations", response_model=DesignationOut, status_code=status.HTTP_201_CREATED)
def create_designation(
    data: DesignationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("owner", "admin", "hr")),
):
    try:
        return hr_management_service.create_designation(db, data, current_user.id)
    except ValueError as e:
        raise _bad_request(e)


@router.patch("/designations/{desg_id}", response_model=DesignationOut)
def update_designation(
    desg_id: int,
    data: DesignationUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("owner", "admin", "hr")),
):
    try:
        return hr_management_service.update_designation(db, desg_id, data, current_user.id)
    except LookupError as e:
        raise _not_found(e)
    except ValueError as e:
        raise _bad_request(e)


@router.delete("/designations/{desg_id}")
def delete_designation(
    desg_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("owner", "admin", "hr")),
):
    try:
        return hr_management_service.delete_designation(db, desg_id, current_user.id)
    except LookupError as e:
        raise _not_found(e)


# ---------- Roles Management (Admin / HR / Owner) ----------
@router.get("/roles", response_model=list[RoleOut])
def list_roles(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("owner", "admin", "hr")),
):
    """List all active roles (auto-ensures built-in system roles like supervisor exist)."""
    return hr_management_service.list_roles(db)


@router.post("/roles", response_model=RoleOut, status_code=status.HTTP_201_CREATED)
def create_role(
    data: RoleCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("owner", "admin", "hr")),
):
    """Add a new role (accessible to Admin, HR, and Owner) and make it applicable for hiring."""
    try:
        return hr_management_service.create_role(db, data, current_user.id)
    except ValueError as e:
        raise _bad_request(e)


@router.patch("/roles/{role_id}", response_model=RoleOut)
def update_role(
    role_id: int,
    data: RoleUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("owner", "admin", "hr")),
):
    try:
        return hr_management_service.update_role(db, role_id, data, current_user.id)
    except LookupError as e:
        raise _not_found(e)
    except ValueError as e:
        raise _bad_request(e)


@router.delete("/roles/{role_id}")
def delete_role(
    role_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("owner", "admin", "hr")),
):
    try:
        return hr_management_service.delete_role(db, role_id, current_user.id)
    except LookupError as e:
        raise _not_found(e)
    except ValueError as e:
        raise _bad_request(e)


@router.patch("/status/{user_id}", response_model=UniversalStaffStatusOut)
def toggle_staff_status(
    user_id: int,
    data: StaffStatusRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("owner", "admin", "hr")),
):
    """
    Universal Single Status Toggle (Kill-Switch) for HR, Admin, and Owner.
    Activates or deactivates any staff member across all 8 mill roles by user_id.
    """
    try:
        return hr_management_service.set_staff_status(
            db=db,
            user_id=user_id,
            is_active=data.is_active,
            updated_by=current_user.id,
        )
    except LookupError as e:
        raise _not_found(e)
    except ValueError as e:
        raise _bad_request(e)


# ---------- Create (Owner) ----------
@router.post("/register", response_model=HRProfileOut, status_code=status.HTTP_201_CREATED)
def register(
    name: str = Form(...),
    mobile: str = Form(...),
    address: str = Form(...),
    email: str | None = Form(default=None),
    profile_pic: UploadFile | None = File(default=None),
    db: Session = Depends(get_db),
    owner: User = Depends(require_roles("owner")),
):
    if profile_pic is not None and not profile_pic.filename:
        profile_pic = None
    try:
        profile = hr_service.register(
            db,
            name=name,
            mobile=mobile,
            address=address,
            email=clean_optional(email),
            profile_pic=profile_pic,
            created_by=owner.id,
        )
    except ValueError as e:
        raise _bad_request(e)
    return _out(profile)


# ---------- HR profile ----------
@router.get("/me", response_model=HRProfileOut)
def me(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("hr")),
):
    try:
        return _out(hr_service.get(db, user.id))
    except LookupError as e:
        raise _not_found(e)


# ---------- List All (Owner) ----------
@router.get("", response_model=list[HRProfileOut])
def list_all(
    db: Session = Depends(get_db),
    owner: User = Depends(require_roles("owner")),
):
    return [_out(p) for p in hr_service.list(db)]


# ---------- Universal Get one, update, status, delete (Owner / Admin / HR) ----------
@router.get("/{user_id}", response_model=UniversalStaffDetailOut)
def get_one(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("owner", "admin", "hr")),
):
    """
    Universal Get Staff by ID.
    Fetches full profile details for any employee across all 8 mill roles.
    """
    try:
        return hr_management_service.get_staff(db, user_id)
    except LookupError as e:
        raise _not_found(e)


@router.patch("/{user_id}", response_model=UniversalStaffDetailOut)
def update_staff_json(
    user_id: int,
    data: StaffUpdateJson,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("owner", "admin", "hr")),
):
    """
    Universal Update Staff (JSON payload).
    Updates name, mobile, email, address, password, KYC images (Cloudinary), or bank details.
    """
    try:
        return hr_management_service.update_staff(
            db,
            user_id,
            current_user,
            name=data.name,
            email=data.email,
            mobile=data.mobile,
            address=data.address,
            password=data.password,
            profile_pic=clean_optional(data.profile_pic),
            aadhar_image=clean_optional(data.aadhar_image),
            pan_card_image=clean_optional(data.pan_card_image),
            bank_name=data.bank_name,
            account_number=data.account_number,
            ifsc_code=data.ifsc_code,
            department_id=data.department_id,
            designation_id=data.designation_id,
        )
    except LookupError as e:
        raise _not_found(e)
    except ValueError as e:
        raise _bad_request(e)


@router.put("/{user_id}", response_model=UniversalStaffDetailOut)
def update_staff_put(
    user_id: int,
    data: StaffUpdateJson,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("owner", "admin", "hr")),
):
    return update_staff_json(user_id=user_id, data=data, db=db, current_user=current_user)


@router.patch("/{user_id}/form", response_model=UniversalStaffDetailOut)
def update_staff_form(
    user_id: int,
    name: str | None = Form(default=None),
    email: str | None = Form(default=None),
    mobile: str | None = Form(default=None),
    address: str | None = Form(default=None),
    password: str | None = Form(default=None),
    bank_name: str | None = Form(default=None),
    account_number: str | None = Form(default=None),
    ifsc_code: str | None = Form(default=None),
    department_id: int | None = Form(default=None),
    designation_id: int | None = Form(default=None),
    profile_pic: UploadFile | None = File(default=None),
    aadhar_image: UploadFile | None = File(default=None),
    pan_card_image: UploadFile | None = File(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("owner", "admin", "hr")),
):
    """
    Universal Update Staff (Multipart Form with optional profile, Aadhar, PAN photos & bank details).
    """
    if profile_pic is not None and not profile_pic.filename:
        profile_pic = None
    if aadhar_image is not None and not aadhar_image.filename:
        aadhar_image = None
    if pan_card_image is not None and not pan_card_image.filename:
        pan_card_image = None
    try:
        return hr_management_service.update_staff(
            db,
            user_id,
            current_user,
            name=name,
            email=email,
            mobile=mobile,
            address=address,
            password=password,
            profile_pic=profile_pic,
            aadhar_image=aadhar_image,
            pan_card_image=pan_card_image,
            bank_name=bank_name,
            account_number=account_number,
            ifsc_code=ifsc_code,
            department_id=department_id if isinstance(department_id, int) else None,
            designation_id=designation_id if isinstance(designation_id, int) else None,
        )
    except LookupError as e:
        raise _not_found(e)
    except ValueError as e:
        raise _bad_request(e)


@router.patch("/{user_id}/mapping", response_model=UniversalStaffDetailOut)
def map_staff_department_designation(
    user_id: int,
    data: StaffMappingUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("owner", "admin", "hr")),
):
    """
    Quickly assign/update Department and Designation for any staff member.
    """
    try:
        return hr_management_service.update_staff(
            db,
            user_id,
            current_user,
            department_id=data.department_id,
            designation_id=data.designation_id,
        )
    except LookupError as e:
        raise _not_found(e)
    except ValueError as e:
        raise _bad_request(e)


@router.patch("/{user_id}/status", response_model=UniversalStaffStatusOut)
def set_status_alias(
    user_id: int,
    data: StaffStatusRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("owner", "admin", "hr")),
):
    """
    Universal Single Status Toggle (Alias for /status/{user_id}).
    """
    try:
        return hr_management_service.set_staff_status(
            db=db,
            user_id=user_id,
            is_active=data.is_active,
            updated_by=current_user.id,
        )
    except LookupError as e:
        raise _not_found(e)
    except ValueError as e:
        raise _bad_request(e)


@router.delete("/{user_id}")
def remove(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("owner", "admin", "hr")),
):
    """
    Universal Delete Staff for HR, Admin, and Owner.
    Soft-deletes employee across any mill role and revokes access.
    """
    try:
        return hr_management_service.delete_staff(db, user_id, current_user)
    except LookupError as e:
        raise _not_found(e)
    except ValueError as e:
        raise _bad_request(e)
