from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.auth.deps import require_roles
from app.auth.models import User
from app.core.database import get_db
from app.dispatch.schemas import (
    DispatchAccountsVerifyRequest,
    DispatchCreate,
    DispatchGateExitRequest,
    DispatchOut,
    DispatchVerifyRequest,
    DispatchWeighmentLRUpdate,
    OutboundGatePassOut,
    SalesOrderCreate,
    SalesOrderOut,
)
from app.dispatch.service import dispatch_service

router = APIRouter(prefix="/dispatch", tags=["Sales Order & Dispatch"])
DISPATCH_ROLES = ("sales_dispatch_incharge", "accounts", "admin", "owner")
OUTBOUND_READ_ROLES = ("gate_guard", "godown_incharge", "packaging", "weighbridge", "supervisor", "sales_dispatch_incharge", "accounts", "admin", "owner")


def _err(e: Exception) -> HTTPException:
    if isinstance(e, LookupError):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


def _order_out(o) -> SalesOrderOut:
    return SalesOrderOut(
        id=o.id,
        order_number=o.order_number,
        order_date=o.order_date,
        expected_dispatch_date=o.expected_dispatch_date,
        buyer_id=o.buyer_id,
        buyer_name=o.buyer.name if o.buyer else None,
        total_bags=o.total_bags,
        total_weight_kg=o.total_weight_kg,
        total_amount=o.total_amount,
        status=o.status,
        notes=o.notes,
        items=o.items,
    )


@router.post("/orders", response_model=SalesOrderOut, status_code=status.HTTP_201_CREATED)
def create_sales_order(
    payload: SalesOrderCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*DISPATCH_ROLES)),
):
    try:
        return _order_out(dispatch_service.create_sales_order(db, payload.model_dump(), user.id))
    except (ValueError, LookupError) as e:
        raise _err(e)


@router.get("/orders", response_model=list[SalesOrderOut])
def list_sales_orders(
    buyer_id: Optional[int] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(*DISPATCH_ROLES)),
):
    return [_order_out(o) for o in dispatch_service.list_sales_orders(db, buyer_id=buyer_id, status=status_filter)]


@router.post("/dispatches", response_model=DispatchOut, status_code=status.HTTP_201_CREATED)
def create_dispatch(
    payload: DispatchCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*DISPATCH_ROLES)),
):
    try:
        return dispatch_service.create_dispatch_and_allocate(db, payload.model_dump(), user.id)
    except (ValueError, LookupError) as e:
        raise _err(e)


@router.patch("/dispatches/{dispatch_id}/weighment-lr", response_model=DispatchOut)
def update_weighment_lr(
    dispatch_id: int,
    payload: DispatchWeighmentLRUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*DISPATCH_ROLES)),
):
    try:
        return dispatch_service.record_weighment_and_lr(db, dispatch_id, payload.model_dump(), user.id)
    except (ValueError, LookupError) as e:
        raise _err(e)


@router.post("/dispatches/{dispatch_id}/finalize", response_model=DispatchOut)
def finalize_dispatch(
    dispatch_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*DISPATCH_ROLES)),
):
    try:
        return dispatch_service.finalize_dispatch(db, dispatch_id, user.id)
    except (ValueError, LookupError) as e:
        raise _err(e)


@router.get("/dispatches", response_model=list[DispatchOut])
def list_dispatches(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(*DISPATCH_ROLES)),
):
    return dispatch_service.list_dispatches(db, status=status_filter)


# ---------- Multi-Role Outbound Verification, Gate Pass & Gate Guard Exit ----------

@router.post("/dispatches/{dispatch_id}/verify/godown", response_model=DispatchOut)
def verify_dispatch_godown_loading(
    dispatch_id: int,
    payload: DispatchVerifyRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("godown_incharge", "packaging", "supervisor", "admin", "owner")),
):
    """Godown/Packaging Incharge confirms bags & godown loaded onto the truck."""
    try:
        return dispatch_service.verify_godown_loading(db, dispatch_id, user.id, notes=payload.notes)
    except (ValueError, LookupError) as e:
        raise _err(e)


@router.post("/dispatches/{dispatch_id}/verify/weighbridge", response_model=DispatchOut)
def verify_dispatch_weighbridge(
    dispatch_id: int,
    payload: DispatchVerifyRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("weighbridge", "supervisor", "admin", "owner")),
):
    """Weighbridge Operator confirms tare/gross/net weighment for outbound truck."""
    try:
        return dispatch_service.verify_weighbridge_load(db, dispatch_id, user.id, notes=payload.notes)
    except (ValueError, LookupError) as e:
        raise _err(e)


@router.post("/dispatches/{dispatch_id}/verify/accounts", response_model=DispatchOut)
def verify_dispatch_accounts_payment(
    dispatch_id: int,
    payload: DispatchAccountsVerifyRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("accounts", "sales_dispatch_incharge", "admin", "owner")),
):
    """Accounts/Sales records payment mode, advance paid, pending balance, or credit approval."""
    try:
        return dispatch_service.verify_accounts_payment(db, dispatch_id, payload.model_dump(), user.id)
    except (ValueError, LookupError) as e:
        raise _err(e)


@router.post("/dispatches/{dispatch_id}/gate-pass", response_model=OutboundGatePassOut)
def issue_outbound_gate_pass(
    dispatch_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*DISPATCH_ROLES)),
):
    """Generate Outbound Gate Pass + Barcode (requires Godown, Weighbridge, and Accounts verifications)."""
    try:
        return dispatch_service.issue_outbound_gate_pass(db, dispatch_id, user.id)
    except (ValueError, LookupError) as e:
        raise _err(e)


@router.get("/dispatches/{dispatch_id}/gate-pass", response_model=OutboundGatePassOut)
def get_outbound_gate_pass(
    dispatch_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(*OUTBOUND_READ_ROLES)),
):
    """View Outbound Gate Pass with buyer, truck, godown, payment summary, and barcode."""
    try:
        return dispatch_service.get_outbound_gate_pass(db, dispatch_id)
    except (ValueError, LookupError) as e:
        raise _err(e)


@router.get("/outbound/exit-queue", response_model=list[OutboundGatePassOut])
def list_outbound_exit_queue(
    include_exited: bool = Query(default=False),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("gate_guard", "supervisor", "admin", "owner")),
):
    """Gate Guard queue of finished-goods trucks with issued Gate Passes awaiting exit verification."""
    return dispatch_service.list_outbound_exit_queue(db, include_exited=include_exited)


@router.post("/outbound/{identifier}/exit-verify", response_model=OutboundGatePassOut)
def verify_outbound_truck_exit(
    identifier: str,
    payload: DispatchGateExitRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("gate_guard", "supervisor", "admin", "owner")),
):
    """Gate Guard verifies Outbound Gate Pass (by ID, gate_pass_number, dispatch_number, or vehicle) and marks truck exited."""
    try:
        return dispatch_service.verify_gate_exit(db, identifier, user.id, remarks=payload.remarks)
    except (ValueError, LookupError) as e:
        raise _err(e)
