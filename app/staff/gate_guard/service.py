from app.staff.base_service import StaffService
from app.staff.gate_guard.models import GateGuardProfile

gate_guard_service = StaffService(
    role_name="gate_guard",
    profile_model=GateGuardProfile,
    username_prefix="gg",
    label="Gate Guard",
)
