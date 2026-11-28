from datetime import date, datetime, time
from enum import Enum
from pydantic import BaseModel, Field, field_validator


class AppointmentType(str, Enum):
    CALL = "call"
    VIDEO_CALL = "video_call"
    IN_PERSON = "in_person"


class AppointmentStatus(str, Enum):
    SCHEDULED = "SCHEDULED"
    BUSY_BLOCKED = "BUSY_BLOCKED"
    CANCELLED = "CANCELLED"
    COMPLETED = "COMPLETED"
    RESCHEDULE_REQUESTED = "RESCHEDULE_REQUESTED"


TYPE_DISPLAY_MAP = {
    "call": "Phone Call",
    "video_call": "Video Call",
    "in_person": "Physical Appearance in Office",
}


class TimeSlotOut(BaseModel):
    slot_index: int
    start_time: str
    end_time: str
    is_available: bool
    status: str
    appointment_id: int | None = None
    appointment_type: str | None = None
    appointment_type_display: str | None = None
    booked_by_name: str | None = None
    booked_by_role: str | None = None
    purpose: str | None = None


class AvailableSlotsResponse(BaseModel):
    meeting_date: str
    slot_duration_minutes: int
    total_slots: int
    available_slots: int
    booked_slots: int
    busy_blocked_slots: int
    slots: list[TimeSlotOut]


class BookAppointmentRequest(BaseModel):
    meeting_date: date
    start_time: time
    end_time: time
    appointment_type: str = Field(
        default="in_person",
        description="Type of appointment: 'call' (Phone Call), 'video_call' (Video Call), or 'in_person' (Physical Appearance in Office)",
    )
    purpose: str | None = Field(
        default=None,
        description="Agenda or reason for the meeting",
    )

    @field_validator("appointment_type")
    @classmethod
    def validate_type(cls, v: str) -> str:
        clean = v.strip().lower()
        if clean not in TYPE_DISPLAY_MAP:
            allowed = ", ".join(TYPE_DISPLAY_MAP.keys())
            raise ValueError(f"Invalid appointment_type '{v}'. Must be one of: {allowed}")
        return clean


class AdminBlockSlotRequest(BaseModel):
    meeting_date: date
    start_time: time
    end_time: time
    reason: str | None = Field(
        default="Admin Busy / Unavailable",
        description="Reason why admin is busy or slot is blocked",
    )


class CancelAppointmentRequest(BaseModel):
    reason: str | None = Field(
        default=None,
        description="Reason for cancellation",
    )


class RescheduleAppointmentRequest(BaseModel):
    new_meeting_date: date = Field(description="Desired new meeting date (YYYY-MM-DD)")
    new_start_time: time = Field(description="Desired new start time (HH:MM or HH:MM:SS)")
    new_end_time: time = Field(description="Desired new end time (HH:MM or HH:MM:SS)")
    reason: str | None = Field(
        default=None,
        description="Reason for rescheduling the appointment",
    )


class AdminRescheduleReviewRequest(BaseModel):
    action: str = Field(description="'APPROVE' to accept new time, or 'REJECT' to keep original appointment")
    notes: str | None = Field(default=None, description="Administrative notes regarding the reschedule review")

    @field_validator("action")
    @classmethod
    def validate_action(cls, v: str) -> str:
        clean = v.strip().upper()
        if clean not in ("APPROVE", "REJECT"):
            raise ValueError(f"Invalid action '{v}'. Must be 'APPROVE' or 'REJECT'")
        return clean


class UpdateAppointmentStatusRequest(BaseModel):
    status: str = Field(
        description="New status: 'COMPLETED', 'SCHEDULED', 'CANCELLED', 'BUSY_BLOCKED', 'RESCHEDULE_REQUESTED'",
    )

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: str) -> str:
        clean = v.strip().upper()
        valid_statuses = {"SCHEDULED", "BUSY_BLOCKED", "CANCELLED", "COMPLETED", "RESCHEDULE_REQUESTED"}
        if clean not in valid_statuses:
            allowed = ", ".join(valid_statuses)
            raise ValueError(f"Invalid status '{v}'. Must be one of: {allowed}")
        return clean


class AppointmentOut(BaseModel):
    id: int
    booked_by_user_id: int
    booked_by_name: str
    booked_by_mobile: str | None = None
    staff_role: str
    staff_role_display: str | None = None
    meeting_date: date
    start_time: time
    end_time: time
    appointment_type: str
    appointment_type_display: str
    purpose: str | None = None
    status: str
    cancelled_by_user_id: int | None = None
    cancelled_by_name: str | None = None
    cancellation_reason: str | None = None
    reschedule_requested_date: date | None = None
    reschedule_requested_start_time: time | None = None
    reschedule_requested_end_time: time | None = None
    reschedule_reason: str | None = None
    reschedule_reviewed_by_id: int | None = None
    reschedule_reviewed_by_name: str | None = None
    reschedule_review_notes: str | None = None
    created_at: datetime
    updated_at: datetime
