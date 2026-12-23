from datetime import date
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel


class DashboardGodownStockItem(BaseModel):
    godown_id: int
    godown_name: str
    capacity_kg: Decimal = Decimal("0.00")
    available_kg: Decimal = Decimal("0.00")
    available_bags: int = 0


class ManagementDashboardOverviewOut(BaseModel):
    target_date: date
    role: str
    visibility_scope: str  # FULL, FINANCE, OPERATIONAL, HR

    # 1 & 2. Paddy Inward & Godown Availability
    total_paddy_received_kg: Decimal = Decimal("0.00")
    today_paddy_received_kg: Decimal = Decimal("0.00")
    paddy_currently_available_kg: Decimal = Decimal("0.00")
    paddy_currently_available_bags: int = 0
    godown_wise_stock: list[DashboardGodownStockItem] = []

    # 3. Quality Deductions
    total_quality_deductions_bata_kg: Decimal = Decimal("0.00")
    avg_moisture_percent: Decimal = Decimal("0.00")

    # 4. Milling Production & Outputs (5, 6, 7, 8)
    milling_input_quantity_kg: Decimal = Decimal("0.00")
    head_rice_production_kg: Decimal = Decimal("0.00")
    avg_head_rice_recovery_percent: Decimal = Decimal("0.00")
    broken_rice_production_kg: Decimal = Decimal("0.00")
    husk_production_kg: Decimal = Decimal("0.00")
    bran_production_kg: Decimal = Decimal("0.00")
    dust_production_kg: Decimal = Decimal("0.00")

    # 9. Finished Rice Stock
    finished_rice_stock_kg: Decimal = Decimal("0.00")
    finished_rice_stock_bags: int = 0

    # 10. Sales & Dispatch
    total_sales_orders_count: int = 0
    total_dispatches_count: int = 0
    total_dispatched_kg: Decimal = Decimal("0.00")
    total_sales_amount: Optional[Decimal] = None  # Role-restricted

    # 11 & 12. Finance: Payables, Receivables, Cash & Bank (Role-restricted)
    farmer_payable_amount: Optional[Decimal] = None
    outstanding_payables: Optional[Decimal] = None
    outstanding_receivables: Optional[Decimal] = None
    overdue_receivables: Optional[Decimal] = None
    total_bank_balance: Optional[Decimal] = None
    petty_cash_balance: Optional[Decimal] = None
    cash_and_bank_position: Optional[Decimal] = None

    # HR Snapshot
    total_active_staff: int = 0
    on_duty_staff_count: int = 0
