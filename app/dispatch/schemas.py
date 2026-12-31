from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class SalesOrderItemCreate(BaseModel):
    finished_goods_id: int
    ordered_bags: int = Field(ge=0, default=0)
    ordered_kg: Decimal = Field(gt=0)
    rate_per_kg: Decimal = Field(gt=0)
    gst_percent: Decimal = Decimal("0.00")


class SalesOrderCreate(BaseModel):
    order_date: Optional[date] = None
    expected_dispatch_date: Optional[date] = None
    buyer_id: int
    items: list[SalesOrderItemCreate] = Field(min_length=1)
    notes: Optional[str] = None


class SalesOrderItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    finished_goods_id: int
    ordered_bags: int
    ordered_kg: Decimal
    rate_per_kg: Decimal
    gst_percent: Decimal
    line_total: Decimal


class SalesOrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    order_number: str
    order_date: date
    expected_dispatch_date: Optional[date] = None
    buyer_id: int
    buyer_name: Optional[str] = None
    total_bags: int
    total_weight_kg: Decimal
    total_amount: Decimal
    status: str
    notes: Optional[str] = None
    items: list[SalesOrderItemOut] = []


class DispatchCreate(BaseModel):
    dispatch_date: Optional[date] = None
    sales_order_id: int
    vehicle_number: str = Field(min_length=3, max_length=30)
    driver_name: Optional[str] = None
    driver_phone: Optional[str] = None
    transporter_name: Optional[str] = None
    source_godown_id: Optional[int] = None
    payment_mode: Optional[str] = None  # CASH, UPI, RTGS, NEFT, IMPS, CHEQUE, CREDIT
    advance_paid_amount: Decimal = Field(ge=0, default=Decimal("0.00"))
    notes: Optional[str] = None


class DispatchWeighmentLRUpdate(BaseModel):
    tare_weight_kg: Decimal = Field(ge=0)
    gross_weight_kg: Decimal = Field(gt=0)
    lr_number: Optional[str] = None
    lr_date: Optional[date] = None


class DispatchAllocationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    finished_batch_id: int
    allocated_bags: int
    allocated_kg: Decimal


class DispatchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    dispatch_number: str
    loading_slip_number: str
    dispatch_date: date
    sales_order_id: int
    vehicle_number: str
    driver_name: Optional[str] = None
    driver_phone: Optional[str] = None
    transporter_name: Optional[str] = None
    lr_number: Optional[str] = None
    lr_date: Optional[date] = None
    tare_weight_kg: Optional[Decimal] = None
    gross_weight_kg: Optional[Decimal] = None
    net_weight_kg: Optional[Decimal] = None
    sales_invoice_id: Optional[int] = None
    source_godown_id: Optional[int] = None
    payment_mode: Optional[str] = None
    advance_paid_amount: Decimal = Decimal("0.00")
    pending_amount: Decimal = Decimal("0.00")
    payment_status: str = "UNPAID"
    godown_verified_by: Optional[int] = None
    godown_verified_at: Optional[datetime] = None
    weighbridge_verified_by: Optional[int] = None
    weighbridge_verified_at: Optional[datetime] = None
    accounts_verified_by: Optional[int] = None
    accounts_verified_at: Optional[datetime] = None
    verification_notes: Optional[str] = None
    gate_pass_number: Optional[str] = None
    gate_pass_issued_at: Optional[datetime] = None
    gate_exit_verified_by: Optional[int] = None
    gate_exit_at: Optional[datetime] = None
    gate_exit_remarks: Optional[str] = None
    status: str
    notes: Optional[str] = None
    allocations: list[DispatchAllocationOut] = []


class DispatchVerifyRequest(BaseModel):
    notes: Optional[str] = None


class DispatchAccountsVerifyRequest(BaseModel):
    payment_mode: Optional[str] = None  # CASH, UPI, RTGS, NEFT, IMPS, CHEQUE, CREDIT
    advance_paid_amount: Optional[Decimal] = Field(default=None, ge=0)
    credit_approved: bool = False
    notes: Optional[str] = None


class DispatchGateExitRequest(BaseModel):
    remarks: Optional[str] = None


class OutboundGatePassOut(BaseModel):
    dispatch_id: int
    dispatch_number: str
    loading_slip_number: str
    gate_pass_number: str
    gate_pass_issued_at: Optional[datetime] = None
    barcode_data: str
    barcode_image: str
    sales_order_id: int
    order_number: Optional[str] = None
    buyer_id: int
    buyer_name: Optional[str] = None
    buyer_phone: Optional[str] = None
    buyer_address: Optional[str] = None
    source_godown_id: Optional[int] = None
    source_godown_name: Optional[str] = None
    vehicle_number: str
    driver_name: Optional[str] = None
    driver_phone: Optional[str] = None
    transporter_name: Optional[str] = None
    total_bags: int = 0
    total_weight_kg: Decimal = Decimal("0.00")
    total_order_amount: Decimal = Decimal("0.00")
    payment_mode: Optional[str] = None
    advance_paid_amount: Decimal = Decimal("0.00")
    pending_amount: Decimal = Decimal("0.00")
    payment_status: str = "UNPAID"
    tare_weight_kg: Optional[Decimal] = None
    gross_weight_kg: Optional[Decimal] = None
    net_weight_kg: Optional[Decimal] = None
    lr_number: Optional[str] = None
    status: str
    gate_exit_verified_by: Optional[int] = None
    gate_exit_at: Optional[datetime] = None
