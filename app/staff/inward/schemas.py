from datetime import datetime
from decimal import Decimal
from pydantic import BaseModel, ConfigDict, Field


# =========================================================================
# 1. Labor Rates Schemas
# =========================================================================

class LaborRateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    high_let_rate: Decimal
    low_let_rate: Decimal
    currency: str = "INR"
    is_active: bool = True
    remarks: str | None = None
    last_updated_at: datetime | None = None
    last_updated_by: str | None = None


class LaborRateUpdate(BaseModel):
    high_let_rate: Decimal = Field(gt=0, description="Rate per high-let bag in INR")
    low_let_rate: Decimal = Field(gt=0, description="Rate per low-let bag in INR")
    remarks: str | None = Field(default=None, description="Optional reason or note")


# =========================================================================
# 2. Quality Check Schemas
# =========================================================================

class QualityCheckCreate(BaseModel):
    moisture_percent: Decimal = Field(ge=0, le=100, description="Moisture percentage (2 decimals)")
    product_ratio_percent: Decimal = Field(ge=0, le=100, description="Product ratio percentage (2 decimals)")
    bata_kg: Decimal = Field(default=Decimal("0.00"), ge=0, description="Manual weight deduction in kg")
    remarks: str | None = None


class QualityCheckOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    inward_id: int
    qc_stage: str
    moisture_percent: Decimal
    product_ratio_percent: Decimal
    bata_kg: Decimal
    inspector_name: str | None = None
    inspected_at: datetime
    remarks: str | None = None


class QualityCheckSummaryOut(BaseModel):
    token: str
    vehicle_number: str
    initial_qc: QualityCheckOut | None = None
    final_qc: QualityCheckOut | None = None
    display_avg_moisture: Decimal | None = None
    display_avg_ratio: Decimal | None = None
    total_bata_kg: Decimal = Decimal("0.00")


# =========================================================================
# 3. Godown Unloading Schemas
# =========================================================================

class GodownUnloadingCreate(BaseModel):
    high_let_bags: int = Field(ge=0, description="Number of High-Let bags")
    low_let_bags: int = Field(ge=0, description="Number of Low-Let bags")
    godown_number: str = Field(default="Godown-1", max_length=100)
    supervisor_notes: str | None = None


class GodownUnloadingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    inward_id: int
    token: str
    high_let_bags: int
    low_let_bags: int
    total_bags: int
    godown_number: str
    supervisor_name: str | None = None
    unloaded_at: datetime
    supervisor_notes: str | None = None


# =========================================================================
# 4. Tare Weighment Schemas
# =========================================================================

class TareWeighmentCreate(BaseModel):
    tare_weight_kg: Decimal = Field(gt=0, description="Empty truck weight in kg")
    manual_override: bool = False
    operator_remarks: str | None = None


class TareWeighmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    inward_id: int
    token: str
    vehicle_number: str
    gross_weight_kg: Decimal
    tare_weight_kg: Decimal
    tare_slip_number: str
    net_weight_kg: Decimal
    recorded_at: datetime


# =========================================================================
# 5. Shortage Check Schema
# =========================================================================

class ShortageCheckOut(BaseModel):
    token: str
    vehicle_number: str
    procurement_channel: str
    tender_number: str | None = None
    challan_quantity_kg: Decimal | None = None
    actual_net_weight_kg: Decimal
    difference_kg: Decimal | None = None
    difference_percentage: Decimal | None = None
    alert_level: str  # RED_SHORTAGE, YELLOW_EXCESS, GREEN_MATCH, NONE
    alert_message: str


# =========================================================================
# 6. Invoices Schemas
# =========================================================================

class InvoiceAuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    field_name: str
    old_value: str
    new_value: str
    reason: str
    modified_by_name: str | None = None
    created_at: datetime


class InvoiceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    invoice_number: str
    inward_id: int
    gate_token: str
    invoice_type: str
    procurement_channel: str
    payee_name: str
    gross_weight_kg: Decimal | None = None
    tare_weight_kg: Decimal | None = None
    bata_deduction_kg: Decimal | None = None
    net_weight_kg: Decimal | None = None
    rate_per_kg: Decimal | None = None
    high_let_bags: int | None = None
    high_let_rate: Decimal | None = None
    low_let_bags: int | None = None
    low_let_rate: Decimal | None = None
    subtotal_amount: Decimal
    total_amount: Decimal
    status: str
    is_overridden: bool
    override_reason: str | None = None
    challan_quantity_kg: Decimal | None = None
    shortage_kg: Decimal | None = None
    shortage_alert_level: str
    avg_moisture_percent: Decimal | None = None
    avg_ratio_percent: Decimal | None = None
    notes: str | None = None
    created_at: datetime
    audit_logs: list[InvoiceAuditLogOut] = []


class InwardInvoicesOverviewOut(BaseModel):
    token: str
    vehicle_number: str
    procurement_channel: str
    current_stage: str
    invoice_1_labor: InvoiceOut | None = None
    invoice_2_material: InvoiceOut | None = None
    shortage_check: ShortageCheckOut | None = None


class InvoiceManualOverrideRequest(BaseModel):
    override_net_weight_kg: Decimal | None = None
    override_rate_per_kg: Decimal | None = None
    override_high_let_bags: int | None = None
    override_low_let_bags: int | None = None
    override_high_let_rate: Decimal | None = None
    override_low_let_rate: Decimal | None = None
    override_bata_kg: Decimal | None = None
    override_total_amount: Decimal | None = None
    adjustment_reason: str = Field(min_length=3, description="Mandatory audit trail reason for adjustment")


class InwardFinalizeRequest(BaseModel):
    approval_notes: str | None = None
    payment_mode: str = "BANK_TRANSFER"


class InwardInvoiceSummaryItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    invoice_number: str
    token: str
    vehicle_number: str
    invoice_type: str
    procurement_channel: str
    payee_name: str
    net_weight_kg: Decimal | None = None
    total_amount: Decimal
    status: str
    is_overridden: bool
    shortage_alert_level: str
    created_at: datetime


class InwardTokenItem(BaseModel):
    inward_id: int
    gate_token: str
    vehicle_number: str
    label: str
    driver_name: str
    material_type: str
    procurement_channel: str
    mandi_name: str | None = None
    status: str
    is_godown_unloaded: bool = False
    arrival_date_time: datetime


class InwardTokenListResponse(BaseModel):
    total: int
    items: list[InwardTokenItem]
