from datetime import date
from decimal import Decimal
from typing import Optional

from sqlalchemy import Boolean, Date, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base_model import AuditMixin
from app.core.database import Base


class RiceBrand(Base, AuditMixin):
    __tablename__ = "rice_brands"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class RiceGrade(Base, AuditMixin):
    __tablename__ = "rice_grades"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class PackagingType(Base, AuditMixin):
    __tablename__ = "packaging_types"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False, index=True)
    bag_weight_kg: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    is_loose: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class FinishedGoodsItem(Base, AuditMixin):
    __tablename__ = "finished_goods_master"

    id: Mapped[int] = mapped_column(primary_key=True)
    sku_code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    brand_id: Mapped[int] = mapped_column(ForeignKey("rice_brands.id"), nullable=False, index=True)
    grade_id: Mapped[int] = mapped_column(ForeignKey("rice_grades.id"), nullable=False, index=True)
    packaging_type_id: Mapped[int] = mapped_column(ForeignKey("packaging_types.id"), nullable=False, index=True)
    default_rate_per_kg: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    brand: Mapped["RiceBrand"] = relationship()
    grade: Mapped["RiceGrade"] = relationship()
    packaging_type: Mapped["PackagingType"] = relationship()


class FinishedStockBatch(Base, AuditMixin):
    __tablename__ = "finished_stock_batches"

    id: Mapped[int] = mapped_column(primary_key=True)
    batch_number: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    packed_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    finished_goods_id: Mapped[int] = mapped_column(ForeignKey("finished_goods_master.id"), nullable=False, index=True)
    godown_id: Mapped[int] = mapped_column(ForeignKey("godowns.id"), nullable=False, index=True)
    milling_batch_id: Mapped[Optional[int]] = mapped_column(ForeignKey("milling_batches.id", ondelete="SET NULL"), nullable=True, index=True)
    total_bags: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    available_bags: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    reserved_bags: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    net_weight_kg: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    available_weight_kg: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="AVAILABLE", nullable=False, index=True)  # AVAILABLE, PARTIAL, EXHAUSTED
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    finished_goods: Mapped["FinishedGoodsItem"] = relationship()


class FinishedStockMovement(Base, AuditMixin):
    __tablename__ = "finished_stock_movements"

    id: Mapped[int] = mapped_column(primary_key=True)
    movement_number: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    movement_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    movement_type: Mapped[str] = mapped_column(String(30), nullable=False, index=True)  # PACKING_IN, TRANSFER_OUT, TRANSFER_IN, ADJUSTMENT, DISPATCH_OUT
    direction: Mapped[str] = mapped_column(String(10), nullable=False)  # IN, OUT
    batch_id: Mapped[int] = mapped_column(ForeignKey("finished_stock_batches.id"), nullable=False, index=True)
    godown_id: Mapped[int] = mapped_column(ForeignKey("godowns.id"), nullable=False, index=True)
    bags_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    weight_kg: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    balance_after_kg: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    reference_type: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    reference_id: Mapped[Optional[int]] = mapped_column(nullable=True)
    remarks: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
