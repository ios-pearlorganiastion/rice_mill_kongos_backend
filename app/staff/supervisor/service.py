from datetime import date, datetime, timedelta, timezone
from sqlalchemy import and_, func
from sqlalchemy.orm import Session

from decimal import Decimal
from app.auth.models import User
from app.godown.service import godown_service
from app.milling.models import MillingBatch, MillingOutput
from app.staff.base_service import StaffService
from app.staff.gate_guard.models import GateInwardEntry
from app.staff.inward.models import InwardInvoice
from app.staff.supervisor.models import SupervisorProfile
from app.staff.supervisor.schemas import SupervisorDashboardOut, SupervisorGodownStockItem
from app.staff.weighbridge.models import WeighmentRecord

supervisor_service = StaffService(
    role_name="supervisor",
    profile_model=SupervisorProfile,
    username_prefix="sp",
    label="Supervisor",
)


def get_supervisor_dashboard_summary(
    db: Session,
    current_user: User,
    target_date: date | None = None,
) -> SupervisorDashboardOut:
    """
    Return supervisor operational dashboard counts:
    - Total & today's weighbridge records
    - Total & today's gate guard completed entries
    - Total, today's, personal, and pending supervisor mandi updates
    """
    resolved_date = target_date or datetime.now(timezone.utc).date()
    day_start = datetime(
        resolved_date.year, resolved_date.month, resolved_date.day, tzinfo=timezone.utc
    )
    day_end = day_start + timedelta(days=1)

    # 1. Weighbridge records
    active_wb = and_(
        WeighmentRecord.is_deleted.is_(False),
        WeighmentRecord.status != "CANCELLED",
    )
    total_wb = db.query(func.count(WeighmentRecord.id)).filter(active_wb).scalar() or 0
    today_wb = (
        db.query(func.count(WeighmentRecord.id))
        .filter(
            active_wb,
            WeighmentRecord.gross_date_time >= day_start,
            WeighmentRecord.gross_date_time < day_end,
        )
        .scalar()
        or 0
    )
    completed_wb = (
        db.query(func.count(WeighmentRecord.id))
        .filter(active_wb, WeighmentRecord.tare_weight.is_not(None))
        .scalar()
        or 0
    )
    pending_tare_wb = (
        db.query(func.count(WeighmentRecord.id))
        .join(GateInwardEntry, WeighmentRecord.inward_id == GateInwardEntry.id)
        .filter(
            active_wb,
            WeighmentRecord.tare_weight.is_(None),
            GateInwardEntry.is_deleted.is_(False),
            GateInwardEntry.status.notin_(["CANCELLED", "COMPLETED"]),
        )
        .scalar()
        or 0
    )

    # 2. Gate Guard entries done
    active_inward = and_(
        GateInwardEntry.is_deleted.is_(False),
        GateInwardEntry.status != "CANCELLED",
    )
    gate_done_filter = and_(
        active_inward,
        GateInwardEntry.gate_entry_date_time.is_not(None),
    )
    total_gate_done = db.query(func.count(GateInwardEntry.id)).filter(gate_done_filter).scalar() or 0
    today_gate_done = (
        db.query(func.count(GateInwardEntry.id))
        .filter(
            gate_done_filter,
            GateInwardEntry.gate_entry_date_time >= day_start,
            GateInwardEntry.gate_entry_date_time < day_end,
        )
        .scalar()
        or 0
    )
    pending_gate_verification = (
        db.query(func.count(GateInwardEntry.id))
        .filter(
            GateInwardEntry.is_deleted.is_(False),
            GateInwardEntry.status == "WEIGHBRIDGE_REGISTERED",
        )
        .scalar()
        or 0
    )

    # 3. Supervisor mandi updates done
    mandi_done_filter = and_(
        active_inward,
        GateInwardEntry.mandi_updated_at.is_not(None),
    )
    total_mandi_updates = (
        db.query(func.count(GateInwardEntry.id)).filter(mandi_done_filter).scalar() or 0
    )
    today_mandi_updates = (
        db.query(func.count(GateInwardEntry.id))
        .filter(
            mandi_done_filter,
            GateInwardEntry.mandi_updated_at >= day_start,
            GateInwardEntry.mandi_updated_at < day_end,
        )
        .scalar()
        or 0
    )
    my_total_mandi_updates = (
        db.query(func.count(GateInwardEntry.id))
        .filter(mandi_done_filter, GateInwardEntry.mandi_updated_by == current_user.id)
        .scalar()
        or 0
    )
    my_today_mandi_updates = (
        db.query(func.count(GateInwardEntry.id))
        .filter(
            mandi_done_filter,
            GateInwardEntry.mandi_updated_by == current_user.id,
            GateInwardEntry.mandi_updated_at >= day_start,
            GateInwardEntry.mandi_updated_at < day_end,
        )
        .scalar()
        or 0
    )
    pending_mandi_update = (
        db.query(func.count(GateInwardEntry.id))
        .filter(
            GateInwardEntry.is_deleted.is_(False),
            GateInwardEntry.status == "GATE_ENTRY_COMPLETED",
            GateInwardEntry.mandi_updated_at.is_(None),
        )
        .scalar()
        or 0
    )

    godown_snap = godown_service.operational_snapshot(db, day_start, day_end)

    running_milling = (
        db.query(func.count(MillingBatch.id))
        .filter(MillingBatch.is_deleted.is_(False), MillingBatch.status == "RUNNING")
        .scalar()
        or 0
    )
    today_completed_milling = (
        db.query(func.count(MillingBatch.id))
        .filter(
            MillingBatch.is_deleted.is_(False),
            MillingBatch.status == "COMPLETED",
            MillingBatch.batch_date == resolved_date,
        )
        .scalar()
        or 0
    )
    unpacked_head = (
        db.query(func.coalesce(func.sum(MillingOutput.quantity_kg - MillingOutput.packed_kg), 0))
        .filter(MillingOutput.output_type == "HEAD_RICE")
        .scalar()
        or 0
    )
    unpacked_broken = (
        db.query(func.coalesce(func.sum(MillingOutput.quantity_kg - MillingOutput.packed_kg), 0))
        .filter(MillingOutput.output_type == "BROKEN_RICE")
        .scalar()
        or 0
    )
    pending_rate_entry = (
        db.query(func.count(InwardInvoice.id))
        .join(GateInwardEntry, InwardInvoice.inward_id == GateInwardEntry.id)
        .filter(
            GateInwardEntry.is_deleted.is_(False),
            GateInwardEntry.procurement_channel != "Government Tender",
            InwardInvoice.invoice_type.in_(["MATERIAL", "MATERIAL_COST", "VENDOR_PAYABLE"]),
            InwardInvoice.status != "FINALIZED",
            func.coalesce(InwardInvoice.rate_per_kg, 0) <= Decimal("0.00"),
        )
        .scalar()
        or 0
    )

    return SupervisorDashboardOut(
        target_date=resolved_date,
        supervisor_id=current_user.id,
        supervisor_name=current_user.full_name,
        role=current_user.role.name if current_user.role else "unknown",
        total_weighbridge_records=total_wb,
        today_weighbridge_records=today_wb,
        completed_weighbridge_records=completed_wb,
        pending_tare_weighbridge_records=pending_tare_wb,
        total_gate_guard_entries=total_gate_done,
        today_gate_guard_entries=today_gate_done,
        pending_gate_verification_count=pending_gate_verification,
        total_mandi_updates=total_mandi_updates,
        today_mandi_updates=today_mandi_updates,
        my_total_mandi_updates=my_total_mandi_updates,
        my_today_mandi_updates=my_today_mandi_updates,
        pending_mandi_update_count=pending_mandi_update,
        pending_godown_unloading_count=godown_snap["pending_godown_unloading_count"],
        today_godown_unloading_count=godown_snap["godown_unloaded_today_count"],
        total_raw_paddy_available_kg=godown_snap["total_raw_paddy_available_kg"],
        total_raw_paddy_available_bags=godown_snap["total_raw_paddy_available_bags"],
        godown_stock_summary=[
            SupervisorGodownStockItem(
                godown_id=g["godown_id"],
                godown_name=g["godown_name"],
                capacity_kg=g["capacity_kg"],
                available_kg=g["available_kg"],
                available_bags=g["available_bags"],
            )
            for g in godown_snap["godowns"]
        ],
        running_milling_batches_count=int(running_milling),
        today_completed_milling_batches_count=int(today_completed_milling),
        unpacked_head_rice_kg=Decimal(str(unpacked_head)).quantize(Decimal("0.01")),
        unpacked_broken_rice_kg=Decimal(str(unpacked_broken)).quantize(Decimal("0.01")),
        pending_rate_entry_count=int(pending_rate_entry),
    )
