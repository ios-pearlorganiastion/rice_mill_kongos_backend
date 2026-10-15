from app.staff.base_service import StaffService
from app.staff.sales_dispatch_incharge.models import SalesDispatchInchargeProfile

sales_dispatch_incharge_service = StaffService(
    role_name="sales_dispatch_incharge",
    profile_model=SalesDispatchInchargeProfile,
    username_prefix="sdi",
    label="Sales & Dispatch Incharge",
)
