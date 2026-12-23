from datetime import date, datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field


# ---------------- Employee Self-Service Schemas ---------------- #

class PunchInRequest(BaseModel):
    method: Literal["SELF_BUTTON", "QR_SCAN"] = Field(
        default="SELF_BUTTON",
        description="Punch in method: 'SELF_BUTTON' for direct one-tap button, or 'QR_SCAN' with a location QR token.",
    )
    qr_token: Optional[str] = Field(default=None, description="QR Token when method is QR_SCAN")
    device_meta: Optional[str] = Field(default=None, description="Optional browser or device metadata")


class PunchOutRequest(BaseModel):
    method: Literal["SELF_BUTTON", "QR_SCAN"] = Field(
        default="SELF_BUTTON",
        description="Punch out method: 'SELF_BUTTON' for direct one-tap button, or 'QR_SCAN' with a location QR token.",
    )
    qr_token: Optional[str] = Field(default=None, description="QR Token when method is QR_SCAN")
    device_meta: Optional[str] = Field(default=None, description="Optional browser or device metadata")


class AttendanceLocationOut(BaseModel):
    latitude: float
    longitude: float
    accuracy_meters: Optional[float] = None
    address: Optional[str] = None
    google_maps_url: str


class AttendanceRecordOut(BaseModel):
    id: int
    user_id: int
    user_name: Optional[str] = None
    user_role: Optional[str] = None
    user_mobile: Optional[str] = None
    shift_name: Optional[str] = None
    attendance_date: date
    punch_in_time: datetime
    punch_out_time: Optional[datetime] = None
    punch_in_display: str = "N/A"
    punch_out_display: str = "N/A"
    punch_in_method: str
    punch_out_method: Optional[str] = None
    punch_in_selfie_url: Optional[str] = None
    punch_out_selfie_url: Optional[str] = None
    punch_in_location: Optional[AttendanceLocationOut] = None
    punch_out_location: Optional[AttendanceLocationOut] = None
    qr_location_code: Optional[str] = None
    qr_location_name: Optional[str] = None
    gross_duration_minutes: int
    net_duration_minutes: int
    late_minutes: int
    overtime_minutes: int
    status: str
    marked_by_name: Optional[str] = None
    manual_reason: Optional[str] = None

    class Config:
        from_attributes = True


class TodayDutyStatusOut(BaseModel):
    attendance_date: Optional[date] = None
    cycle_start: Optional[datetime] = None
    cycle_end: Optional[datetime] = None
    user_id: Optional[int] = None
    user_name: Optional[str] = None
    role: Optional[str] = None
    status: str  # "NOT_CHECKED_IN", "ON_DUTY", "PRESENT", "HALF_DAY", "INCOMPLETE", "ABSENT"
    can_punch_in: bool = True
    can_punch_out: bool = False
    shift_name: Optional[str] = None
    shift_timings: Optional[str] = None
    on_duty_since: Optional[datetime] = None
    punch_in_time: Optional[datetime] = None
    punch_out_time: Optional[datetime] = None
    punch_in_display: str = "N/A"
    punch_out_display: str = "N/A"
    punch_in_selfie_url: Optional[str] = None
    punch_out_selfie_url: Optional[str] = None
    punch_in_location: Optional[AttendanceLocationOut] = None
    punch_out_location: Optional[AttendanceLocationOut] = None
    is_live_counting: bool = False
    elapsed_minutes: int = 0
    todays_working_seconds: int = 0
    todays_working_minutes: int = 0
    todays_working_hours: float = 0.0
    todays_working_formatted: str = "00h 00m 00s"
    server_time: Optional[datetime] = None
    attendance_record: Optional[AttendanceRecordOut] = None


class MyMonthlySummaryOut(BaseModel):
    month: int
    year: int
    total_calendar_days: int
    present_days: float
    absent_days: float
    half_days: int
    late_arrivals: int
    total_net_hours: float
    overtime_hours: float


# ---------------- HR Management Schemas ---------------- #

class HRManualEntryRequest(BaseModel):
    target_user_id: int = Field(description="ID of the employee whose attendance is being recorded")
    attendance_date: date = Field(description="Date for the attendance record")
    action: Literal["PUNCH_IN", "PUNCH_OUT", "FULL_DAY_RECORD"] = Field(
        default="FULL_DAY_RECORD",
        description="PUNCH_IN for starting duty, PUNCH_OUT for ending, or FULL_DAY_RECORD for complete entry",
    )
    punch_in_time: Optional[str] = Field(default=None, description="Time e.g. '08:00' or ISO datetime")
    punch_out_time: Optional[str] = Field(default=None, description="Time e.g. '18:00' or ISO datetime")
    status: Literal["PRESENT", "HALF_DAY", "ABSENT", "ON_DUTY", "OFF_DUTY"] = Field(
        default="PRESENT",
        description="Final attendance status",
    )
    reason: str = Field(min_length=3, description="Mandatory audit reason why HR is manually entering attendance")


