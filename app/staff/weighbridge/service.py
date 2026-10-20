from app.staff.base_service import StaffService
from app.staff.weighbridge.models import WeighbridgeProfile

weighbridge_service = StaffService(
    role_name="weighbridge",
    profile_model=WeighbridgeProfile,
    username_prefix="wb",
    label="Weighbridge",
)
