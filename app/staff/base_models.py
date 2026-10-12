from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, declared_attr, mapped_column


class StaffProfileMixin:
    mobile: Mapped[str] = mapped_column(String(15))
    address: Mapped[str] = mapped_column(String(255))
    profile_pic: Mapped[str | None] = mapped_column(String(255), nullable=True)

    @declared_attr
    def user_id(cls) -> Mapped[int]:
        # unique=True: ek user ka ek hi profile
        return mapped_column(ForeignKey("users.id"), unique=True)