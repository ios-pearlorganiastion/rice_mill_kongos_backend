from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.accounts.models import BankAccount, PurchaseBill, SalesInvoice
from app.accounts.service import accounts_finance_service
from app.attendance.models import AttendanceRecord
from app.auth.models import User
from app.dispatch.models import DispatchRecord, SalesOrder
from app.godown.service import godown_service
from app.milling.models import MillingBatch, MillingOutput
from app.packaging.models import FinishedStockBatch
from app.staff.gate_guard.models import GateInwardEntry
from app.staff.inward.models import InwardInvoice, InwardQualityCheck

FULL_ACCESS_ROLES = {"owner", "admin"}
FINANCE_ROLES = {"owner", "admin", "accounts"}


class ManagementDashboardService:
    def get_overview(self, db: Session, current_user: User, target_date: date | None = None) -> dict:
        resolved_date = target_date or datetime.now(timezone.utc).date()
        day_start = datetime(resolved_date.year, resolved_date.month, resolved_date.day, tzinfo=timezone.utc)
        day_end = day_start + timedelta(days=1)

        role_name = (current_user.role.name if current_user.role else "unknown").lower()
        can_see_finance = role_name in FINANCE_ROLES
        if role_name in FULL_ACCESS_ROLES:
            scope = "FULL"
        elif role_name == "accounts":
            scope = "FINANCE"
        elif role_name == "hr":
            scope = "HR"
        else:
            scope = "OPERATIONAL"

        # 1. Total Paddy Received (Finalized Material Inward Invoices)
        total_paddy_in = (
            db.query(func.coalesce(func.sum(InwardInvoice.net_weight_kg), 0))
            .join(GateInwardEntry, InwardInvoice.inward_id == GateInwardEntry.id)
            .filter(
                GateInwardEntry.is_deleted.is_(False),
                GateInwardEntry.status != "CANCELLED",
                InwardInvoice.invoice_type.in_(["MATERIAL", "MATERIAL_COST", "VENDOR_PAYABLE"]),
                InwardInvoice.status == "FINALIZED",
            )
            .scalar()
            or 0
        )
        today_paddy_in = (
            db.query(func.coalesce(func.sum(InwardInvoice.net_weight_kg), 0))
            .join(GateInwardEntry, InwardInvoice.inward_id == GateInwardEntry.id)
            .filter(
                GateInwardEntry.is_deleted.is_(False),
                GateInwardEntry.status != "CANCELLED",
                InwardInvoice.invoice_type.in_(["MATERIAL", "MATERIAL_COST", "VENDOR_PAYABLE"]),
                InwardInvoice.status == "FINALIZED",
                InwardInvoice.approved_at >= day_start,
                InwardInvoice.approved_at < day_end,
            )
            .scalar()
            or 0
        )

        # 2. Godown Available Paddy
        godown_snap = godown_service.operational_snapshot(db, day_start, day_end)

        # 3. Quality Deductions & Avg Moisture
        total_bata = (
            db.query(func.coalesce(func.sum(InwardQualityCheck.bata_deduction_kg), 0))
            .filter(InwardQualityCheck.is_deleted.is_(False))
            .scalar()
            or 0
        )
        avg_moisture = (
            db.query(func.coalesce(func.avg(InwardQualityCheck.moisture_percent), 0))
            .filter(InwardQualityCheck.is_deleted.is_(False))
            .scalar()
            or 0
        )

        # 4–8. Milling Production & Outputs
        milling_input = (
            db.query(func.coalesce(func.sum(MillingBatch.input_paddy_kg), 0))
            .filter(MillingBatch.is_deleted.is_(False), MillingBatch.status == "COMPLETED")
            .scalar()
            or 0
        )
        output_rows = (
            db.query(MillingOutput.output_type, func.coalesce(func.sum(MillingOutput.quantity_kg), 0))
            .join(MillingBatch, MillingOutput.batch_id == MillingBatch.id)
            .filter(MillingBatch.is_deleted.is_(False), MillingBatch.status == "COMPLETED")
            .group_by(MillingOutput.output_type)
            .all()
        )
        out_map = {otype: Decimal(str(qty or 0)).quantize(Decimal("0.01")) for otype, qty in output_rows}
        milling_in_dec = Decimal(str(milling_input)).quantize(Decimal("0.01"))
        head_kg = out_map.get("HEAD_RICE", Decimal("0.00"))
        avg_recovery = (
            ((head_kg / milling_in_dec) * Decimal("100")).quantize(Decimal("0.01"))
            if milling_in_dec > Decimal("0.00")
            else Decimal("0.00")
        )

        # 9. Finished Rice Stock
        fg_agg = (
            db.query(
                func.coalesce(func.sum(FinishedStockBatch.available_weight_kg), 0),
                func.coalesce(func.sum(FinishedStockBatch.available_bags), 0),
            )
            .filter(FinishedStockBatch.is_deleted.is_(False), FinishedStockBatch.available_weight_kg > Decimal("0.00"))
            .first()
        )

        # 10. Sales & Dispatch
        total_orders = db.query(func.count(SalesOrder.id)).filter(SalesOrder.is_deleted.is_(False)).scalar() or 0
        total_dispatches = (
            db.query(func.count(DispatchRecord.id))
            .filter(DispatchRecord.is_deleted.is_(False), DispatchRecord.status == "DISPATCHED")
            .scalar()
            or 0
        )
        total_dispatched_kg = (
            db.query(func.coalesce(func.sum(DispatchRecord.net_weight_kg), 0))
            .filter(DispatchRecord.is_deleted.is_(False), DispatchRecord.status == "DISPATCHED")
            .scalar()
            or 0
        )

        # Financial KPIs (masked for non-finance operational roles)
        total_sales_amt = None
        farmer_payable_amt = None
        outstanding_payables = None
        outstanding_receivables = None
        overdue_receivables = None
        total_bank_bal = None
        petty_cash_bal = None
        cash_and_bank = None

        if can_see_finance:
            total_sales_raw = (
                db.query(func.coalesce(func.sum(SalesInvoice.total_amount), 0))
                .filter(SalesInvoice.is_deleted.is_(False))
                .scalar()
                or 0
            )
            total_sales_amt = Decimal(str(total_sales_raw)).quantize(Decimal("0.01"))

            open_bills = (
                db.query(PurchaseBill)
                .filter(PurchaseBill.is_deleted.is_(False), PurchaseBill.status.in_(["UNPAID", "PARTIAL"]))
                .all()
            )
            outstanding_payables = sum(((b.total_amount - b.paid_amount) for b in open_bills), Decimal("0.00")).quantize(Decimal("0.01"))
            farmer_payable_amt = outstanding_payables

            open_sales = (
                db.query(SalesInvoice)
                .filter(SalesInvoice.is_deleted.is_(False), SalesInvoice.status.in_(["UNPAID", "PARTIAL"]))
                .all()
            )
            outstanding_receivables = sum(((s.total_amount - s.paid_amount) for s in open_sales), Decimal("0.00")).quantize(Decimal("0.01"))
            overdue_receivables = sum(
                ((s.total_amount - s.paid_amount) for s in open_sales if s.due_date and s.due_date < resolved_date),
                Decimal("0.00"),
            ).quantize(Decimal("0.01"))

            banks = db.query(BankAccount).filter(BankAccount.is_deleted.is_(False), BankAccount.is_active.is_(True)).all()
            total_bank_bal = sum((b.current_balance for b in banks), Decimal("0.00")).quantize(Decimal("0.01"))
            petty_cash_bal = accounts_finance_service.list_petty_cash(db)["current_balance"]
            cash_and_bank = (total_bank_bal + petty_cash_bal).quantize(Decimal("0.01"))

        # HR Snapshot
        active_staff = db.query(func.count(User.id)).filter(User.is_active.is_(True), User.is_deleted.is_(False)).scalar() or 0
        on_duty = (
            db.query(func.count(AttendanceRecord.id))
            .filter(
                AttendanceRecord.attendance_date == resolved_date,
                AttendanceRecord.status == "ON_DUTY",
                AttendanceRecord.is_deleted.is_(False),
            )
            .scalar()
            or 0
        )

        return {
            "target_date": resolved_date,
            "role": role_name,
            "visibility_scope": scope,
            "total_paddy_received_kg": Decimal(str(total_paddy_in)).quantize(Decimal("0.01")),
            "today_paddy_received_kg": Decimal(str(today_paddy_in)).quantize(Decimal("0.01")),
            "paddy_currently_available_kg": godown_snap["total_raw_paddy_available_kg"],
            "paddy_currently_available_bags": godown_snap["total_raw_paddy_available_bags"],
            "godown_wise_stock": godown_snap["godowns"],
            "total_quality_deductions_bata_kg": Decimal(str(total_bata)).quantize(Decimal("0.01")),
            "avg_moisture_percent": Decimal(str(avg_moisture)).quantize(Decimal("0.01")),
            "milling_input_quantity_kg": milling_in_dec,
            "head_rice_production_kg": head_kg,
            "avg_head_rice_recovery_percent": avg_recovery,
            "broken_rice_production_kg": out_map.get("BROKEN_RICE", Decimal("0.00")),
            "husk_production_kg": out_map.get("HUSK", Decimal("0.00")),
            "bran_production_kg": out_map.get("BRAN", Decimal("0.00")),
            "dust_production_kg": out_map.get("DUST", Decimal("0.00")),
            "finished_rice_stock_kg": Decimal(str(fg_agg[0] or 0)).quantize(Decimal("0.01")),
            "finished_rice_stock_bags": int(fg_agg[1] or 0),
            "total_sales_orders_count": int(total_orders),
            "total_dispatches_count": int(total_dispatches),
            "total_dispatched_kg": Decimal(str(total_dispatched_kg)).quantize(Decimal("0.01")),
            "total_sales_amount": total_sales_amt,
            "farmer_payable_amount": farmer_payable_amt,
            "outstanding_payables": outstanding_payables,
            "outstanding_receivables": outstanding_receivables,
            "overdue_receivables": overdue_receivables,
            "total_bank_balance": total_bank_bal,
            "petty_cash_balance": petty_cash_bal,
            "cash_and_bank_position": cash_and_bank,
            "total_active_staff": int(active_staff),
            "on_duty_staff_count": int(on_duty),
        }


management_dashboard_service = ManagementDashboardService()
