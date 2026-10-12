from app.staff.base_service import StaffService
from app.staff.checker.models import CheckerProfile

checker_service = StaffService(
    role_name="checker",
    profile_model=CheckerProfile,
    username_prefix="chk",
    label="Checker",
)