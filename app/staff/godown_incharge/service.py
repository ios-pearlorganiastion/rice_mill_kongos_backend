from app.staff.base_service import StaffService
from app.staff.godown_incharge.models import GodownInchargeProfile

godown_incharge_service = StaffService(
    role_name="godown_incharge",
    profile_model=GodownInchargeProfile,
    username_prefix="gi",
    label="Godown Incharge",
)
