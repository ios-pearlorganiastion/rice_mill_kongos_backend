from datetime import date, datetime, time
from typing import Optional

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    Time,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.auth.models import User
from app.core.base_model import AuditMixin
from app.core.database import Base


class AttendanceShift(Base, AuditMixin):
    __tablename__ = "attendance_shifts"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    start_time: Mapped[time] = mapped_column(Time, nullable=False)
    end_time: Mapped[time] = mapped_column(Time, nullable=False)
    is_overnight: Mapped[bool] = mapped_column(Boolean, default=False)
    grace_period_minutes: Mapped[int] = mapped_column(Integer, default=15)
    break_duration_minutes: Mapped[int] = mapped_column(Integer, default=60)
    full_day_minimum_minutes: Mapped[int] = mapped_column(Integer, default=480)  # 8 hours
    half_day_minimum_minutes: Mapped[int] = mapped_column(Integer, default=240)  # 4 hours
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class AttendanceShiftAssignment(Base, AuditMixin):
    __tablename__ = "attendance_shift_assignments"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    shift_id: Mapped[int] = mapped_column(ForeignKey("attendance_shifts.id"), nullable=False, index=True)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    assigned_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)

    user: Mapped["User"] = relationship("User", foreign_keys=[user_id])
    shift: Mapped["AttendanceShift"] = relationship("AttendanceShift", foreign_keys=[shift_id])
    assigner: Mapped[Optional["User"]] = relationship("User", foreign_keys=[assigned_by])


class AttendanceQRLocation(Base, AuditMixin):
    __tablename__ = "attendance_qr_locations"

    id: Mapped[int] = mapped_column(primary_key=True)
    location_code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    location_name: Mapped[str] = mapped_column(String(150), nullable=False)
    qr_token: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    permitted_departments: Mapped[Optional[str]] = mapped_column(String(255), default="all")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class AttendanceRecord(Base, AuditMixin):
    __tablename__ = "attendance_records"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    shift_id: Mapped[Optional[int]] = mapped_column(ForeignKey("attendance_shifts.id"), nullable=True)
    attendance_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    punch_in_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    punch_out_time: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    
    # Method can be: "QR_SCAN", "SELF_BUTTON", "SELFIE_GPS", "HR_MANUAL"
    punch_in_method: Mapped[str] = mapped_column(String(50), default="SELF_BUTTON", nullable=False)
    punch_out_method: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)

    # Selfie & Live GPS Location Verification (stores Cloudinary URL or legacy relative path)
    punch_in_selfie: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    punch_in_latitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    punch_in_longitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    punch_in_accuracy_m: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    punch_in_address: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    punch_out_selfie: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    punch_out_latitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    punch_out_longitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    punch_out_accuracy_m: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    punch_out_address: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    
    qr_location_id: Mapped[Optional[int]] = mapped_column(ForeignKey("attendance_qr_locations.id"), nullable=True)
    gross_duration_minutes: Mapped[int] = mapped_column(Integer, default=0)
    net_duration_minutes: Mapped[int] = mapped_column(Integer, default=0)
    late_minutes: Mapped[int] = mapped_column(Integer, default=0)
    overtime_minutes: Mapped[int] = mapped_column(Integer, default=0)
    
    # Status: "ON_DUTY", "PRESENT", "HALF_DAY", "ABSENT", "INCOMPLETE"
    status: Mapped[str] = mapped_column(String(50), default="ON_DUTY", nullable=False, index=True)
    
    # If marked/adjusted by HR
    marked_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    manual_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    user: Mapped["User"] = relationship("User", foreign_keys=[user_id])
    shift: Mapped[Optional["AttendanceShift"]] = relationship("AttendanceShift", foreign_keys=[shift_id])
    qr_location: Mapped[Optional["AttendanceQRLocation"]] = relationship("AttendanceQRLocation", foreign_keys=[qr_location_id])
    marked_by: Mapped[Optional["User"]] = relationship("User", foreign_keys=[marked_by_user_id])


class AttendanceScanEvent(Base, AuditMixin):
    __tablename__ = "attendance_scan_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    qr_location_id: Mapped[Optional[int]] = mapped_column(ForeignKey("attendance_qr_locations.id"), nullable=True)
    scanned_token: Mapped[str] = mapped_column(String(255), nullable=False)
    event_type: Mapped[str] = mapped_column(String(50), nullable=False)  # "PUNCH_IN", "PUNCH_OUT"
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    validation_status: Mapped[str] = mapped_column(String(50), nullable=False)  # "SUCCESS", "INVALID_TOKEN", "UNAUTHORIZED_LOCATION"
    device_meta: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    user: Mapped["User"] = relationship("User", foreign_keys=[user_id])
    qr_location: Mapped[Optional["AttendanceQRLocation"]] = relationship("AttendanceQRLocation", foreign_keys=[qr_location_id])


class AttendanceAuditLog(Base, AuditMixin):
    __tablename__ = "attendance_audit_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    attendance_record_id: Mapped[int] = mapped_column(ForeignKey("attendance_records.id"), nullable=False, index=True)
    action_type: Mapped[str] = mapped_column(String(50), nullable=False)  # "MANUAL_PUNCH_IN", "MANUAL_PUNCH_OUT", "CORRECTION", "STATUS_CHANGE"
    old_values: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    new_values: Mapped[str] = mapped_column(Text, nullable=False)
    changed_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    record: Mapped["AttendanceRecord"] = relationship("AttendanceRecord", foreign_keys=[attendance_record_id])
    changed_by: Mapped["User"] = relationship("User", foreign_keys=[changed_by_user_id])


class MonthlyAttendanceStatement(Base, AuditMixin):
    __tablename__ = "monthly_attendance_statements"

    id: Mapped[int] = mapped_column(primary_key=True)
    month: Mapped[int] = mapped_column(Integer, nullable=False)  # 1 - 12
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(150), nullable=False)
    
    # Status: "DRAFT", "UNDER_REVIEW", "APPROVED", "SUBMITTED_TO_ACCOUNTS", "LOCKED"
    status: Mapped[str] = mapped_column(String(50), default="DRAFT", nullable=False, index=True)
    generated_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    approved_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    submitted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    generated_by: Mapped["User"] = relationship("User", foreign_keys=[generated_by_user_id])
    approved_by: Mapped[Optional["User"]] = relationship("User", foreign_keys=[approved_by_user_id])
    items: Mapped[list["MonthlyAttendanceStatementItem"]] = relationship(
        "MonthlyAttendanceStatementItem", back_populates="statement", cascade="all, delete-orphan"
    )


class MonthlyAttendanceStatementItem(Base, AuditMixin):
    __tablename__ = "monthly_attendance_statement_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    statement_id: Mapped[int] = mapped_column(ForeignKey("monthly_attendance_statements.id"), nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    
    present_days: Mapped[float] = mapped_column(Numeric(5, 2), default=0.0)
    absent_days: Mapped[float] = mapped_column(Numeric(5, 2), default=0.0)
    half_days: Mapped[int] = mapped_column(Integer, default=0)
    approved_paid_leaves: Mapped[float] = mapped_column(Numeric(5, 2), default=0.0)
    overtime_hours: Mapped[float] = mapped_column(Numeric(6, 2), default=0.0)
    total_working_hours: Mapped[float] = mapped_column(Numeric(7, 2), default=0.0)
    payable_days: Mapped[float] = mapped_column(Numeric(5, 2), default=0.0)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    statement: Mapped["MonthlyAttendanceStatement"] = relationship("MonthlyAttendanceStatement", back_populates="items")
    user: Mapped["User"] = relationship("User", foreign_keys=[user_id])
