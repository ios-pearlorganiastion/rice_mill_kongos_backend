from datetime import datetime
from decimal import Decimal
from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, Numeric, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.auth.models import User
from app.core.base_model import AuditMixin
from app.core.database import Base
from app.staff.gate_guard.models import GateInwardEntry


class InwardLaborRate(Base, AuditMixin):
    __tablename__ = "inward_labor_rates"

    id: Mapped[int] = mapped_column(primary_key=True)
    high_let_rate: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("15.00"), nullable=False)
    low_let_rate: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("5.00"), nullable=False)
    currency: Mapped[str] = mapped_column(String(10), default="INR", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True, nullable=False)
    remarks: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)

    updated_by: Mapped["User | None"] = relationship("User", foreign_keys=[updated_by_id])


class InwardQualityCheck(Base, AuditMixin):
    __tablename__ = "inward_quality_checks"

    id: Mapped[int] = mapped_column(primary_key=True)
    inward_id: Mapped[int] = mapped_column(ForeignKey("gate_inward_entries.id"), index=True, nullable=False)
    qc_stage: Mapped[str] = mapped_column(String(30), nullable=False)  # INITIAL_QC, FINAL_QC
    moisture_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    product_ratio_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    bata_kg: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    inspector_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    inspected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    remarks: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Extended QC verification, Cloudinary sample photo & Admin review fields
    sample_photo_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    decision: Mapped[str] = mapped_column(String(30), default="APPROVED", nullable=False)  # APPROVED, ON_HOLD, REJECTED
    is_flagged: Mapped[bool] = mapped_column(Boolean, default=False, index=True, nullable=False)
    flag_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    admin_review_status: Mapped[str | None] = mapped_column(String(30), nullable=True)  # PENDING_ADMIN_REVIEW, ADMIN_APPROVED, RECHECK_REQUESTED, REJECTED
    admin_reviewed_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    admin_reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    admin_review_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    gate_inward_entry: Mapped["GateInwardEntry"] = relationship("GateInwardEntry", backref="quality_checks")
    inspector: Mapped["User"] = relationship("User", foreign_keys=[inspector_id])
    admin_reviewer: Mapped["User | None"] = relationship("User", foreign_keys=[admin_reviewed_by_id])


class InwardQCStandard(Base, AuditMixin):
    __tablename__ = "inward_qc_standards"

    id: Mapped[int] = mapped_column(primary_key=True)
    material_type: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    max_moisture_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("17.00"), nullable=False)
    min_product_ratio_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("65.00"), nullable=False)
    max_bata_kg: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("500.00"), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    updated_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)

    updated_by: Mapped["User | None"] = relationship("User", foreign_keys=[updated_by_id])


class InwardQCAuditLog(Base):
    __tablename__ = "inward_qc_audit_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    qc_id: Mapped[int] = mapped_column(ForeignKey("inward_quality_checks.id"), index=True, nullable=False)
    inward_id: Mapped[int] = mapped_column(ForeignKey("gate_inward_entries.id"), index=True, nullable=False)
    modified_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    action: Mapped[str] = mapped_column(String(30), nullable=False)  # EDIT, DELETE, DECISION, ADMIN_REVIEW, ADMIN_OVERRIDE
    field_name: Mapped[str] = mapped_column(String(100), nullable=False)
    old_value: Mapped[str] = mapped_column(Text, nullable=False)
    new_value: Mapped[str] = mapped_column(Text, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    qc: Mapped["InwardQualityCheck"] = relationship("InwardQualityCheck", backref="audit_logs")
    modified_by: Mapped["User"] = relationship("User", foreign_keys=[modified_by_id])


class InwardGodownUnloading(Base, AuditMixin):
    __tablename__ = "inward_godown_unloadings"

    id: Mapped[int] = mapped_column(primary_key=True)
    inward_id: Mapped[int] = mapped_column(ForeignKey("gate_inward_entries.id"), unique=True, index=True, nullable=False)
    high_let_bags: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    low_let_bags: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_bags: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    godown_id: Mapped[int | None] = mapped_column(ForeignKey("godowns.id", ondelete="SET NULL"), index=True, nullable=True)
    godown_number: Mapped[str] = mapped_column(String(100), default="Godown-1", nullable=False)
    supervisor_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    supervisor_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    unloaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    gate_inward_entry: Mapped["GateInwardEntry"] = relationship("GateInwardEntry", backref="godown_unloading")
    supervisor: Mapped["User"] = relationship("User", foreign_keys=[supervisor_id])


class InwardInvoice(Base, AuditMixin):
    __tablename__ = "inward_invoices"

    id: Mapped[int] = mapped_column(primary_key=True)
    invoice_number: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    inward_id: Mapped[int] = mapped_column(ForeignKey("gate_inward_entries.id"), index=True, nullable=False)
    invoice_type: Mapped[str] = mapped_column(String(40), index=True, nullable=False)  # LABOR_UNLOADING, MATERIAL_COST, VENDOR_PAYABLE
    procurement_channel: Mapped[str] = mapped_column(String(50), nullable=False)
    payee_name: Mapped[str] = mapped_column(String(150), default="Payee", nullable=False)

    # Weighment & Bata values
    gross_weight_kg: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    tare_weight_kg: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    bata_deduction_kg: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    net_weight_kg: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    rate_per_kg: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)

    # Labor bag breakdown
    high_let_bags: Mapped[int | None] = mapped_column(Integer, nullable=True)
    high_let_rate: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    low_let_bags: Mapped[int | None] = mapped_column(Integer, nullable=True)
    low_let_rate: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)

    # Commercial amounts
    subtotal_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)

    # Status & Audit
    status: Mapped[str] = mapped_column(String(30), default="DRAFT_EDITABLE", index=True, nullable=False)  # DRAFT_EDITABLE, OVERRIDDEN, FINALIZED, CANCELLED
    is_overridden: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    override_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Shortage Alert fields
    challan_quantity_kg: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    shortage_kg: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    shortage_percentage: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)
    shortage_alert_level: Mapped[str] = mapped_column(String(30), default="NONE", nullable=False)  # NONE, RED_SHORTAGE, YELLOW_EXCESS, GREEN_MATCH

    # Quality Summary fields (for Private Vendor)
    avg_moisture_percent: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    avg_ratio_percent: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)

    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    finalized_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    finalized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    gate_inward_entry: Mapped["GateInwardEntry"] = relationship("GateInwardEntry", backref="inward_invoices")
    finalized_by: Mapped["User | None"] = relationship("User", foreign_keys=[finalized_by_id])
    audit_logs: Mapped[list["InwardInvoiceAuditLog"]] = relationship("InwardInvoiceAuditLog", back_populates="invoice", cascade="all, delete-orphan")


class InwardInvoiceAuditLog(Base):
    __tablename__ = "inward_invoice_audit_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    invoice_id: Mapped[int] = mapped_column(ForeignKey("inward_invoices.id"), index=True, nullable=False)
    modified_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    field_name: Mapped[str] = mapped_column(String(100), nullable=False)
    old_value: Mapped[str] = mapped_column(Text, nullable=False)
    new_value: Mapped[str] = mapped_column(Text, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    invoice: Mapped["InwardInvoice"] = relationship("InwardInvoice", back_populates="audit_logs")
    modified_by: Mapped["User"] = relationship("User", foreign_keys=[modified_by_id])
