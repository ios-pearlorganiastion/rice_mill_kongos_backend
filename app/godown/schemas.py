from datetime import date
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class GodownCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    code: str = Field(min_length=2, max_length=30)
    godown_type: str = "RAW_PADDY"
    capacity_kg: Decimal = Decimal("0.00")
    location: Optional[str] = None
    incharge_user_id: Optional[int] = None


class GodownOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    code: str
    godown_type: str
    capacity_kg: Decimal
    location: Optional[str] = None
    incharge_user_id: Optional[int] = None
    is_active: bool


class PaddyLotCreate(BaseModel):
    godown_id: int
    inward_id: Optional[int] = None
    inward_invoice_id: Optional[int] = None
    variety: str = "Standard Paddy"
    moisture_percent: Optional[Decimal] = None
    initial_kg: Optional[Decimal] = None
    initial_bags: int = Field(ge=0, default=0)
    received_date: Optional[date] = None
    notes: Optional[str] = None


class PaddyLotOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    lot_number: str
    godown_id: int
    godown_name: Optional[str] = None
    inward_id: Optional[int] = None
    inward_invoice_id: Optional[int] = None
    variety: str
    moisture_percent: Optional[Decimal] = None
    initial_kg: Decimal
    available_kg: Decimal
    initial_bags: int = 0
    available_bags: int = 0
    received_date: date
    status: str
    notes: Optional[str] = None


class GodownTransferCreate(BaseModel):
    paddy_lot_id: int
    target_godown_id: int
    quantity_kg: Decimal = Field(gt=0)
    bags_count: int = Field(ge=0, default=0)
    transfer_date: Optional[date] = None
    remarks: Optional[str] = None


class StockAdjustmentCreate(BaseModel):
    paddy_lot_id: int
    adjustment_kg: Decimal  # positive adds stock, negative reduces stock
    adjustment_bags: int = 0
    adjustment_date: Optional[date] = None
    remarks: str = Field(min_length=3, max_length=255)


class FifoIssueRequest(BaseModel):
    quantity_kg: Decimal = Field(gt=0)
    variety: Optional[str] = None
    godown_id: Optional[int] = None
    issue_date: Optional[date] = None
    reference_type: str = "MILL_ISSUE"
    reference_id: Optional[int] = None
    remarks: Optional[str] = None


class FifoAllocationOut(BaseModel):
    paddy_lot_id: int
    lot_number: str
    godown_id: int
    issued_kg: Decimal
    remaining_lot_kg: Decimal


class GodownMovementOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    movement_number: str
    movement_date: date
    movement_type: str
    direction: str
    godown_id: int
    paddy_lot_id: int
    quantity_kg: Decimal
    bags_count: int = 0
    balance_after_kg: Decimal
    reference_type: Optional[str] = None
    reference_id: Optional[int] = None
    remarks: Optional[str] = None


class GodownStockSummaryRow(BaseModel):
    godown_id: int
    godown_name: str
    godown_code: str
    godown_type: str
    capacity_kg: Decimal
    available_kg: Decimal
    available_bags: int = 0
    active_lots: int


class GodownMachineIssueBreakdown(BaseModel):
    machine_id: int
    machine_name: str
    issued_kg: Decimal
    batches_count: int


class GodownAnalyticsRow(BaseModel):
    period_label: str
    godown_id: int
    godown_name: str
    received_kg: Decimal
    received_bags: int
    issued_to_mill_kg: Decimal
    issued_to_mill_bags: int
    by_machine: list[GodownMachineIssueBreakdown] = []
