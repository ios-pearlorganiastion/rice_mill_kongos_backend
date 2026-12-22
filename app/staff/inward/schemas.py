from datetime import date, datetime
from decimal import Decimal
from typing import Literal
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
    gate_token: str | None = None
    vehicle_number: str | None = None
    material_type: str | None = None
    qc_stage: str
    moisture_percent: Decimal
    product_ratio_percent: Decimal
    bata_kg: Decimal
    inspector_name: str | None = None
    inspected_at: datetime
    remarks: str | None = None
    sample_photo_url: str | None = None
    decision: str = "APPROVED"
    is_flagged: bool = False
    flag_reason: str | None = None
    admin_review_status: str | None = None
    admin_reviewed_by_name: str | None = None
    admin_reviewed_at: datetime | None = None
    admin_review_notes: str | None = None


class QualityCheckUpdate(BaseModel):
    moisture_percent: Decimal | None = Field(default=None, ge=0, le=100)
    product_ratio_percent: Decimal | None = Field(default=None, ge=0, le=100)
    bata_kg: Decimal | None = Field(default=None, ge=0)
    remarks: str | None = None
    reason: str = Field(default="QC correction by checker", min_length=3, max_length=500)


class QCDecisionRequest(BaseModel):
    qc_stage: Literal["INITIAL_QC", "FINAL_QC"] = "INITIAL_QC"
    decision: Literal["APPROVED", "ON_HOLD", "REJECTED"]
    reason: str = Field(..., min_length=3, max_length=500, description="Reason for hold/rejection or approval note")


class QCStandardUpsertRequest(BaseModel):
    material_type: str = Field(..., min_length=1, max_length=100, description="Material name e.g. Paddy, Wheat, or DEFAULT")
    max_moisture_percent: Decimal = Field(..., ge=0, le=100)
    min_product_ratio_percent: Decimal = Field(..., ge=0, le=100)
    max_bata_kg: Decimal = Field(..., ge=0)
    is_active: bool = True


class QCStandardOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    material_type: str
    max_moisture_percent: Decimal
    min_product_ratio_percent: Decimal
    max_bata_kg: Decimal
    is_active: bool
    updated_at: datetime | None = None
    updated_by_name: str | None = None


class AdminQCReviewRequest(BaseModel):
    action: Literal["ADMIN_APPROVED", "RECHECK_REQUESTED", "REJECTED"]
    notes: str = Field(..., min_length=3, max_length=500)


class AdminQCOverrideRequest(BaseModel):
    moisture_percent: Decimal | None = Field(default=None, ge=0, le=100)
    product_ratio_percent: Decimal | None = Field(default=None, ge=0, le=100)
    bata_kg: Decimal | None = Field(default=None, ge=0)
    decision: Literal["APPROVED", "ON_HOLD", "REJECTED"] | None = None
    remarks: str | None = None
    reason: str = Field(..., min_length=3, max_length=500, description="Mandatory audit reason for admin override")


class QCAuditLogOut(BaseModel):
    id: int
    qc_id: int
    inward_id: int
    action: str
    field_name: str
    old_value: str
    new_value: str
    reason: str
    modified_by_name: str | None = None
    created_at: datetime


class CheckerDashboardOut(BaseModel):
    target_date: date
    checker_id: int
    checker_name: str
    role: str
    total_qc_checks: int = 0
    today_qc_checks: int = 0
    initial_qc_count: int = 0
    final_qc_count: int = 0
    my_total_qc_checks: int = 0
    my_today_qc_checks: int = 0
    pending_initial_qc_count: int = 0
    pending_final_qc_count: int = 0
    flagged_qc_count: int = 0
    on_hold_count: int = 0
    rejected_count: int = 0
    today_avg_moisture: Decimal = Decimal("0.00")
    today_avg_ratio: Decimal = Decimal("0.00")
    today_total_bata_kg: Decimal = Decimal("0.00")


class CheckerQueueItemOut(BaseModel):
    inward_id: int
    gate_token: str
    vehicle_number: str
    driver_name: str
    material_type: str
    procurement_channel: str
    mandi_name: str | None = None
    entry_status: str
    has_initial_qc: bool = False
    has_final_qc: bool = False
    qc_stage_needed: str
    is_flagged: bool = False
    latest_decision: str | None = None
    arrival_date_time: datetime


class CheckerQueueListResponse(BaseModel):
    total: int
    items: list[CheckerQueueItemOut]


class InspectorAnalyticsItem(BaseModel):
    inspector_id: int
    inspector_name: str
    total_checks: int
    avg_moisture_percent: Decimal
    avg_ratio_percent: Decimal
    total_bata_kg: Decimal
    flagged_count: int


class MandiQCAnalyticsItem(BaseModel):
    mandi_name: str
    total_checks: int
    avg_moisture_percent: Decimal
    avg_ratio_percent: Decimal
    total_bata_kg: Decimal
    flagged_count: int


class AdminQCAnalyticsOut(BaseModel):
    total_checks: int
    today_checks: int
    flagged_count: int
    pending_admin_review_count: int
    on_hold_count: int
    rejected_count: int
    overall_avg_moisture: Decimal
    overall_avg_ratio: Decimal
    overall_total_bata_kg: Decimal
    inspector_breakdown: list[InspectorAnalyticsItem] = []
    mandi_breakdown: list[MandiQCAnalyticsItem] = []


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
    godown_id: int | None = Field(default=None, description="Optional target Godown ID from /godown/godowns")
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
    godown_id: int | None = None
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
    purchase_bill_id: int | None = None
    payment_status: str | None = None
    paid_amount: Decimal | None = None
    pending_amount: Decimal | None = None
    created_at: datetime
    audit_logs: list[InvoiceAuditLogOut] = []


class VehicleCreate(BaseModel):
    vehicle_number: str = Field(min_length=3, max_length=20)
    vehicle_type: str = "Truck"
    transporter_name: str | None = None
    default_driver_name: str | None = None
    default_driver_mobile: str | None = None
    capacity_kg: Decimal | None = None


class VehicleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    vehicle_number: str
    vehicle_type: str
    transporter_name: str | None = None
    default_driver_name: str | None = None
    default_driver_mobile: str | None = None
    capacity_kg: Decimal | None = None
    is_active: bool


class FarmerPurchaseEntryOut(BaseModel):
    inward_id: int
    gate_token: str
    arrival_date_time: datetime
    vehicle_number: str
    procurement_channel: str
    net_weight_kg: Decimal | None = None
    rate_per_kg: Decimal | None = None
    total_amount: Decimal = Decimal("0.00")
    paid_amount: Decimal = Decimal("0.00")
    pending_amount: Decimal = Decimal("0.00")
    payment_status: str = "NOT_BILLED"


class FarmerPurchaseHistoryOut(BaseModel):
    party_id: int
    farmer_name: str
    phone: str | None = None
    total_deliveries: int
    total_paddy_kg: Decimal
    total_billed_amount: Decimal
    total_paid_amount: Decimal
    total_pending_amount: Decimal
    deliveries: list[FarmerPurchaseEntryOut] = []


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
