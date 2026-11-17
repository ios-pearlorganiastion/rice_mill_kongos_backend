from app.staff.base_service import StaffService
from app.staff.supervisor.models import SupervisorProfile

supervisor_service = StaffService(
    role_name="supervisor",
    profile_model=SupervisorProfile,
    username_prefix="sp",
    label="Supervisor",
)
