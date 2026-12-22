from decimal import Decimal
from datetime import date
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.auth.deps import require_roles
from app.auth.models import User
from app.core.database import get_db
from app.staff.inward.schemas import (
    LaborRateOut,
    LaborRateUpdate,
    QualityCheckCreate,
    QualityCheckOut,
    QualityCheckSummaryOut,
    QualityCheckUpdate,
    QCDecisionRequest,
    GodownUnloadingCreate,
    GodownUnloadingOut,
    TareWeighmentCreate,
    TareWeighmentOut,
    ShortageCheckOut,
    InvoiceOut,
    InwardInvoicesOverviewOut,
    InvoiceManualOverrideRequest,
    InwardFinalizeRequest,
    InwardInvoiceSummaryItem,
    InwardTokenListResponse,
    VehicleCreate,
    VehicleOut,
    FarmerPurchaseHistoryOut,
)
from app.staff.inward.service import inward_service

router = APIRouter(prefix="/inward", tags=["Inward Processing & Settlement"])


def _not_found(err: Exception) -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(err))


def _bad_request(err: Exception) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(err))


# =========================================================================
# 0. Inward Token & Vehicle Lookup Dropdown (Settlement & Godown Unloading)
# =========================================================================

INWARD_DROPDOWN_ROLES = (
    "supervisor",
    "accounts",
    "checker",
    "weighbridge",
    "gate_guard",
    "godown_incharge",
    "admin",
    "owner",
)


@router.get("/tokens", response_model=InwardTokenListResponse)
def list_all_inward_tokens_and_vehicles(
    search: str | None = Query(default=None, description="Search by gate_token, vehicle_number, driver, or mandi"),
    status_filter: str | None = Query(default=None, alias="status", description="Optional status filter"),
    pending_unloading_only: bool = Query(
        default=False,
        description="Set true to return only tokens that have not yet completed Godown Unloading",
    ),
    include_cancelled: bool = Query(default=False, description="Include cancelled inward entries"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*INWARD_DROPDOWN_ROLES)),
):
    """
    Fetch all entered gate_tokens and vehicle numbers for the Inward Settlement
    and Godown Unloading dropdown / selector.
    """
    return inward_service.list_inward_tokens(
        db,
        search=search,
        status_filter=status_filter,
        pending_unloading_only=pending_unloading_only,
        include_cancelled=include_cancelled,
        skip=skip,
        limit=limit,
    )


@router.get("/godown-unloading/tokens", response_model=InwardTokenListResponse)
def list_godown_unloading_tokens_and_vehicles(
    search: str | None = Query(default=None, description="Search by gate_token, vehicle_number, driver, or mandi"),
    status_filter: str | None = Query(default=None, alias="status", description="Optional status filter"),
    pending_unloading_only: bool = Query(
        default=False,
        description="Set true to return only tokens awaiting Godown Unloading",
    ),
    include_cancelled: bool = Query(default=False, description="Include cancelled inward entries"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*INWARD_DROPDOWN_ROLES)),
):
    """
    Godown Unloading section alias: returns all entered gate_tokens and vehicle numbers.
    """
    return inward_service.list_inward_tokens(
        db,
        search=search,
        status_filter=status_filter,
        pending_unloading_only=pending_unloading_only,
        include_cancelled=include_cancelled,
        skip=skip,
        limit=limit,
    )


# =========================================================================
# 1. Labor Rates Setup (Owner, Supervisor, Accounts)
# =========================================================================

@router.get("/rates/labor", response_model=LaborRateOut)
def get_active_labor_rates(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("owner", "supervisor", "accounts", "admin")),
):
    """
    Get active High-Let and Low-Let per-bag rates.
    """
    rate = inward_service.get_or_create_labor_rates(db)
    upd_by = rate.updated_by.full_name if rate.updated_by else None
    return LaborRateOut(
        high_let_rate=rate.high_let_rate,
        low_let_rate=rate.low_let_rate,
        currency=rate.currency,
        is_active=rate.is_active,
        remarks=rate.remarks,
        last_updated_at=rate.updated_at,
        last_updated_by=upd_by,
    )


