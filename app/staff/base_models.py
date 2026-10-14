from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, declared_attr, mapped_column


class StaffProfileMixin:
    mobile: Mapped[str] = mapped_column(String(15), index=True)
    address: Mapped[str] = mapped_column(String(255))
    profile_pic: Mapped[str | None] = mapped_column(String(255), nullable=True)
    otp: Mapped[str | None] = mapped_column(String(10), nullable=True, default="123456")

    @declared_attr
    def user_id(cls) -> Mapped[int]:
        # unique=True: one profile per user
        return mapped_column(ForeignKey("users.id"), unique=True)