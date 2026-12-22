from datetime import date
from decimal import Decimal
from typing import Optional

from sqlalchemy import Boolean, Date, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base_model import AuditMixin
from app.core.database import Base


class Godown(Base, AuditMixin):
    __tablename__ = "godowns"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False, index=True)
    godown_type: Mapped[str] = mapped_column(String(30), default="RAW_PADDY", nullable=False, index=True)  # RAW_PADDY, FINISHED_RICE, GENERAL
    capacity_kg: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"), nullable=False)
    location: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    incharge_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class PaddyLot(Base, AuditMixin):
    __tablename__ = "paddy_lots"

    id: Mapped[int] = mapped_column(primary_key=True)
    lot_number: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    godown_id: Mapped[int] = mapped_column(ForeignKey("godowns.id"), nullable=False, index=True)
    inward_id: Mapped[Optional[int]] = mapped_column(ForeignKey("gate_inward_entries.id", ondelete="SET NULL"), nullable=True, index=True)
    inward_invoice_id: Mapped[Optional[int]] = mapped_column(ForeignKey("inward_invoices.id", ondelete="SET NULL"), nullable=True, index=True)
    variety: Mapped[str] = mapped_column(String(120), default="Standard Paddy", nullable=False)
    moisture_percent: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 2), nullable=True)
    initial_kg: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    available_kg: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    initial_bags: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    available_bags: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    received_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(20), default="AVAILABLE", nullable=False, index=True)  # AVAILABLE, PARTIAL, EXHAUSTED
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    godown: Mapped["Godown"] = relationship()


class GodownStockMovement(Base, AuditMixin):
    __tablename__ = "godown_stock_movements"

    id: Mapped[int] = mapped_column(primary_key=True)
    movement_number: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    movement_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    movement_type: Mapped[str] = mapped_column(String(30), nullable=False, index=True)  # INWARD, TRANSFER_OUT, TRANSFER_IN, MILL_ISSUE, ADJUSTMENT
    direction: Mapped[str] = mapped_column(String(10), nullable=False)  # IN, OUT
    godown_id: Mapped[int] = mapped_column(ForeignKey("godowns.id"), nullable=False, index=True)
    paddy_lot_id: Mapped[int] = mapped_column(ForeignKey("paddy_lots.id"), nullable=False, index=True)
    quantity_kg: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    bags_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    balance_after_kg: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    reference_type: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    reference_id: Mapped[Optional[int]] = mapped_column(nullable=True)
    remarks: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    godown: Mapped["Godown"] = relationship()
    paddy_lot: Mapped["PaddyLot"] = relationship()
