from datetime import date
from decimal import Decimal
from pydantic import BaseModel

from app.staff.base_schemas import (
    StaffOtpLoginRequest,
    StaffProfileOut,
    StaffSendOtpRequest,
    StaffStatusRequest,
    StaffTokenBase,
)


class SupervisorOtpLoginRequest(StaffOtpLoginRequest):
    pass


class SupervisorSendOtpRequest(StaffSendOtpRequest):
    pass


class SupervisorStatusRequest(StaffStatusRequest):
    pass


class SupervisorProfileOut(StaffProfileOut):
    pass


class SupervisorTokenResponse(StaffTokenBase):
    profile: SupervisorProfileOut


class SupervisorGodownStockItem(BaseModel):
    godown_id: int
    godown_name: str
    capacity_kg: Decimal = Decimal("0.00")
    available_kg: Decimal = Decimal("0.00")
    available_bags: int = 0


class SupervisorDashboardOut(BaseModel):
    target_date: date
    supervisor_id: int
    supervisor_name: str
    role: str

    # 1. Weighbridge Records Counts
    total_weighbridge_records: int = 0
    today_weighbridge_records: int = 0
    completed_weighbridge_records: int = 0
    pending_tare_weighbridge_records: int = 0

    # 2. Gate Guard Entries Counts
    total_gate_guard_entries: int = 0
    today_gate_guard_entries: int = 0
    pending_gate_verification_count: int = 0

    # 3. Supervisor Mandi Updates Counts
    total_mandi_updates: int = 0
    today_mandi_updates: int = 0
    my_total_mandi_updates: int = 0
    my_today_mandi_updates: int = 0
    pending_mandi_update_count: int = 0

    # 4. Godown Unloading & Raw Paddy Stock
    pending_godown_unloading_count: int = 0
    today_godown_unloading_count: int = 0
    total_raw_paddy_available_kg: Decimal = Decimal("0.00")
    total_raw_paddy_available_bags: int = 0
    godown_stock_summary: list[SupervisorGodownStockItem] = []

    # 5. Milling & Rate Entry Counts
    running_milling_batches_count: int = 0
    today_completed_milling_batches_count: int = 0
    unpacked_head_rice_kg: Decimal = Decimal("0.00")
    unpacked_broken_rice_kg: Decimal = Decimal("0.00")
    pending_rate_entry_count: int = 0
