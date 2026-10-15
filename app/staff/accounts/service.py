from app.staff.accounts.models import AccountsProfile
from app.staff.base_service import StaffService

accounts_service = StaffService(
    role_name="accounts",
    profile_model=AccountsProfile,
    username_prefix="acc",
    label="Accounts",
)