@router.put("/rates/labor", response_model=LaborRateOut)
def update_labor_rates(
    data: LaborRateUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("owner", "supervisor", "accounts", "admin")),
):
    """
    Update High-Let and Low-Let per-bag handling rates.
    Allowed for Owner, Supervisor, and Accounts.
    """
    rate = inward_service.update_labor_rates(db, data, current_user.id)
    upd_by = rate.updated_by.full_name if rate.updated_by else current_user.full_name
    return LaborRateOut(
        high_let_rate=rate.high_let_rate,
        low_let_rate=rate.low_let_rate,
        currency=rate.currency,
        is_active=rate.is_active,
        remarks=rate.remarks,
        last_updated_at=rate.updated_at,
        last_updated_by=upd_by,
    )


# =========================================================================
# 2. Quality Inspection & Manual Bata (Checker / Inspector)
# =========================================================================

@router.post("/{token}/initial-qc", response_model=QualityCheckOut, status_code=status.HTTP_201_CREATED)
def submit_initial_quality_check(
    token: str,
    data: QualityCheckCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("checker", "admin", "owner")),
):
    """
    Initial Quality Check for loaded truck (Private Vendor).
    Captures moisture %, ratio %, and manual Bata 1 (kg) deduction.
    """
    try:
        rec = inward_service.record_quality_check(db, token, "INITIAL_QC", data, current_user.id)
        return inward_service.format_qc_out(rec)
    except LookupError as e:
        raise _not_found(e)
    except ValueError as e:
        raise _bad_request(e)


@router.post("/{token}/final-qc", response_model=QualityCheckOut, status_code=status.HTTP_201_CREATED)
def submit_post_unloading_quality_check(
    token: str,
    data: QualityCheckCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("checker", "admin", "owner")),
):
    """
    Post-Unloading Quality Check (Private Vendor).
    Captures moisture %, ratio %, and manual Bata 2 (kg) deduction.
    """
    try:
        rec = inward_service.record_quality_check(db, token, "FINAL_QC", data, current_user.id)
        return inward_service.format_qc_out(rec)
    except LookupError as e:
        raise _not_found(e)
    except ValueError as e:
        raise _bad_request(e)


@router.get("/{token}/qc-summary", response_model=QualityCheckSummaryOut)
def get_quality_check_summary(
    token: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("checker", "supervisor", "accounts", "admin", "owner")),
):
    """
    View summary of all QC checks, display averages, and total Bata deduction.
    """
    try:
        return inward_service.get_quality_summary(db, token)
    except LookupError as e:
        raise _not_found(e)


@router.post("/{token}/qc-photo", response_model=QualityCheckOut)
def upload_qc_sample_photo(
    token: str,
    qc_stage: str = Form("INITIAL_QC", description="INITIAL_QC or FINAL_QC"),
    photo: UploadFile = File(..., description="Grain sample or moisture meter photo (JPG/PNG/WEBP, max 2 MB)"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("checker", "admin", "owner")),
):
    """
    Upload grain sample or moisture-meter photo to Cloudinary and attach it to the QC record.
    """
    try:
        rec = inward_service.attach_qc_photo(db, token, qc_stage.strip().upper(), photo, current_user.id)
        return inward_service.format_qc_out(rec)
    except LookupError as e:
        raise _not_found(e)
    except ValueError as e:
        raise _bad_request(e)


@router.patch("/{token}/qc/{qc_id}", response_model=QualityCheckOut)
def edit_quality_check(
    token: str,
    qc_id: int,
    data: QualityCheckUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("checker", "admin", "owner")),
):
    """
    Edit a QC record (moisture %, ratio %, bata kg, remarks) BEFORE settlement invoice is finalized.
    Audit logged automatically.
    """
    try:
        rec = inward_service.update_quality_check(db, token, qc_id, data, current_user.id)
        return inward_service.format_qc_out(rec)
    except LookupError as e:
        raise _not_found(e)
    except ValueError as e:
        raise _bad_request(e)


