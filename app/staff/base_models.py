from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.orm import Mapped, declared_attr, mapped_column


class StaffProfileMixin:
    mobile: Mapped[str] = mapped_column(String(15), index=True)
    address: Mapped[str] = mapped_column(String(255))
    profile_pic: Mapped[str | None] = mapped_column(Text, nullable=True)
    aadhar_image: Mapped[str | None] = mapped_column(Text, nullable=True)
    pan_card_image: Mapped[str | None] = mapped_column(Text, nullable=True)
    bank_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    account_number: Mapped[str | None] = mapped_column(String(50), nullable=True)
    ifsc_code: Mapped[str | None] = mapped_column(String(20), nullable=True)
    otp: Mapped[str | None] = mapped_column(String(10), nullable=True, default="123456")

    @declared_attr
    def department_id(cls) -> Mapped[int | None]:
        return mapped_column(ForeignKey("departments.id"), nullable=True, index=True)

    @declared_attr
    def designation_id(cls) -> Mapped[int | None]:
        return mapped_column(ForeignKey("designations.id"), nullable=True, index=True)

    @declared_attr
    def user_id(cls) -> Mapped[int]:
        # unique=True: one profile per user
        return mapped_column(ForeignKey("users.id"), unique=True)