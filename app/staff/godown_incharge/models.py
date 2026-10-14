from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.auth.models import User
from app.core.base_model import AuditMixin
from app.core.database import Base
from app.staff.base_models import StaffProfileMixin


class GodownInchargeProfile(Base, AuditMixin, StaffProfileMixin):
    __tablename__ = "godown_incharge_profiles"

    id: Mapped[int] = mapped_column(primary_key=True)

    # Specific Godown Incharge columns go here (e.g. godown_number, capacity)

    user: Mapped["User"] = relationship()