@router.delete("/{token}/qc/{qc_id}")
def delete_quality_check(
    token: str,
    qc_id: int,
    reason: str = Query(default="Deleted by checker", min_length=3),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("checker", "admin", "owner")),
):
    """
    Soft-delete a QC record BEFORE settlement invoice is finalized. Audit logged automatically.
    """
    try:
        return inward_service.delete_quality_check(db, token, qc_id, current_user.id, reason=reason)
    except LookupError as e:
        raise _not_found(e)
    except ValueError as e:
        raise _bad_request(e)


@router.post("/{token}/qc-decision", response_model=QualityCheckOut)
def submit_qc_decision(
    token: str,
    data: QCDecisionRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("checker", "admin", "owner")),
):
    """
    Set QC decision (APPROVED, ON_HOLD, or REJECTED) with mandatory reason.
    ON_HOLD / REJECTED flags the record for Admin review and updates inward entry status.
    """
    try:
        rec = inward_service.record_qc_decision(db, token, data, current_user.id)
        return inward_service.format_qc_out(rec)
    except LookupError as e:
        raise _not_found(e)
    except ValueError as e:
        raise _bad_request(e)


# =========================================================================
# 3. Godown Unloading & Invoice 1 (Supervisor, Accounts)
# =========================================================================

@router.post("/{token}/godown-unloading", status_code=status.HTTP_201_CREATED)
def submit_godown_bag_counts_and_generate_invoice1(
    token: str,
    data: GodownUnloadingCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("supervisor", "accounts", "admin", "owner")),
):
    """
    Record godown unloading bag counts (High-Let & Low-Let) and auto-generate Invoice 1 (Labor).
    """
    try:
        unloading, inv1 = inward_service.record_godown_unloading(db, token, data, current_user.id)
        return {
            "status": "success",
            "message": "Godown unloading recorded & Invoice 1 (Labor Invoice) generated",
            "unloading": inward_service.get_godown_unloading_details(db, token),
            "invoice_1": inward_service._format_invoice_out(inv1),
        }
    except LookupError as e:
        raise _not_found(e)
    except ValueError as e:
        raise _bad_request(e)


@router.get("/{token}/godown-unloading", response_model=GodownUnloadingOut)
def get_godown_unloading_details(
    token: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("supervisor", "accounts", "admin", "owner")),
):
    """
    Fetch godown unloading bag counts and labor details.
    """
    try:
        return inward_service.get_godown_unloading_details(db, token)
    except LookupError as e:
        raise _not_found(e)


# =========================================================================
# 4. Tare Weighment (Weighbridge)
# =========================================================================

@router.post("/{token}/tare-weighment", status_code=status.HTTP_201_CREATED)
def record_tare_weighment(
    token: str,
    data: TareWeighmentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("weighbridge", "supervisor", "admin", "owner")),
):
    """
    Record empty truck Tare Weight (kg), generate Tare Slip, compute Net Weight,
    and generate Invoice 2 (Material Cost / Vendor Payable).
    """
    try:
        weigh_rec, inv2 = inward_service.record_tare_weighment(db, token, data, current_user.id)
        entry = weigh_rec.gate_inward_entry
        tare_out = TareWeighmentOut(
            inward_id=weigh_rec.inward_id,
            token=entry.gate_token,
            vehicle_number=entry.vehicle_number,
            gross_weight_kg=weigh_rec.gross_weight,
            tare_weight_kg=weigh_rec.tare_weight,
            tare_slip_number=weigh_rec.tare_slip_number or "",
            net_weight_kg=weigh_rec.net_weight_kg or Decimal("0.00"),
            recorded_at=weigh_rec.tare_date_time,
        )
        return {
            "status": "success",
            "message": "Tare weight recorded and Invoice 2 generated",
            "weighment": tare_out,
            "invoice_2": inward_service._format_invoice_out(inv2),
        }
    except LookupError as e:
        raise _not_found(e)
    except ValueError as e:
        raise _bad_request(e)


# =========================================================================
# 5. Shortage & Invoicing (Accounts, Owner, Supervisor)
# =========================================================================

