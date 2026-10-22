from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Numeric, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.auth.models import User
from app.core.base_model import AuditMixin
from app.core.database import Base
from app.staff.base_models import StaffProfileMixin
from app.staff.gate_guard.models import GateInwardEntry



class WeighbridgeProfile(Base, AuditMixin, StaffProfileMixin):
    __tablename__ = "weighbridge_profiles"

    id: Mapped[int] = mapped_column(primary_key=True)

    # Specific Weighbridge columns can go here if needed in the future

    user: Mapped["User"] = relationship()


class WeighmentRecord(Base, AuditMixin):
    __tablename__ = "weighment_records"

    id: Mapped[int] = mapped_column(primary_key=True)
    inward_id: Mapped[int] = mapped_column(
        ForeignKey("gate_inward_entries.id"), unique=True, index=True, nullable=False
    )
    gate_token: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)
    vehicle_number: Mapped[str] = mapped_column(String(20), index=True, nullable=False)

    # 1. Gross Weighment (Loaded Vehicle)
    gross_weight: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)  # in KG
    gross_date_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    gross_slip_number: Mapped[str] = mapped_column(String(50), unique=True, index=True, nullable=False)
    gross_operator_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    gross_manual_override: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    gross_remarks: Mapped[str | None] = mapped_column(Text, nullable=True)

    # 2. Tare Weighment (Empty Vehicle)
    tare_weight: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)  # in KG
    tare_date_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    tare_slip_number: Mapped[str | None] = mapped_column(String(50), unique=True, index=True, nullable=True)
    tare_operator_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    tare_manual_override: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    tare_remarks: Mapped[str | None] = mapped_column(Text, nullable=True)

    # 3. Calculated Net Weights
    net_weight_kg: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    net_weight_quintals: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    net_weight_mt: Mapped[Decimal | None] = mapped_column(Numeric(12, 3), nullable=True)

    # 4. Discrepancy Tracking against Gate Declared/Expected Quantity
    expected_weight_kg: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    weight_difference_kg: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    weight_difference_quintals: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    discrepancy_percentage: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)
    has_discrepancy: Mapped[bool] = mapped_column(Boolean, default=False, index=True, nullable=False)
    discrepancy_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    discrepancy_status: Mapped[str] = mapped_column(
        String(30), default="NONE", index=True, nullable=False
    )  # NONE, FLAGGED, APPROVED_BY_ADMIN, REJECTED
    discrepancy_reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    discrepancy_reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    discrepancy_review_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    # 5. Status
    status: Mapped[str] = mapped_column(
        String(30), default="GROSS_RECORDED", index=True, nullable=False
    )  # GROSS_RECORDED, TARE_RECORDED, COMPLETED, CANCELLED

    # Relationships
    gate_inward_entry = relationship("GateInwardEntry", backref="weighment_record")
    gross_operator: Mapped["User"] = relationship("User", foreign_keys=[gross_operator_id])
    tare_operator: Mapped["User | None"] = relationship("User", foreign_keys=[tare_operator_id])
    discrepancy_reviewer: Mapped["User | None"] = relationship("User", foreign_keys=[discrepancy_reviewed_by])

