from app.staff.base_service import StaffService
from app.staff.hr.models import HRProfile

hr_service = StaffService(
    role_name="hr",
    profile_model=HRProfile,
    username_prefix="hr",
    label="HR",
)
