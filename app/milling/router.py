import csv
import io
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.auth.deps import require_roles
from app.auth.models import User
from app.core.database import get_db
from app.milling.schemas import (
    MachineCreate,
    MachineOut,
    MillingBatchCreate,
    MillingBatchOut,
    MillingCompleteRequest,
    MillingOutputStockItem,
    MillingProductionSummaryOut,
)
from app.milling.service import milling_service

router = APIRouter(prefix="/milling", tags=["Milling Production"])
MILLING_ROLES = ("supervisor", "godown_incharge", "admin", "owner")


def _err(e: Exception) -> HTTPException:
    if isinstance(e, LookupError):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


def _batch_out(b) -> MillingBatchOut:
    return MillingBatchOut(
        id=b.id,
        batch_number=b.batch_number,
        batch_date=b.batch_date,
        machine_id=b.machine_id,
        machine_name=b.machine.name if b.machine else None,
        shift_id=b.shift_id,
        supervisor_id=b.supervisor_id,
        input_paddy_kg=b.input_paddy_kg,
        total_output_kg=b.total_output_kg,
        head_rice_recovery_percent=b.head_rice_recovery_percent,
        status=b.status,
        notes=b.notes,
        inputs=b.inputs,
        manpower=b.manpower,
        outputs=b.outputs,
    )


@router.post("/machines", response_model=MachineOut, status_code=status.HTTP_201_CREATED)
def create_machine(
    payload: MachineCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*MILLING_ROLES)),
):
    try:
        return milling_service.create_machine(db, payload.model_dump(), user.id)
    except (ValueError, LookupError) as e:
        raise _err(e)


@router.get("/machines", response_model=list[MachineOut])
def list_machines(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(*MILLING_ROLES)),
):
    return milling_service.list_machines(db)


@router.post("/batches", response_model=MillingBatchOut, status_code=status.HTTP_201_CREATED)
def create_batch(
    payload: MillingBatchCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*MILLING_ROLES)),
):
    try:
        return _batch_out(milling_service.create_batch(db, payload.model_dump(), user.id))
    except (ValueError, LookupError) as e:
        raise _err(e)


@router.post("/batches/{batch_id}/complete", response_model=MillingBatchOut)
def complete_batch(
    batch_id: int,
    payload: MillingCompleteRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*MILLING_ROLES)),
):
    try:
        return _batch_out(
            milling_service.complete_batch(db, batch_id, [o.model_dump() for o in payload.outputs], user.id)
        )
    except (ValueError, LookupError) as e:
        raise _err(e)


@router.get("/batches", response_model=list[MillingBatchOut])
def list_batches(
    machine_id: Optional[int] = Query(default=None),
    shift_id: Optional[int] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(*MILLING_ROLES)),
):
    return [
        _batch_out(b)
        for b in milling_service.list_batches(db, machine_id=machine_id, shift_id=shift_id, status=status_filter)
    ]


@router.get("/output-stock", response_model=list[MillingOutputStockItem])
def get_milling_output_stock(
    output_type: Optional[str] = Query(default=None, description="HEAD_RICE, BROKEN_RICE, HUSK, BRAN, DUST"),
    available_only: bool = Query(default=True),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(*MILLING_ROLES)),
):
    """Live unpacked/available stock across Head Rice, Broken Rice, Husk, Bran, and Dust."""
    return milling_service.list_output_stock(db, output_type=output_type, available_only=available_only)


@router.get("/reports/production-summary")
def get_production_summary(
    from_date: Optional[date] = Query(default=None),
    to_date: Optional[date] = Query(default=None),
    machine_id: Optional[int] = Query(default=None),
    shift_id: Optional[int] = Query(default=None),
    export_format: str = Query(default="json", alias="format", description="json or csv"),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(*MILLING_ROLES)),
):
    """Shift-wise and Machine-wise milling production & recovery summary (JSON or CSV)."""
    summary = milling_service.production_summary(
        db, from_date=from_date, to_date=to_date, machine_id=machine_id, shift_id=shift_id
    )
    if export_format.lower() == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["GroupType", "Name", "Batches", "InputKg", "OutputKg", "HeadRiceRecovery%", "HeadRiceKg", "BrokenRiceKg", "HuskKg", "BranKg", "DustKg"])
        for gtype, rows in [("MACHINE", summary["by_machine"]), ("SHIFT", summary["by_shift"])]:
            for r in rows:
                writer.writerow([gtype, r["group_name"], r["batches_count"], r["total_input_kg"], r["total_output_kg"], r["avg_head_rice_recovery_percent"], r["head_rice_kg"], r["broken_rice_kg"], r["husk_kg"], r["bran_kg"], r["dust_kg"]])
        buf.seek(0)
        return StreamingResponse(
            iter([buf.getvalue()]),
            media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=milling_production_summary.csv"},
        )
    return MillingProductionSummaryOut(**summary)
