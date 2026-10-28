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


class UpdateAppointmentStatusRequest(BaseModel):
    status: str = Field(
        description="New status: 'COMPLETED', 'SCHEDULED', 'CANCELLED', 'BUSY_BLOCKED'",
    )

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: str) -> str:
        clean = v.strip().upper()
        valid_statuses = {"SCHEDULED", "BUSY_BLOCKED", "CANCELLED", "COMPLETED"}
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
    created_at: datetime
    updated_at: datetime
