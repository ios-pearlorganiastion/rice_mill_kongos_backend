from datetime import date, time

from sqlalchemy import Date, ForeignKey, String, Text, Time
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.auth.models import User
from app.core.base_model import AuditMixin
from app.core.database import Base



class Appointment(Base, AuditMixin):
    __tablename__ = "appointments"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    booked_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    staff_role: Mapped[str] = mapped_column(String(50), index=True)
    
    meeting_date: Mapped[date] = mapped_column(Date, index=True)
    start_time: Mapped[time] = mapped_column(Time)
    end_time: Mapped[time] = mapped_column(Time)
    
    # Type: 'call' (Phone Call), 'video_call' (Video Call), 'in_person' (Physical Appearance in Office)
    appointment_type: Mapped[str] = mapped_column(String(30), default="in_person")
    purpose: Mapped[str | None] = mapped_column(Text, nullable=True)
    
    # Status: 'SCHEDULED', 'BUSY_BLOCKED', 'CANCELLED', 'COMPLETED', 'RESCHEDULE_REQUESTED'
    status: Mapped[str] = mapped_column(String(30), default="SCHEDULED", index=True)
    
    cancelled_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"), nullable=True
    )
    cancellation_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Reschedule Request Fields (Two-Way Approval Workflow)
    reschedule_requested_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    reschedule_requested_start_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    reschedule_requested_end_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    reschedule_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    reschedule_reviewed_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"), nullable=True
    )
    reschedule_review_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Relationships
    booked_by = relationship("User", foreign_keys=[booked_by_user_id])
    cancelled_by = relationship("User", foreign_keys=[cancelled_by_user_id])
    reschedule_reviewed_by = relationship("User", foreign_keys=[reschedule_reviewed_by_id])
