from datetime import date, datetime
from decimal import Decimal
from typing import Any
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.staff.base_schemas import (
    StaffOtpLoginRequest,
    StaffProfileOut,
    StaffSendOtpRequest,
    StaffStatusRequest,
    StaffTokenBase,
)


class WeighbridgeOtpLoginRequest(StaffOtpLoginRequest):
    pass


class WeighbridgeVerifyOtpRequest(StaffOtpLoginRequest):
    pass


class WeighbridgeSendOtpRequest(StaffSendOtpRequest):
    pass


class WeighbridgeStatusRequest(StaffStatusRequest):
    pass


class WeighbridgeProfileOut(StaffProfileOut):
    pass


class WeighbridgeTokenResponse(StaffTokenBase):
    profile: WeighbridgeProfileOut


# ========================================================
# Operational: Step 2 — Weighment Schemas
# ========================================================

class WeighbridgeLookupOut(BaseModel):
    inward_id: int
    gate_token: str
    procurement_channel: str = "Government Tender"
    mandi_name: str | None = None
    vehicle_number: str
    driver_name: str | None = None
    driver_mobile: str | None = None
    material_type: str = "Paddy"
    inward_status: str
    existing_gross_weight: Decimal | None = None
    existing_gross_slip_number: str | None = None
    arrival_date_time: datetime


class GrossWeighmentCreate(BaseModel):
    gate_token: str | None = Field(default=None, max_length=32, description="Gate Token e.g. GIN-20261022-0001 (Optional if vehicle_number provided)")
    vehicle_number: str | None = Field(default=None, max_length=30, description="Vehicle Registration Number e.g. UP32AB1234 (Optional if gate_token provided)")
    gross_weight: Decimal = Field(..., gt=0, description="Gross loaded vehicle weight in KG (e.g. 25000.00)")
    mandi_name: str | None = Field(default=None, max_length=150, description="Mandi yard of origin (PDF Step 3)")
    tender_number: str | None = Field(default=None, max_length=100, description="Tender / Challan receipt number")
    unit_price: Decimal | None = Field(default=None, ge=0, description="Price per kg/quintal if applicable")
    slip_number: str | None = Field(default=None, max_length=50, description="Optional weighbridge indicator slip number. Auto-generated if omitted.")
    is_manual_override: bool = Field(default=False, description="True if weight reading was entered manually without indicator capture")
    remarks: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def validate_identifier(self) -> "GrossWeighmentCreate":
        token = (self.gate_token or "").strip()
        vnum = (self.vehicle_number or "").strip()
        if not token and not vnum:
            raise ValueError("Either 'gate_token' or 'vehicle_number' must be provided.")
        return self


class TareWeighmentCreate(BaseModel):
    gate_token: str | None = Field(default=None, max_length=32, description="Gate Token e.g. GIN-20261022-0001 (Optional if vehicle_number provided)")
    vehicle_number: str | None = Field(default=None, max_length=30, description="Vehicle Registration Number e.g. UP32AB1234 (Optional if gate_token provided)")
    tare_weight: Decimal = Field(..., gt=0, description="Tare empty vehicle weight in KG (e.g. 10000.00)")
    slip_number: str | None = Field(default=None, max_length=50, description="Optional weighbridge indicator slip number. Auto-generated if omitted.")
    is_manual_override: bool = Field(default=False, description="True if weight reading was entered manually without indicator capture")
    remarks: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def validate_identifier(self) -> "TareWeighmentCreate":
        token = (self.gate_token or "").strip()
        vnum = (self.vehicle_number or "").strip()
        if not token and not vnum:
            raise ValueError("Either 'gate_token' or 'vehicle_number' must be provided.")
        return self


class DiscrepancyReviewRequest(BaseModel):
    action: str = Field(..., examples=["APPROVE", "REJECT"], description="APPROVE or REJECT")
    notes: str = Field(..., min_length=3, max_length=500, description="Review notes / explanation")


class WeighmentRecordOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    inward_id: int
    gate_token: str
    vehicle_number: str
    procurement_channel: str = "Government Tender"
    mandi_name: str | None = None
    tender_number: str | None = None
    unit_price: Decimal | None = None
    material_type: str
    source_name: str | None = None
    status: str

    # Gross details
    gross_weight: Decimal
    gross_date_time: datetime
    gross_slip_number: str
    gross_operator_id: int
    gross_operator_name: str | None = None
    supervisor_name: str | None = None
    gross_manual_override: bool
    gross_remarks: str | None = None

    # Tare details
    tare_weight: Decimal | None = None
    tare_date_time: datetime | None = None
    tare_slip_number: str | None = None
    tare_operator_id: int | None = None
    tare_operator_name: str | None = None
    tare_manual_override: bool = False
    tare_remarks: str | None = None

    # Net weights
    net_weight_kg: Decimal | None = None
    net_weight_quintals: Decimal | None = None
    net_weight_mt: Decimal | None = None

    # Discrepancy details
    expected_weight_kg: Decimal | None = None
    weight_difference_kg: Decimal | None = None
    weight_difference_quintals: Decimal | None = None
    discrepancy_percentage: Decimal | None = None
    has_discrepancy: bool = False
    discrepancy_reason: str | None = None
    discrepancy_status: str = "NONE"
    discrepancy_reviewed_by: int | None = None
    discrepancy_reviewed_by_name: str | None = None
    discrepancy_reviewed_at: datetime | None = None
    discrepancy_review_notes: str | None = None

    created_at: datetime


class WeighbridgeSlipOut(BaseModel):
    mill_name: str = "Kongos Rice Mill"
    slip_title: str
    slip_number: str
    gate_token: str
    procurement_channel: str = "Government Tender"
    mandi_name: str | None = None
    vehicle_number: str
    driver_name: str | None = None
    driver_mobile: str | None = None
    material_type: str = "Paddy"
    source_type: str = "Supplier"
    reference_number: str | None = None

    # Weights
    gross_weight_kg: Decimal
    gross_date_time: datetime

    # Operators
    supervisor_name: str | None = None
    gross_operator_name: str | None = None

    # Media / Next steps
    barcode_data: str
    barcode_image: str | None = None
    next_step: str


class PendingWeighmentQueueItem(BaseModel):
    inward_id: int
    gate_token: str
    procurement_channel: str = "Government Tender"
    mandi_name: str | None = None
    tender_number: str | None = None
    vehicle_number: str
    driver_name: str | None = None
    driver_mobile: str | None = None
    transporter_name: str | None = None
    material_type: str = "Paddy"
    source_name: str | None = None
    expected_quantity: Decimal | None = None
    expected_quantity_unit: str = "Quintals"
    expected_bags: int | None = None
    arrival_date_time: datetime
    inward_status: str
    gross_weight: Decimal | None = None
    gross_date_time: datetime | None = None
    gross_slip_number: str | None = None


# ========================================================
# Revised Workflow: Step 1 & Step 3 Inward Schemas
# ========================================================

class WeighbridgeInwardRegisterCreate(BaseModel):
    vehicle_number: str = Field(..., min_length=4, max_length=20, examples=["UP32AB1234"])
    driver_name: str = Field(..., min_length=2, max_length=100, description="Driver's name")
    material_type: str = Field(..., min_length=1, max_length=100, description="Material type (open string)")
    expected_quantity_unit: str = Field(default="Quintals", max_length=50, description="Unit (open string)")
    arrival_date_time: datetime | None = None
    transporter_name: str | None = Field(default=None, max_length=150)
    procurement_channel: str = Field(..., description="Government or Private")
    gross_weight: Decimal = Field(..., gt=0, description="Gross loaded vehicle weight in KG")
    remarks: str | None = Field(default=None, max_length=500)
    challan_number: str | None = Field(default=None, max_length=100, description="Optional Challan Number for Government Procurement")
    private_procurement_details: str | None = Field(default=None, max_length=500, description="String for Private Procurement details")


class WeighbridgeInwardRegisterOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    inward_id: int
    gate_token: str
    vehicle_number: str
    driver_name: str
    transporter_name: str | None = None
    material_type: str
    expected_quantity_unit: str
    procurement_channel: str
    gross_weight_kg: Decimal
    gross_slip_number: str
    arrival_date_time: datetime
    status: str
    challan_number: str | None = None
    private_procurement_details: str | None = None
    remarks: str | None = None
    barcode_data: str
    barcode_image: str | None = None


class WeighbridgeInwardUpdate(BaseModel):
    vehicle_number: str | None = Field(default=None, min_length=4, max_length=20, examples=["UP32AB1234"])
    driver_name: str | None = Field(default=None, min_length=2, max_length=100, description="Driver's name")
    material_type: str | None = Field(default=None, min_length=1, max_length=100, description="Material type (open string)")
    expected_quantity_unit: str | None = Field(default=None, min_length=1, max_length=50, description="Unit (open string)")
    arrival_date_time: datetime | None = None
    transporter_name: str | None = Field(default=None, max_length=150)
    procurement_channel: str | None = Field(default=None, min_length=1, max_length=50, description="Government or Private")
    gross_weight: Decimal | None = Field(default=None, gt=0, description="Gross loaded vehicle weight in KG")
    remarks: str | None = Field(default=None, max_length=500)
    challan_number: str | None = Field(default=None, max_length=100, description="Optional Challan Number for Government Procurement")
    private_procurement_details: str | None = Field(default=None, max_length=500, description="String for Private Procurement details")


class SupervisorMandiUpdate(BaseModel):
    mandi_name: str = Field(..., min_length=2, max_length=150, description="Mandi yard of origin")
    remarks: str | None = Field(default=None, max_length=500)


class SupervisorMandiUpdateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    inward_id: int
    gate_token: str
    vehicle_number: str
    mandi_name: str
    status: str
    mandi_updated_at: datetime | None = None
    remarks: str | None = None


# ========================================================
# Weighbridge Operator Dashboard Schema
# ========================================================

class WeighbridgeGodownStockItem(BaseModel):
    godown_id: int
    godown_name: str
    available_kg: Decimal = Decimal("0.00")
    available_bags: int = 0


class WeighbridgeDashboardOut(BaseModel):
    target_date: date
    operator_id: int
    operator_name: str
    role: str

    # Overall Weighbridge Completion Counts (All-Time)
    total_completed_weighments: int = 0
    total_gross_weighments: int = 0
    total_tare_weighments: int = 0

    # Daily Counts (for target_date, defaults to today UTC)
    today_completed_weighments: int = 0
    today_gross_weighments: int = 0
    today_tare_weighments: int = 0

    # Logged-in Operator's Personal Counts
    my_completed_weighments: int = 0
    my_gross_weighments: int = 0
    my_today_completed_weighments: int = 0
    my_today_gross_weighments: int = 0

    # Active Queue / Pending Counts
    pending_gross_count: int = 0
    pending_tare_count: int = 0
    discrepancy_flagged_count: int = 0
    cancelled_count: int = 0

    # Total Net Material Weighed (Completed Weighments)
    total_net_weight_kg: Decimal = Decimal("0.00")
    total_net_weight_quintals: Decimal = Decimal("0.00")
    total_net_weight_mt: Decimal = Decimal("0.000")
    today_net_weight_kg: Decimal = Decimal("0.00")
    today_net_weight_quintals: Decimal = Decimal("0.00")
    today_net_weight_mt: Decimal = Decimal("0.000")

    # Godown Unloading & Stock Summary
    pending_godown_unloading_count: int = 0
    godown_unloaded_today_count: int = 0
    ready_for_tare_after_unloading_count: int = 0
    godown_stock_summary: list[WeighbridgeGodownStockItem] = []


