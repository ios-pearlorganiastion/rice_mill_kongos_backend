from datetime import date
from decimal import Decimal
from typing import Optional

from sqlalchemy import Date, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.accounts.models import PartyAccount
from app.core.base_model import AuditMixin
from app.core.database import Base


class SalesOrder(Base, AuditMixin):
    __tablename__ = "sales_orders"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_number: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    order_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    expected_dispatch_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    buyer_id: Mapped[int] = mapped_column(ForeignKey("party_accounts.id"), nullable=False, index=True)
    total_bags: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_weight_kg: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"), nullable=False)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="ORDERED", nullable=False, index=True)  # ORDERED, ALLOCATED, DISPATCHED, CANCELLED
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    buyer: Mapped["PartyAccount"] = relationship()
    items: Mapped[list["SalesOrderItem"]] = relationship(back_populates="sales_order", cascade="all, delete-orphan")


class SalesOrderItem(Base, AuditMixin):
    __tablename__ = "sales_order_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    sales_order_id: Mapped[int] = mapped_column(ForeignKey("sales_orders.id", ondelete="CASCADE"), nullable=False, index=True)
    finished_goods_id: Mapped[int] = mapped_column(ForeignKey("finished_goods_master.id"), nullable=False, index=True)
    ordered_bags: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    ordered_kg: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    rate_per_kg: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    gst_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("0.00"), nullable=False)
    line_total: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)

    sales_order: Mapped["SalesOrder"] = relationship(back_populates="items")


class DispatchRecord(Base, AuditMixin):
    __tablename__ = "dispatch_records"

    id: Mapped[int] = mapped_column(primary_key=True)
    dispatch_number: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    loading_slip_number: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    dispatch_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    sales_order_id: Mapped[int] = mapped_column(ForeignKey("sales_orders.id"), nullable=False, index=True)
    vehicle_number: Mapped[str] = mapped_column(String(30), nullable=False)
    driver_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    driver_phone: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    transporter_name: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    lr_number: Mapped[Optional[str]] = mapped_column(String(60), nullable=True, index=True)
    lr_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    tare_weight_kg: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 2), nullable=True)
    gross_weight_kg: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 2), nullable=True)
    net_weight_kg: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 2), nullable=True)
    sales_invoice_id: Mapped[Optional[int]] = mapped_column(ForeignKey("sales_invoices.id", ondelete="SET NULL"), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(20), default="ALLOCATED", nullable=False, index=True)  # ALLOCATED, LOADING, WEIGHED, DISPATCHED, DELIVERED
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    sales_order: Mapped["SalesOrder"] = relationship()
    allocations: Mapped[list["DispatchAllocation"]] = relationship(back_populates="dispatch", cascade="all, delete-orphan")


class DispatchAllocation(Base, AuditMixin):
    __tablename__ = "dispatch_allocations"

    id: Mapped[int] = mapped_column(primary_key=True)
    dispatch_id: Mapped[int] = mapped_column(ForeignKey("dispatch_records.id", ondelete="CASCADE"), nullable=False, index=True)
    finished_batch_id: Mapped[int] = mapped_column(ForeignKey("finished_stock_batches.id"), nullable=False, index=True)
    allocated_bags: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    allocated_kg: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)

    dispatch: Mapped["DispatchRecord"] = relationship(back_populates="allocations")