class HRAttendanceCorrectionRequest(BaseModel):
    punch_in_time: Optional[datetime] = Field(default=None, description="Updated Punch In timestamp")
    punch_out_time: Optional[datetime] = Field(default=None, description="Updated Punch Out timestamp")
    status: Optional[str] = Field(default=None, description="Updated status: PRESENT, HALF_DAY, ABSENT, etc.")
    reason: str = Field(min_length=3, description="Mandatory audit reason for correction")


class HRShiftHeadcountItem(BaseModel):
    shift_id: Optional[int] = None
    shift_name: str
    present_count: int = 0
    on_duty_count: int = 0


class HRLiveDashboardSummaryOut(BaseModel):
    date: date
    total_active_staff: int
    on_duty_count: int
    not_checked_in_count: int
    late_arrivals_count: int
    off_duty_completed_count: int
    qr_scan_punches_count: int
    self_button_punches_count: int
    hr_manual_punches_count: int
    pending_kyc_count: int = 0
    monthly_statements_draft_count: int = 0
    monthly_statements_submitted_count: int = 0
    shift_wise_headcount: list[HRShiftHeadcountItem] = []


# ---------------- Shifts & Locations Schemas ---------------- #

class ShiftCreateRequest(BaseModel):
    name: str = Field(description="Shift Name e.g. 'Day Shift A'")
    code: str = Field(description="Unique Code e.g. 'DAY_A'")
    start_time: str = Field(description="Start time HH:MM, e.g. '08:00'")
    end_time: str = Field(description="End time HH:MM, e.g. '20:00'")
    is_overnight: bool = Field(default=False, description="True if shift crosses midnight")
    grace_period_minutes: int = Field(default=15, description="Minutes after start_time before late mark")
    break_duration_minutes: int = Field(default=60, description="Standard break deduction in minutes")
    full_day_minimum_minutes: int = Field(default=480, description="Minimum net minutes for full day")
    half_day_minimum_minutes: int = Field(default=240, description="Minimum net minutes for half day")


class ShiftOut(BaseModel):
    id: int
    name: str
    code: str
    start_time: str
    end_time: str
    is_overnight: bool
    grace_period_minutes: int
    break_duration_minutes: int
    full_day_minimum_minutes: int
    half_day_minimum_minutes: int
    is_active: bool

    class Config:
        from_attributes = True


class ShiftAssignmentRequest(BaseModel):
    user_id: int
    shift_id: int
    effective_from: date
    effective_to: Optional[date] = None


class ShiftUpdateRequest(BaseModel):
    name: Optional[str] = None
    start_time: Optional[str] = Field(default=None, description="HH:MM e.g. '06:00'")
    end_time: Optional[str] = Field(default=None, description="HH:MM e.g. '14:00'")
    is_overnight: Optional[bool] = None
    grace_period_minutes: Optional[int] = Field(default=None, ge=0, le=120)
    break_duration_minutes: Optional[int] = Field(default=None, ge=0, le=180)
    full_day_minimum_minutes: Optional[int] = Field(default=None, ge=60, le=1440)
    half_day_minimum_minutes: Optional[int] = Field(default=None, ge=30, le=720)
    is_active: Optional[bool] = None


class ShiftAssignmentOut(BaseModel):
    id: int
    user_id: int
    user_name: str
    user_role: str
    shift_id: int
    shift_name: str
    shift_code: str
    shift_timings: str
    effective_from: date
    effective_to: Optional[date] = None
    assigned_by_name: Optional[str] = None


class QRLocationCreateRequest(BaseModel):
    location_code: str = Field(description="Code e.g. 'GATE_QR_001'")
    location_name: str = Field(description="Name e.g. 'Main Gate Security Booth'")
    qr_token: Optional[str] = Field(default=None, description="Optional custom token; auto-generated if omitted")
    permitted_departments: Optional[str] = Field(default="all", description="Comma separated roles or 'all'")


class QRLocationOut(BaseModel):
    id: int
    location_code: str
    location_name: str
    qr_token: str
    permitted_departments: Optional[str]
    is_active: bool

    class Config:
        from_attributes = True


# ---------------- Monthly Statements & Accounts Schemas ---------------- #

class StatementGenerateRequest(BaseModel):
    month: int = Field(ge=1, le=12, description="Month number 1 to 12")
    year: int = Field(ge=2020, le=2050, description="Year")
    title: Optional[str] = Field(default=None, description="Custom statement title")


class StatementItemOut(BaseModel):
    id: int
    user_id: int
    user_name: str
    user_role: str
    present_days: float
    absent_days: float
    half_days: int
    approved_paid_leaves: float
    overtime_hours: float
    total_working_hours: float
    payable_days: float
    notes: Optional[str] = None

    class Config:
        from_attributes = True


class MonthlyStatementOut(BaseModel):
    id: int
    month: int
    year: int
    title: str
    status: str
    generated_by_name: str
    approved_by_name: Optional[str] = None
    submitted_at: Optional[datetime] = None
    created_at: datetime
    items: list[StatementItemOut] = []

    class Config:
        from_attributes = True
