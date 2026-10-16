from app.staff.base_service import StaffService
from app.staff.packaging.models import PackagingProfile

packaging_service = StaffService(
    role_name="packaging",
    profile_model=PackagingProfile,
    username_prefix="pkg",
    label="Packaging",
)
