from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Any
from pydantic import BaseModel, ConfigDict, Field, field_validator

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

class ProcurementChannel(str, Enum):
    GOVERNMENT_TENDER = "Government Tender"
    PRIVATE_VENDOR = "Private Vendor"


def _normalize_procurement_channel(v: Any) -> Any:
    if isinstance(v, str):
        cleaned = v.strip().lower().replace("_", " ").replace("-", " ")
        if "govt" in cleaned or "government" in cleaned or "tender" in cleaned:
            return ProcurementChannel.GOVERNMENT_TENDER
        if "private" in cleaned or "vendor" in cleaned or "kisan" in cleaned or "farmer" in cleaned:
            return ProcurementChannel.PRIVATE_VENDOR
        for member in ProcurementChannel:
            if member.value.lower() == cleaned:
                return member
    return v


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


def _normalize_material_type(v: Any) -> Any:
    if isinstance(v, str):
        cleaned = v.strip().lower().replace("_", " ").replace("-", " ")
        mapping = {
            "paddy": MaterialType.PADDY,
            "dhaan": MaterialType.PADDY,
            "wheat": MaterialType.WHEAT,
            "gehu": MaterialType.WHEAT,
            "mustard seed": MaterialType.MUSTARD_SEED,
            "mustard": MaterialType.MUSTARD_SEED,
            "sarson": MaterialType.MUSTARD_SEED,
            "other": MaterialType.OTHER,
        }
        if cleaned in mapping:
            return mapping[cleaned]
        for member in MaterialType:
            if member.value.lower() == cleaned:
                return member
    return v


def _normalize_source_type(v: Any) -> Any:
    if isinstance(v, str):
        cleaned = v.strip().lower().replace("_", " ").replace("-", " ")
        cleaned = cleaned.replace("center", "centre")
        mapping = {
            "farmer": SourceType.FARMER,
            "kisan": SourceType.FARMER,
            "supplier": SourceType.SUPPLIER,
            "vendor": SourceType.SUPPLIER,
            "trader": SourceType.SUPPLIER,
            "government procurement centre": SourceType.GOVERNMENT_PROCUREMENT_CENTRE,
            "govt procurement centre": SourceType.GOVERNMENT_PROCUREMENT_CENTRE,
            "procurement centre": SourceType.GOVERNMENT_PROCUREMENT_CENTRE,
            "fci": SourceType.GOVERNMENT_PROCUREMENT_CENTRE,
            "mandi": SourceType.GOVERNMENT_PROCUREMENT_CENTRE,
            "other mill": SourceType.OTHER_MILL,
            "mill": SourceType.OTHER_MILL,
            "internal transfer": SourceType.INTERNAL_TRANSFER,
            "transfer": SourceType.INTERNAL_TRANSFER,
            "branch transfer": SourceType.INTERNAL_TRANSFER,
        }
        if cleaned in mapping:
            return mapping[cleaned]
        for member in SourceType:
            if member.value.lower() == cleaned:
                return member
    return v


def _normalize_quantity_unit(v: Any) -> Any:
    if isinstance(v, str):
        cleaned = v.strip().lower()
        mapping = {
            "quintals": QuantityUnit.QUINTALS,
            "quintal": QuantityUnit.QUINTALS,
            "qtl": QuantityUnit.QUINTALS,
            "mt": QuantityUnit.MT,
            "metric ton": QuantityUnit.MT,
            "metric tons": QuantityUnit.MT,
            "ton": QuantityUnit.MT,
            "tons": QuantityUnit.MT,
            "bags": QuantityUnit.BAGS,
            "bag": QuantityUnit.BAGS,
            "kg": QuantityUnit.KG,
            "kgs": QuantityUnit.KG,
        }
        if cleaned in mapping:
            return mapping[cleaned]
        for member in QuantityUnit:
            if member.value.lower() == cleaned:
                return member
    return v


