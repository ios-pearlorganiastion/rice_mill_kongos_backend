from datetime import date
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class MachineCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    code: str = Field(min_length=2, max_length=30)
    capacity_tph: Decimal = Decimal("0.00")


class MachineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    code: str
    capacity_tph: Decimal
    is_active: bool


class MillingBatchCreate(BaseModel):
    batch_date: Optional[date] = None
    machine_id: int
    shift_id: Optional[int] = None
    supervisor_id: Optional[int] = None
    input_paddy_kg: Decimal = Field(gt=0)
    variety: Optional[str] = None
    godown_id: Optional[int] = None
    manpower_user_ids: list[int] = []
    notes: Optional[str] = None


class MillingOutputItemCreate(BaseModel):
    output_type: str  # HEAD_RICE, BROKEN_RICE, HUSK, BRAN, DUST
    grade: Optional[str] = None
    quantity_kg: Decimal = Field(gt=0)
    unit_price: Decimal = Decimal("0.00")
    disposition_status: str = "STOCK"
    notes: Optional[str] = None


class MillingCompleteRequest(BaseModel):
    outputs: list[MillingOutputItemCreate] = Field(min_length=1)


class MillingOutputOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    output_type: str
    grade: Optional[str] = None
    quantity_kg: Decimal
    packed_kg: Decimal = Decimal("0.00")
    yield_percent: Decimal
    unit_price: Decimal
    disposition_status: str
    notes: Optional[str] = None


class MillingInputOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    paddy_lot_id: int
    issued_kg: Decimal


class MillingManpowerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    role_in_batch: str


class MillingBatchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    batch_number: str
    batch_date: date
    machine_id: int
    machine_name: Optional[str] = None
    shift_id: Optional[int] = None
    supervisor_id: Optional[int] = None
    input_paddy_kg: Decimal
    total_output_kg: Decimal
    head_rice_recovery_percent: Decimal
    status: str
    notes: Optional[str] = None
    inputs: list[MillingInputOut] = []
    manpower: list[MillingManpowerOut] = []
    outputs: list[MillingOutputOut] = []


class MillingOutputStockItem(BaseModel):
    output_id: int
    batch_id: int
    batch_number: str
    batch_date: date
    output_type: str
    grade: Optional[str] = None
    quantity_kg: Decimal
    packed_kg: Decimal
    available_kg: Decimal
    disposition_status: str


class MillingSummaryGroup(BaseModel):
    group_id: Optional[int] = None
    group_name: str
    batches_count: int
    total_input_kg: Decimal
    total_output_kg: Decimal
    avg_head_rice_recovery_percent: Decimal
    head_rice_kg: Decimal
    broken_rice_kg: Decimal
    husk_kg: Decimal
    bran_kg: Decimal
    dust_kg: Decimal


class MillingProductionSummaryOut(BaseModel):
    from_date: Optional[date] = None
    to_date: Optional[date] = None
    total_batches: int
    total_input_kg: Decimal
    total_output_kg: Decimal
    overall_head_rice_recovery_percent: Decimal
    by_machine: list[MillingSummaryGroup] = []
    by_shift: list[MillingSummaryGroup] = []
