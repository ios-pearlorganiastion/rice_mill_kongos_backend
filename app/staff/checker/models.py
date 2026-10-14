from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.auth.models import User
from app.core.base_model import AuditMixin
from app.core.database import Base
from app.staff.base_models import StaffProfileMixin


class CheckerProfile(Base, AuditMixin, StaffProfileMixin):
    __tablename__ = "checker_profiles"

    id: Mapped[int] = mapped_column(primary_key=True)

    # Specific Checker columns go here (confirm with client)

    user: Mapped["User"] = relationship()