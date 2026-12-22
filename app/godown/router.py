from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.auth.deps import require_roles
from app.auth.models import User
from app.core.database import get_db
from app.godown.schemas import (
    FifoAllocationOut,
    FifoIssueRequest,
    GodownAnalyticsRow,
    GodownCreate,
    GodownMovementOut,
    GodownOut,
    GodownStockSummaryRow,
    GodownTransferCreate,
    PaddyLotCreate,
    PaddyLotOut,
    StockAdjustmentCreate,
)
from app.godown.service import godown_service

router = APIRouter(prefix="/godown", tags=["Paddy Stock & Godown"])
GODOWN_ROLES = ("godown_incharge", "supervisor", "admin", "owner")


def _err(e: Exception) -> HTTPException:
    if isinstance(e, LookupError):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


def _lot_out(lot) -> PaddyLotOut:
    return PaddyLotOut(
        id=lot.id,
        lot_number=lot.lot_number,
        godown_id=lot.godown_id,
        godown_name=lot.godown.name if lot.godown else None,
        inward_id=lot.inward_id,
        inward_invoice_id=lot.inward_invoice_id,
        variety=lot.variety,
        moisture_percent=lot.moisture_percent,
        initial_kg=lot.initial_kg,
        available_kg=lot.available_kg,
        initial_bags=lot.initial_bags,
        available_bags=lot.available_bags,
        received_date=lot.received_date,
        status=lot.status,
        notes=lot.notes,
    )


@router.post("/godowns", response_model=GodownOut, status_code=status.HTTP_201_CREATED)
def create_godown(
    payload: GodownCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*GODOWN_ROLES)),
):
    try:
        return godown_service.create_godown(db, payload.model_dump(), user.id)
    except (ValueError, LookupError) as e:
        raise _err(e)


@router.get("/godowns", response_model=list[GodownOut])
def list_godowns(
    godown_type: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(*GODOWN_ROLES)),
):
    return godown_service.list_godowns(db, godown_type=godown_type)


@router.post("/lots", response_model=PaddyLotOut, status_code=status.HTTP_201_CREATED)
def create_paddy_lot(
    payload: PaddyLotCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*GODOWN_ROLES)),
):
    try:
        return _lot_out(godown_service.create_paddy_lot(db, payload.model_dump(), user.id))
    except (ValueError, LookupError) as e:
        raise _err(e)


@router.get("/lots", response_model=list[PaddyLotOut])
def list_lots(
    godown_id: Optional[int] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(*GODOWN_ROLES)),
):
    return [_lot_out(l) for l in godown_service.list_lots(db, godown_id=godown_id, status=status_filter)]


@router.get("/milling-queue", response_model=list[PaddyLotOut])
def get_milling_queue(
    godown_id: Optional[int] = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(*GODOWN_ROLES)),
):
    return [_lot_out(l) for l in godown_service.list_lots(db, godown_id=godown_id, milling_queue_only=True)]


@router.post("/transfer", response_model=PaddyLotOut)
def transfer_stock(
    payload: GodownTransferCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*GODOWN_ROLES)),
):
    try:
        return _lot_out(godown_service.transfer_stock(db, payload.model_dump(), user.id))
    except (ValueError, LookupError) as e:
        raise _err(e)


@router.post("/adjust", response_model=PaddyLotOut)
def adjust_stock(
    payload: StockAdjustmentCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*GODOWN_ROLES)),
):
    try:
        return _lot_out(godown_service.adjust_stock(db, payload.model_dump(), user.id))
    except (ValueError, LookupError) as e:
        raise _err(e)


@router.post("/issue-fifo", response_model=list[FifoAllocationOut])
def issue_paddy_fifo(
    payload: FifoIssueRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*GODOWN_ROLES)),
):
    try:
        return godown_service.issue_paddy_fifo(db, **payload.model_dump(), user_id=user.id, commit=True)
    except (ValueError, LookupError) as e:
        raise _err(e)


@router.get("/movements", response_model=list[GodownMovementOut])
def list_movements(
    paddy_lot_id: Optional[int] = Query(default=None),
    godown_id: Optional[int] = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(*GODOWN_ROLES)),
):
    return godown_service.list_movements(db, paddy_lot_id=paddy_lot_id, godown_id=godown_id)


@router.get("/summary", response_model=list[GodownStockSummaryRow])
def godown_summary(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(*GODOWN_ROLES)),
):
    return godown_service.stock_summary(db)


@router.get("/analytics", response_model=list[GodownAnalyticsRow])
def godown_to_machine_analytics(
    period: str = Query(default="daily", description="daily, weekly, or monthly"),
    godown_id: Optional[int] = Query(default=None),
    from_date: Optional[date] = Query(default=None),
    to_date: Optional[date] = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(*GODOWN_ROLES)),
):
    """Daily, weekly, and monthly tracking of paddy received per godown and issued to each machine."""
    try:
        return godown_service.godown_to_machine_analytics(
            db, period=period, godown_id=godown_id, from_date=from_date, to_date=to_date
        )
    except ValueError as e:
        raise _err(e)