class GateInwardCreate(BaseModel):
    # Channel & Mandi (PDF Specifics)
    procurement_channel: ProcurementChannel = Field(
        ...,
        description="Channel of procurement: Government Tender or Private Vendor (Mandatory)",
        examples=["Government Tender", "Private Vendor"],
    )
    mandi_name: str | None = Field(default=None, max_length=150, description="Mandi yard of origin")
    tender_number: str | None = Field(default=None, max_length=100, description="Government Tender number / Challan receipt")
    unit_price: Decimal | None = Field(default=None, ge=0, description="Price per kg or quintal for private vendor / tender")

    vehicle_number: str = Field(..., min_length=4, max_length=20, examples=["UP32AB1234"])
    driver_name: str | None = Field(default="Driver", max_length=100)
    driver_mobile: str | None = Field(default=None, max_length=15)
    transporter_name: str | None = Field(default=None, max_length=150)
    material_type: MaterialType = MaterialType.PADDY
    material_type_other: str | None = Field(default=None, max_length=100)
    source_type: SourceType = SourceType.SUPPLIER
    source_name: str | None = Field(default=None, max_length=150)
    source_location: str | None = Field(default=None, max_length=255)
    reference_number: str | None = Field(default=None, max_length=100)
    challan_number: str | None = Field(default=None, max_length=100)
    expected_quantity: Decimal | None = Field(default=None, ge=0)
    expected_quantity_unit: QuantityUnit = QuantityUnit.QUINTALS
    expected_bags: int | None = Field(default=None, ge=0)
    arrival_date_time: datetime | None = None
    remarks: str | None = None

    @field_validator("procurement_channel", mode="before")
    @classmethod
    def validate_procurement_channel(cls, v: Any) -> Any:
        if v is None or (isinstance(v, str) and not v.strip()):
            raise ValueError("Procurement channel is mandatory. Please select 'Government Tender' or 'Private Vendor'.")
        normalized = _normalize_procurement_channel(v)
        if not isinstance(normalized, ProcurementChannel):
            try:
                normalized = ProcurementChannel(str(v).strip())
            except Exception:
                raise ValueError("Invalid procurement channel. Must be 'Government Tender' or 'Private Vendor'.")
        return normalized

    @field_validator("material_type", mode="before")
    @classmethod
    def validate_material_type(cls, v: Any) -> Any:
        return _normalize_material_type(v)

    @field_validator("source_type", mode="before")
    @classmethod
    def validate_source_type(cls, v: Any) -> Any:
        return _normalize_source_type(v)

    @field_validator("expected_quantity_unit", mode="before")
    @classmethod
    def validate_quantity_unit(cls, v: Any) -> Any:
        if v is None or v == "":
            return QuantityUnit.QUINTALS
        return _normalize_quantity_unit(v)

    @field_validator("expected_quantity", mode="before")
    @classmethod
    def validate_expected_quantity(cls, v: Any) -> Any:
        if v == "" or v is None:
            return None
        return v

    @field_validator("expected_bags", mode="before")
    @classmethod
    def validate_expected_bags(cls, v: Any) -> Any:
        if v == "" or v is None:
            return None
        return v

    @field_validator("driver_name", mode="before")
    @classmethod
    def validate_driver_name(cls, v: Any) -> Any:
        if isinstance(v, str) and not v.strip():
            return "Driver"
        return v or "Driver"

    @field_validator(
        "reference_number",
        "challan_number",
        "material_type_other",
        "remarks",
        "mandi_name",
        "tender_number",
        "driver_mobile",
        "transporter_name",
        "source_name",
        "source_location",
        mode="before",
    )
    @classmethod
    def empty_str_to_none(cls, v: Any) -> Any:
        if isinstance(v, str) and not v.strip():
            return None
        return v


class GateInwardUpdate(BaseModel):
    procurement_channel: ProcurementChannel | None = None
    mandi_name: str | None = None
    tender_number: str | None = None
    unit_price: Decimal | None = None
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

    @field_validator("material_type", mode="before")
    @classmethod
    def validate_material_type(cls, v: Any) -> Any:
        if v is None:
            return None
        return _normalize_material_type(v)

    @field_validator("source_type", mode="before")
    @classmethod
    def validate_source_type(cls, v: Any) -> Any:
        if v is None:
            return None
        return _normalize_source_type(v)

    @field_validator("expected_quantity_unit", mode="before")
    @classmethod
    def validate_quantity_unit(cls, v: Any) -> Any:
        if v is None or v == "":
            return None
        return _normalize_quantity_unit(v)

    @field_validator("expected_quantity", mode="before")
    @classmethod
    def validate_expected_quantity(cls, v: Any) -> Any:
        if v == "" or v is None:
            return None
        return v

    @field_validator("expected_bags", mode="before")
    @classmethod
    def validate_expected_bags(cls, v: Any) -> Any:
        if v == "" or v is None:
            return None
        return v

    @field_validator("driver_name", mode="before")
    @classmethod
    def validate_driver_name(cls, v: Any) -> Any:
        if isinstance(v, str) and not v.strip():
            return "Driver"
        return v or "Driver"

    @field_validator(
        "reference_number",
        "challan_number",
        "material_type_other",
        "remarks",
        "mandi_name",
        "tender_number",
        "driver_mobile",
        "transporter_name",
        "source_name",
        "source_location",
        mode="before",
    )
    @classmethod
    def empty_str_to_none(cls, v: Any) -> Any:
        if isinstance(v, str) and not v.strip():
            return None
        return v



