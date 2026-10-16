from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.auth.models import User
from app.core.base_model import AuditMixin
from app.core.database import Base
from app.staff.base_models import StaffProfileMixin


class PackagingProfile(Base, AuditMixin, StaffProfileMixin):
    __tablename__ = "packaging_profiles"

    id: Mapped[int] = mapped_column(primary_key=True)

    # Specific Packaging columns can go here if needed in the future

    user: Mapped["User"] = relationship()
