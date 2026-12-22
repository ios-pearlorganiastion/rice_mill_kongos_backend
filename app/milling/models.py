from datetime import date
from decimal import Decimal
from typing import Optional

from sqlalchemy import Boolean, Date, ForeignKey, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base_model import AuditMixin
from app.core.database import Base


class MillingMachine(Base, AuditMixin):
    __tablename__ = "milling_machines"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False, index=True)
    capacity_tph: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class MillingBatch(Base, AuditMixin):
    __tablename__ = "milling_batches"

    id: Mapped[int] = mapped_column(primary_key=True)
    batch_number: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    batch_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    machine_id: Mapped[int] = mapped_column(ForeignKey("milling_machines.id"), nullable=False, index=True)
    shift_id: Mapped[Optional[int]] = mapped_column(ForeignKey("attendance_shifts.id", ondelete="SET NULL"), nullable=True, index=True)
    supervisor_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    input_paddy_kg: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    total_output_kg: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"), nullable=False)
    head_rice_recovery_percent: Mapped[Decimal] = mapped_column(Numeric(6, 2), default=Decimal("0.00"), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="RUNNING", nullable=False, index=True)  # PLANNED, RUNNING, COMPLETED
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    machine: Mapped["MillingMachine"] = relationship()
    inputs: Mapped[list["MillingBatchInput"]] = relationship(back_populates="batch", cascade="all, delete-orphan")
    manpower: Mapped[list["MillingBatchManpower"]] = relationship(back_populates="batch", cascade="all, delete-orphan")
    outputs: Mapped[list["MillingOutput"]] = relationship(back_populates="batch", cascade="all, delete-orphan")


class MillingBatchInput(Base, AuditMixin):
    __tablename__ = "milling_batch_inputs"

    id: Mapped[int] = mapped_column(primary_key=True)
    batch_id: Mapped[int] = mapped_column(ForeignKey("milling_batches.id", ondelete="CASCADE"), nullable=False, index=True)
    paddy_lot_id: Mapped[int] = mapped_column(ForeignKey("paddy_lots.id"), nullable=False, index=True)
    issued_kg: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)

    batch: Mapped["MillingBatch"] = relationship(back_populates="inputs")


class MillingBatchManpower(Base, AuditMixin):
    __tablename__ = "milling_batch_manpower"

    id: Mapped[int] = mapped_column(primary_key=True)
    batch_id: Mapped[int] = mapped_column(ForeignKey("milling_batches.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    role_in_batch: Mapped[str] = mapped_column(String(80), default="Operator", nullable=False)

    batch: Mapped["MillingBatch"] = relationship(back_populates="manpower")


class MillingOutput(Base, AuditMixin):
    __tablename__ = "milling_outputs"

    id: Mapped[int] = mapped_column(primary_key=True)
    batch_id: Mapped[int] = mapped_column(ForeignKey("milling_batches.id", ondelete="CASCADE"), nullable=False, index=True)
    output_type: Mapped[str] = mapped_column(String(30), nullable=False, index=True)  # HEAD_RICE, BROKEN_RICE, HUSK, BRAN, DUST
    grade: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    quantity_kg: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    packed_kg: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"), nullable=False)
    yield_percent: Mapped[Decimal] = mapped_column(Numeric(6, 2), default=Decimal("0.00"), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    disposition_status: Mapped[str] = mapped_column(String(30), default="STOCK", nullable=False)  # STOCK, SALE, RE_MILLING, FUEL, OIL_EXTRACTION, DISPOSAL
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    batch: Mapped["MillingBatch"] = relationship(back_populates="outputs")