class GateInwardCancel(BaseModel):
    reason: str = Field(..., min_length=3, max_length=500)


class GateInwardOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    gate_token: str
    procurement_channel: str = "Government Tender"
    mandi_name: str | None = None
    tender_number: str | None = None
    unit_price: Decimal | None = None
    arrival_date_time: datetime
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
    expected_quantity_unit: str
    expected_bags: int | None = None
    status: str
    remarks: str | None = None
    created_at: datetime
    created_by: int | None = None
    created_by_name: str | None = None
    cancellation_reason: str | None = None
    cancelled_at: datetime | None = None
    barcode_data: str | None = None
    barcode_image: str | None = None


class GatePassOut(BaseModel):
    gate_token: str
    mill_name: str = "Kongos Rice Mill"
    procurement_channel: str = "Government Tender"
    mandi_name: str | None = None
    tender_number: str | None = None
    unit_price: Decimal | None = None
    arrival_date_time: datetime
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


# ========================================================
# Revised Workflow: Step 2 Gate Entry Schemas
# ========================================================

class GateGuardVehicleEntryCreate(BaseModel):
    vehicle_number: str = Field(..., min_length=4, max_length=20, examples=["UP32AB1234"])
    gate_token: str | None = Field(default=None, description="Optional Gate Token if scanning barcode")
    remarks: str | None = Field(default=None, max_length=500)


class GateGuardVehicleVerifyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    inward_id: int
    gate_token: str
    vehicle_number: str
    driver_name: str
    transporter_name: str | None = None
    material_type: str
    procurement_channel: str
    gross_weight_kg: Decimal | None = None
    gate_entry_date_time: datetime | None = None
    status: str
    remarks: str | None = None
    gate_verified_by_name: str | None = None


class GateGuardEntryUpdate(BaseModel):
    driver_name: str | None = Field(default=None, min_length=2, max_length=100)
    driver_mobile: str | None = Field(default=None, max_length=15)
    transporter_name: str | None = Field(default=None, max_length=150)
    challan_number: str | None = Field(default=None, max_length=100)
    gate_entry_date_time: datetime | None = None
    remarks: str | None = Field(default=None, max_length=500)


class GateGuardGodownStockItem(BaseModel):
    godown_id: int
    godown_name: str
    available_kg: Decimal = Decimal("0.00")
    available_bags: int = 0


class GateGuardRecentEntryItem(BaseModel):
    inward_id: int
    gate_token: str
    vehicle_number: str
    driver_name: str
    material_type: str
    procurement_channel: str
    gross_weight_kg: Decimal | None = None
    godown_number: str | None = None
    gate_entry_date_time: datetime | None = None
    status: str
    verified_by_name: str | None = None


class GateGuardDashboardOut(BaseModel):
    target_date: date
    guard_id: int
    guard_name: str
    role: str

    # Core Gate Entry Completion Counts
    total_gate_entries_done: int = 0
    today_gate_entries_done: int = 0
    my_total_gate_entries_done: int = 0
    my_today_gate_entries_done: int = 0

    # Operational Queues & Mill Status Counts
    pending_gate_verification_count: int = 0
    trucks_inside_mill_count: int = 0
    completed_exited_trucks_count: int = 0
    cancelled_entries_count: int = 0
    legacy_registered_entries_count: int = 0

    # Procurement Breakdown & Gross Weight Verified Today
    government_channel_entries_count: int = 0
    private_channel_entries_count: int = 0
    today_total_gross_weight_kg: Decimal = Decimal("0.00")
    today_total_gross_weight_mt: Decimal = Decimal("0.000")

    # Godown Unloading & Stock Summary
    pending_godown_unloading_count: int = 0
    godown_unloaded_today_count: int = 0
    godown_stock_summary: list[GateGuardGodownStockItem] = []

    # Recent Verified Gate Entries Activity Feed
    recent_gate_entries: list[GateGuardRecentEntryItem] = []

