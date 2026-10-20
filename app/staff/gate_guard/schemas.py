from datetime import datetime
from decimal import Decimal
from enum import Enum
from pydantic import BaseModel, ConfigDict, Field

from app.staff.base_schemas import (
    StaffOtpLoginRequest,
    StaffProfileOut,
    StaffSendOtpRequest,
    StaffStatusRequest,
    StaffTokenBase,
)


class GateGuardOtpLoginRequest(StaffOtpLoginRequest):
    pass


class GateGuardSendOtpRequest(StaffSendOtpRequest):
    pass


class GateGuardStatusRequest(StaffStatusRequest):
    pass


class GateGuardProfileOut(StaffProfileOut):
    pass


class GateGuardTokenResponse(StaffTokenBase):
    profile: GateGuardProfileOut


# ==========================================
# Gate Inward Enums & Schemas
# ==========================================

class MaterialType(str, Enum):
    PADDY = "Paddy"
    WHEAT = "Wheat"
    MUSTARD_SEED = "Mustard Seed"
    OTHER = "Other"


class SourceType(str, Enum):
    FARMER = "Farmer"
    SUPPLIER = "Supplier"
    GOVERNMENT_PROCUREMENT_CENTRE = "Government Procurement Centre"
    OTHER_MILL = "Other Mill"
    INTERNAL_TRANSFER = "Internal Transfer"


class QuantityUnit(str, Enum):
    QUINTALS = "Quintals"
    MT = "MT"
    BAGS = "Bags"
    KG = "KG"


class GateInwardStatus(str, Enum):
    REGISTERED = "REGISTERED"
    WEIGHMENT_GROSS_DONE = "WEIGHMENT_GROSS_DONE"
    QUALITY_CHECK_DONE = "QUALITY_CHECK_DONE"
    UNLOADING_DONE = "UNLOADING_DONE"
    WEIGHMENT_TARE_DONE = "WEIGHMENT_TARE_DONE"
    ACCOUNTS_SETTLED = "ACCOUNTS_SETTLED"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


class GateInwardCreate(BaseModel):
    vehicle_number: str = Field(..., min_length=4, max_length=20, examples=["UP32AB1234"])
    driver_name: str = Field(..., min_length=2, max_length=100)
    driver_mobile: str = Field(..., min_length=10, max_length=15)
    transporter_name: str = Field(..., min_length=2, max_length=150)
    material_type: MaterialType
    material_type_other: str | None = Field(default=None, max_length=100)
    source_type: SourceType
    source_name: str = Field(..., min_length=2, max_length=150)
    source_location: str = Field(..., min_length=2, max_length=255)
    reference_number: str | None = Field(default=None, max_length=100)
    challan_number: str | None = Field(default=None, max_length=100)
    expected_quantity: Decimal | None = Field(default=None, ge=0)
    expected_quantity_unit: QuantityUnit = QuantityUnit.QUINTALS
    expected_bags: int | None = Field(default=None, ge=0)
    arrival_date_time: datetime | None = None
    remarks: str | None = None


class GateInwardUpdate(BaseModel):
    vehicle_number: str | None = Field(default=None, min_length=4, max_length=20)
    driver_name: str | None = Field(default=None, min_length=2, max_length=100)
    driver_mobile: str | None = Field(default=None, min_length=10, max_length=15)
    transporter_name: str | None = Field(default=None, min_length=2, max_length=150)
    material_type: MaterialType | None = None
    material_type_other: str | None = Field(default=None, max_length=100)
    source_type: SourceType | None = None
    source_name: str | None = Field(default=None, min_length=2, max_length=150)
    source_location: str | None = Field(default=None, min_length=2, max_length=255)
    reference_number: str | None = Field(default=None, max_length=100)
    challan_number: str | None = Field(default=None, max_length=100)
    expected_quantity: Decimal | None = Field(default=None, ge=0)
    expected_quantity_unit: QuantityUnit | None = None
    expected_bags: int | None = Field(default=None, ge=0)
    remarks: str | None = None


class GateInwardCancel(BaseModel):
    reason: str = Field(..., min_length=3, max_length=500)


class GateInwardOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    gate_token: str
    arrival_date_time: datetime
    vehicle_number: str
    driver_name: str
    driver_mobile: str
    transporter_name: str
    material_type: str
    material_type_other: str | None = None
    source_type: str
    source_name: str
    source_location: str
    reference_number: str | None = None
    challan_number: str | None = None
    expected_quantity: Decimal | None = None
    expected_quantity_unit: str
    expected_bags: int | None = None
    status: str
    remarks: str | None = None
    created_at: datetime
    created_by: int | None = None
    created_by_name: str | None = None
    cancellation_reason: str | None = None
    cancelled_at: datetime | None = None


class GatePassOut(BaseModel):
    gate_token: str
    mill_name: str = "Kongos Rice Mill"
    arrival_date_time: datetime
    vehicle_number: str
    driver_name: str
    driver_mobile: str
    transporter_name: str
    material_type: str
    source_type: str
    source_name: str
    source_location: str
    reference_number: str | None = None
    challan_number: str | None = None
    expected_quantity: Decimal | None = None
    expected_quantity_unit: str = "Quintals"
    expected_bags: int | None = None
    status: str
    operator_name: str | None = None
    barcode_data: str
    barcode_image: str | None = None
    next_step: str = "Proceed to Weighbridge for Gross Weighment"
    instructions: list[str] = [
        "1. Proceed directly to the Weighbridge for Gross Weight recording.",
        "2. Hand over this gate pass slip to the Weighbridge operator.",
        "3. Keep this token number safe for all subsequent check-points.",
    ]

