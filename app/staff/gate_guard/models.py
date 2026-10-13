from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.auth.models import User
from app.core.base_model import AuditMixin
from app.core.database import Base
from app.staff.base_models import StaffProfileMixin


class GateGuardProfile(Base, AuditMixin, StaffProfileMixin):
    __tablename__ = "gate_guard_profiles"

    id: Mapped[int] = mapped_column(primary_key=True)

    # Gate Guard ke specific columns yahan aayenge (e.g. gate_number, shift)

    user: Mapped["User"] = relationship()
