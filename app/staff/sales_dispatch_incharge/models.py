from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.auth.models import User
from app.core.base_model import AuditMixin
from app.core.database import Base
from app.staff.base_models import StaffProfileMixin


class SalesDispatchInchargeProfile(Base, AuditMixin, StaffProfileMixin):
    __tablename__ = "sales_dispatch_incharge_profiles"

    id: Mapped[int] = mapped_column(primary_key=True)

    # Specific Sales & Dispatch Incharge columns can go here if needed

    user: Mapped["User"] = relationship()
