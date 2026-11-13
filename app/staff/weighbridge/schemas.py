from datetime import datetime
from decimal import Decimal
from typing import Any
from pydantic import BaseModel, ConfigDict, Field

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
    tender_number: str | None = None
    unit_price: Decimal | None = None
    vehicle_number: str
    driver_name: str | None = None
    driver_mobile: str | None = None
    transporter_name: str | None = None
    material_type: str = "Paddy"
    material_type_other: str | None = None
    source_type: str = "Supplier"
    source_name: str | None = None
    source_location: str | None = None
    reference_number: str | None = None
    challan_number: str | None = None
    expected_quantity: Decimal | None = None
    expected_quantity_unit: str = "Quintals"
    expected_bags: int | None = None
    expected_weight_kg: Decimal | None = None
    inward_status: str
    weighment_stage: str  # READY_FOR_GROSS, READY_FOR_TARE, ALREADY_COMPLETED, NOT_READY
    existing_gross_weight: Decimal | None = None
    existing_gross_slip_number: str | None = None
    existing_tare_weight: Decimal | None = None
    existing_net_weight_kg: Decimal | None = None
    existing_net_weight_quintals: Decimal | None = None
    arrival_date_time: datetime


class GrossWeighmentCreate(BaseModel):
    gate_token: str = Field(..., min_length=4, max_length=32, description="Gate Token e.g. GIN-20261022-0001 or vehicle number")
    gross_weight: Decimal = Field(..., gt=0, description="Gross loaded vehicle weight in KG (e.g. 25000.00)")
    mandi_name: str | None = Field(default=None, max_length=150, description="Mandi yard of origin (PDF Step 3)")
    tender_number: str | None = Field(default=None, max_length=100, description="Tender / Challan receipt number")
    unit_price: Decimal | None = Field(default=None, ge=0, description="Price per kg/quintal if applicable")
    slip_number: str | None = Field(default=None, max_length=50, description="Optional weighbridge indicator slip number. Auto-generated if omitted.")
    is_manual_override: bool = Field(default=False, description="True if weight reading was entered manually without indicator capture")
    remarks: str | None = Field(default=None, max_length=500)


class TareWeighmentCreate(BaseModel):
    gate_token: str = Field(..., min_length=4, max_length=32, description="Gate Token e.g. GIN-20261022-0001 or vehicle number")
    tare_weight: Decimal = Field(..., gt=0, description="Tare empty vehicle weight in KG (e.g. 10000.00)")
    slip_number: str | None = Field(default=None, max_length=50, description="Optional weighbridge indicator slip number. Auto-generated if omitted.")
    is_manual_override: bool = Field(default=False, description="True if weight reading was entered manually without indicator capture")
    remarks: str | None = Field(default=None, max_length=500)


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
    tender_number: str | None = None
    unit_price: Decimal | None = None
    vehicle_number: str
    driver_name: str | None = None
    driver_mobile: str | None = None
    transporter_name: str | None = None
    material_type: str = "Paddy"
    source_type: str = "Supplier"
    source_name: str | None = None
    source_location: str | None = None
    reference_number: str | None = None
    challan_number: str | None = None

    # Weights
    gross_weight_kg: Decimal
    gross_date_time: datetime
    tare_weight_kg: Decimal | None = None
    tare_date_time: datetime | None = None
    net_weight_kg: Decimal | None = None
    net_weight_quintals: Decimal | None = None
    net_weight_mt: Decimal | None = None

    # Discrepancy
    expected_quantity_declared: str | None = None
    weight_difference_kg: Decimal | None = None
    has_discrepancy: bool = False
    discrepancy_reason: str | None = None

    # Operators
    gross_operator_name: str | None = None
    tare_operator_name: str | None = None

    # Media / Next steps
    barcode_data: str
    barcode_image: str | None = None
    next_step: str
    instructions: list[str]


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