@router.get("/{token}/shortage-check", response_model=ShortageCheckOut)
def get_govt_tender_shortage_excess_status(
    token: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("accounts", "supervisor", "admin", "owner")),
):
    """
    Check shortage/excess comparison between Actual Net Weight and Challan Quantity.
    Returns RED_SHORTAGE, YELLOW_EXCESS, or GREEN_MATCH alert.
    """
    try:
        return inward_service.get_shortage_check(db, token)
    except LookupError as e:
        raise _not_found(e)


@router.get("/{token}/invoices", response_model=InwardInvoicesOverviewOut)
def get_inward_invoices_overview(
    token: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("accounts", "supervisor", "admin", "owner")),
):
    """
    Fetch both Invoice 1 (Labor) and Invoice 2 (Material/Vendor) with full details and shortage status.
    """
    try:
        return inward_service.get_invoices_overview(db, token)
    except LookupError as e:
        raise _not_found(e)


@router.get("/invoices/all", response_model=list[InwardInvoiceSummaryItem])
def list_all_inward_invoices(
    channel: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"), 
    invoice_type: str | None = Query(default=None),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("accounts", "admin", "owner")),
):
    """
    Searchable and filterable list of all inward invoices for Accounts dashboard.
    """
    return inward_service.list_all_invoices(
        db, channel=channel, status_filter=status_filter, invoice_type=invoice_type, skip=skip, limit=limit
    )


@router.get("/invoices/{invoice_id}", response_model=InvoiceOut)
def get_single_inward_invoice_details(
    invoice_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("accounts", "admin", "owner")),
):
    """
    Fetch single invoice details with itemized calculation and audit trail.
    """
    try:
        return inward_service.get_single_invoice(db, invoice_id)
    except LookupError as e:
        raise _not_found(e)


@router.patch("/invoices/{invoice_id}/manual-override", response_model=InvoiceOut)
def manual_override_inward_invoice(
    invoice_id: int,
    data: InvoiceManualOverrideRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("supervisor", "accounts", "admin", "owner")),
):
    """
    Set or override weights, bag counts, rate_per_kg, bata, or total amounts with audit logging.
    Supervisor can update draft invoices before finalization; Accounts/Admin/Owner can override anytime.
    """
    try:
        role_name = current_user.role.name if current_user.role else "accounts"
        inv = inward_service.manual_override_invoice(db, invoice_id, data, current_user.id, user_role=role_name)
        return inward_service._format_invoice_out(inv)
    except LookupError as e:
        raise _not_found(e)
    except ValueError as e:
        raise _bad_request(e)


@router.post("/{token}/finalize-settlement")
def finalize_inward_and_approve_payment(
    token: str,
    data: InwardFinalizeRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("accounts", "admin", "owner")),
):
    """
    Finalize inward entry: locks invoices, approves payment, transitions status to INWARD_COMPLETED.
    """
    try:
        return inward_service.finalize_inward_settlement(db, token, data, current_user.id)
    except LookupError as e:
        raise _not_found(e)
    except ValueError as e:
        raise _bad_request(e)


# ---------- Vehicle Master & Farmer Purchase History ----------
@router.post("/vehicles", response_model=VehicleOut, status_code=status.HTTP_201_CREATED)
def create_vehicle(
    data: VehicleCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("gate_guard", "supervisor", "admin", "owner")),
):
    try:
        return inward_service.create_vehicle(db, data.model_dump(), current_user.id)
    except ValueError as e:
        raise _bad_request(e)


@router.get("/vehicles", response_model=list[VehicleOut])
def list_vehicles(
    search: str | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("gate_guard", "weighbridge", "supervisor", "accounts", "admin", "owner")),
):
    return inward_service.list_vehicles(db, search=search)


@router.get("/farmers/{party_id}/history", response_model=FarmerPurchaseHistoryOut)
def get_farmer_purchase_history(
    party_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("accounts", "supervisor", "admin", "owner")),
):
    try:
        return inward_service.get_farmer_purchase_history(db, party_id)
    except LookupError as e:
        raise _not_found(e)
