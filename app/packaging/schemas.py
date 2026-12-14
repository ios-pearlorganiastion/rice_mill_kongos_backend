from datetime import date
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class BrandCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    code: str = Field(min_length=2, max_length=30)


class BrandOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    code: str
    is_active: bool


class GradeCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    code: str = Field(min_length=1, max_length=30)


class GradeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    code: str
    is_active: bool


class PackagingTypeCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    code: str = Field(min_length=2, max_length=30)
    bag_weight_kg: Decimal = Decimal("0.00")
    is_loose: bool = False


class PackagingTypeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    code: str
    bag_weight_kg: Decimal
    is_loose: bool
    is_active: bool


class FinishedGoodsCreate(BaseModel):
    sku_code: str = Field(min_length=2, max_length=50)
    name: str = Field(min_length=2, max_length=150)
    brand_id: int
    grade_id: int
    packaging_type_id: int
    default_rate_per_kg: Decimal = Decimal("0.00")


class FinishedGoodsOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    sku_code: str
    name: str
    brand_id: int
    grade_id: int
    packaging_type_id: int
    default_rate_per_kg: Decimal
    is_active: bool


class FinishedBatchCreate(BaseModel):
    packed_date: Optional[date] = None
    finished_goods_id: int
    godown_id: int
    milling_batch_id: Optional[int] = None
    total_bags: int = Field(ge=0, default=0)
    net_weight_kg: Optional[Decimal] = None
    notes: Optional[str] = None


class FinishedBatchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    batch_number: str
    packed_date: date
    finished_goods_id: int
    sku_name: Optional[str] = None
    godown_id: int
    milling_batch_id: Optional[int] = None
    total_bags: int
    available_bags: int
    reserved_bags: int
    net_weight_kg: Decimal
    available_weight_kg: Decimal
    status: str
    notes: Optional[str] = None


class FinishedTransferCreate(BaseModel):
    batch_id: int
    target_godown_id: int
    bags_count: int = Field(ge=0, default=0)
    weight_kg: Decimal = Field(gt=0)
    transfer_date: Optional[date] = None
    remarks: Optional[str] = None


class FinishedAdjustmentCreate(BaseModel):
    batch_id: int
    adjustment_bags: int = 0
    adjustment_kg: Decimal
    adjustment_date: Optional[date] = None
    remarks: str = Field(min_length=3, max_length=255)


class FinishedMovementOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    movement_number: str
    movement_date: date
    movement_type: str
    direction: str
    batch_id: int
    godown_id: int
    bags_count: int
    weight_kg: Decimal
    balance_after_kg: Decimal
    reference_type: Optional[str] = None
    reference_id: Optional[int] = None
    remarks: Optional[str] = None
