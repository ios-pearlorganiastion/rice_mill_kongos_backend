from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.auth.models import User
from app.core.base_model import AuditMixin
from app.core.database import Base
from app.staff.base_models import StaffProfileMixin


class HRProfile(Base, AuditMixin, StaffProfileMixin):
    __tablename__ = "hr_profiles"

    id: Mapped[int] = mapped_column(primary_key=True)

    # HR ke extra columns yahan aayenge agar zaroorat ho

    user: Mapped["User"] = relationship()
