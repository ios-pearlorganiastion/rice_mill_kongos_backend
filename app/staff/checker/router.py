from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.auth.deps import require_roles
from app.auth.models import User
from app.core.database import get_db
from app.core.security import create_access_token
from app.staff.base_service import clean_optional, profile_fields
from app.staff.checker.models import CheckerProfile
from app.staff.checker.schemas import (
    CheckerLoginRequest,
    CheckerProfileOut,
    CheckerStatusRequest,
    CheckerTokenResponse,
)
from app.staff.checker.service import checker_service

router = APIRouter(prefix="/staff/checker", tags=["Staff - Checker"])


def _out(profile: CheckerProfile) -> CheckerProfileOut:
    return CheckerProfileOut(**profile_fields(profile))


def _not_found(e: Exception) -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


def _bad_request(e: Exception) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


# ---------- Create (Owner) ----------
@router.post("/register", response_model=CheckerProfileOut, status_code=status.HTTP_201_CREATED)
def register(
    name: str = Form(...),
    email: str = Form(...),
    password: str = Form(..., min_length=8, max_length=72),
    mobile: str = Form(...),
    address: str = Form(...),
    profile_pic: UploadFile | None = File(default=None),
    db: Session = Depends(get_db),
    owner: User = Depends(require_roles("owner")),
):
    if profile_pic is not None and not profile_pic.filename:
        profile_pic = None  # Swagger sometimes sends an empty file
    try:
        profile = checker_service.register(
            db,
            name=name,
            email=email,
            password=password,
            mobile=mobile,
            address=address,
            profile_pic=profile_pic,
            created_by=owner.id,
        )
    except ValueError as e:
        raise _bad_request(e)
    return _out(profile)


# ---------- Login (Checker) ----------
@router.post("/login", response_model=CheckerTokenResponse)
def login(data: CheckerLoginRequest, db: Session = Depends(get_db)):
    profile = checker_service.authenticate(db, data.email, data.password)
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
        )
    user = profile.user
    token = create_access_token(user.id, user.role.name)
    return CheckerTokenResponse(
        access_token=token,
        must_change_password=user.must_change_password,
        profile=_out(profile),
    )


# ---------- Checker profile ----------
@router.get("/me", response_model=CheckerProfileOut)
def me(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("checker")),
):
    try:
        return _out(checker_service.get(db, user.id))
    except LookupError as e:
        raise _not_found(e)


# ---------- List (Owner) ----------
@router.get("", response_model=list[CheckerProfileOut])
def list_all(
    db: Session = Depends(get_db),
    owner: User = Depends(require_roles("owner")),
):
    return [_out(p) for p in checker_service.list(db)]


# ---------- Get one, update, status, delete (Owner) ----------
@router.get("/{user_id}", response_model=CheckerProfileOut)
def get_one(
    user_id: int,
    db: Session = Depends(get_db),
    owner: User = Depends(require_roles("owner")),
):
    try:
        return _out(checker_service.get(db, user_id))
    except LookupError as e:
        raise _not_found(e)


@router.patch("/{user_id}", response_model=CheckerProfileOut)
def update(
    user_id: int,
    name: str | None = Form(default=None),
    email: str | None = Form(default=None),
    mobile: str | None = Form(default=None),
    address: str | None = Form(default=None),
    password: str | None = Form(default=None),
    profile_pic: UploadFile | None = File(default=None),
    db: Session = Depends(get_db),
    owner: User = Depends(require_roles("owner")),
):
    if profile_pic is not None and not profile_pic.filename:
        profile_pic = None
    try:
        profile = checker_service.update(
            db,
            user_id,
            name=clean_optional(name),
            email=clean_optional(email),
            mobile=clean_optional(mobile),
            address=clean_optional(address),
            password=clean_optional(password),
            profile_pic=profile_pic,
            updated_by=owner.id,
        )
    except LookupError as e:
        raise _not_found(e)
    except ValueError as e:
        raise _bad_request(e)
    return _out(profile)


@router.patch("/{user_id}/status", response_model=CheckerProfileOut)
def set_status(
    user_id: int,
    data: CheckerStatusRequest,
    db: Session = Depends(get_db),
    owner: User = Depends(require_roles("owner")),
):
    try:
        return _out(checker_service.set_active(db, user_id, data.is_active, owner.id))
    except LookupError as e:
        raise _not_found(e)


@router.delete("/{user_id}")
def remove(
    user_id: int,
    db: Session = Depends(get_db),
    owner: User = Depends(require_roles("owner")),
):
    try:
        checker_service.delete(db, user_id, deleted_by=owner.id)
    except LookupError as e:
        raise _not_found(e)
    return {"detail": "Checker deleted successfully"}