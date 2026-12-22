from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Numeric, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.auth.models import User
from app.core.base_model import AuditMixin
from app.core.database import Base
from app.staff.base_models import StaffProfileMixin


class GateGuardProfile(Base, AuditMixin, StaffProfileMixin):
    __tablename__ = "gate_guard_profiles"

    id: Mapped[int] = mapped_column(primary_key=True)

    # Specific Gate Guard columns go here (e.g. gate_number, shift)

    user: Mapped["User"] = relationship()


class GateInwardEntry(Base, AuditMixin):
    __tablename__ = "gate_inward_entries"

    id: Mapped[int] = mapped_column(primary_key=True)
    gate_token: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)
    arrival_date_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True, nullable=False
    )

    # Procurement Channel (Govt Tender vs Private Vendor)
    procurement_channel: Mapped[str] = mapped_column(String(50), default="Government Tender", nullable=False)
    mandi_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    tender_number: Mapped[str | None] = mapped_column(String(100), nullable=True)
    unit_price: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    private_procurement_details: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Vehicle and Transporter Details
    vehicle_number: Mapped[str] = mapped_column(String(20), index=True, nullable=False)
    driver_name: Mapped[str] = mapped_column(String(100), default="Driver", nullable=False)
    driver_mobile: Mapped[str] = mapped_column(String(15), default="", nullable=False)
    transporter_name: Mapped[str] = mapped_column(String(150), default="", nullable=False)

    # Material Information
    material_type: Mapped[str] = mapped_column(String(50), default="Paddy", nullable=False)
    material_type_other: Mapped[str | None] = mapped_column(String(100), nullable=True)

    # Source / Vendor Information
    farmer_party_id: Mapped[int | None] = mapped_column(
        ForeignKey("party_accounts.id", ondelete="SET NULL"), index=True, nullable=True
    )
    source_type: Mapped[str] = mapped_column(String(50), default="Supplier", nullable=False)
    source_name: Mapped[str] = mapped_column(String(150), default="", nullable=False)
    source_location: Mapped[str] = mapped_column(String(255), default="", nullable=False)

    # Documentation & Reference
    reference_number: Mapped[str | None] = mapped_column(String(100), nullable=True)  # PO / Govt Allocation / Transfer Ref
    challan_number: Mapped[str | None] = mapped_column(String(100), nullable=True)  # Supplier challan / dispatch doc

    # Quantities
    expected_quantity: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    expected_quantity_unit: Mapped[str] = mapped_column(String(20), default="Quintals", nullable=False)
    expected_bags: Mapped[int | None] = mapped_column(nullable=True)

    # Lifecycle & Status
    status: Mapped[str] = mapped_column(String(30), default="REGISTERED", index=True, nullable=False)
    remarks: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Gate Verification Tracking (Step 2)
    gate_entry_date_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    gate_verified_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)

    # Supervisor Mandi Tracking (Step 3)
    mandi_updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    mandi_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Cancellation audit
    cancellation_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)

    cancelled_by_user: Mapped["User | None"] = relationship("User", foreign_keys=[cancelled_by])
    gate_verified_by_user: Mapped["User | None"] = relationship("User", foreign_keys=[gate_verified_by])
    mandi_updated_by_user: Mapped["User | None"] = relationship("User", foreign_keys=[mandi_updated_by])


class Vehicle(Base, AuditMixin):
    __tablename__ = "vehicles"

    id: Mapped[int] = mapped_column(primary_key=True)
    vehicle_number: Mapped[str] = mapped_column(String(20), unique=True, index=True, nullable=False)
    vehicle_type: Mapped[str] = mapped_column(String(50), default="Truck", nullable=False)
    transporter_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    default_driver_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    default_driver_mobile: Mapped[str | None] = mapped_column(String(15), nullable=True)
    capacity_kg: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

