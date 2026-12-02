from datetime import datetime, timezone
from decimal import Decimal
from sqlalchemy import desc, func, or_
from sqlalchemy.orm import Session

from app.auth.models import User
from app.staff.gate_guard.models import GateInwardEntry
from app.staff.weighbridge.models import WeighmentRecord
from app.staff.inward.models import (
    InwardLaborRate,
    InwardQualityCheck,
    InwardGodownUnloading,
    InwardInvoice,
    InwardInvoiceAuditLog,
)
from app.staff.inward.schemas import (
    LaborRateUpdate,
    QualityCheckCreate,
    QualityCheckOut,
    QualityCheckSummaryOut,
    GodownUnloadingCreate,
    GodownUnloadingOut,
    TareWeighmentCreate,
    TareWeighmentOut,
    ShortageCheckOut,
    InvoiceOut,
    InvoiceAuditLogOut,
    InwardInvoicesOverviewOut,
    InvoiceManualOverrideRequest,
    InwardFinalizeRequest,
    InwardInvoiceSummaryItem,
    InwardTokenItem,
    InwardTokenListResponse,
)


def _to_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


class InwardWorkflowService:

    # =========================================================================
    # Helpers
    # =========================================================================

    def get_inward_entry(self, db: Session, token: str) -> GateInwardEntry:
        entry = (
            db.query(GateInwardEntry)
            .filter(
                or_(
                    GateInwardEntry.gate_token == token,
                    GateInwardEntry.vehicle_number == token,
                )
            )
            .first()
        )
        if not entry:
            raise LookupError(f"Inward truck with token or vehicle number '{token}' not found.")
        return entry

    def get_weighment_record(self, db: Session, inward_id: int) -> WeighmentRecord:
        rec = db.query(WeighmentRecord).filter(WeighmentRecord.inward_id == inward_id).first()
        if not rec:
            raise LookupError(f"Weighment record for inward ID {inward_id} not found.")
        return rec

    # =========================================================================
    # 1. Labor Rates Management
    # =========================================================================

    def get_or_create_labor_rates(self, db: Session) -> InwardLaborRate:
        rate = db.query(InwardLaborRate).filter(InwardLaborRate.is_active == True).order_by(desc(InwardLaborRate.id)).first()
        if not rate:
            rate = InwardLaborRate(
                high_let_rate=Decimal("15.00"),
                low_let_rate=Decimal("5.00"),
                currency="INR",
                is_active=True,
                remarks="Default System Rates",
            )
            db.add(rate)
            db.commit()
            db.refresh(rate)
        return rate

    def update_labor_rates(self, db: Session, data: LaborRateUpdate, user_id: int) -> InwardLaborRate:
        rate = self.get_or_create_labor_rates(db)
        rate.high_let_rate = data.high_let_rate
        rate.low_let_rate = data.low_let_rate
        rate.remarks = data.remarks
        rate.updated_by_id = user_id
        db.commit()
        db.refresh(rate)
        return rate

    # =========================================================================
    # 2. Quality Check & Manual Bata
    # =========================================================================

    def record_quality_check(
        self, db: Session, token: str, stage: str, data: QualityCheckCreate, user_id: int
    ) -> InwardQualityCheck:
        entry = self.get_inward_entry(db, token)

        existing = (
            db.query(InwardQualityCheck)
            .filter(
                InwardQualityCheck.inward_id == entry.id,
                InwardQualityCheck.qc_stage == stage,
            )
            .first()
        )
        if existing:
            existing.moisture_percent = data.moisture_percent
            existing.product_ratio_percent = data.product_ratio_percent
            existing.bata_kg = data.bata_kg
            existing.remarks = data.remarks
            existing.inspector_id = user_id
            db.commit()
            db.refresh(existing)
            qc_rec = existing
        else:
            qc_rec = InwardQualityCheck(
                inward_id=entry.id,
                qc_stage=stage,
                moisture_percent=data.moisture_percent,
                product_ratio_percent=data.product_ratio_percent,
                bata_kg=data.bata_kg,
                inspector_id=user_id,
                remarks=data.remarks,
            )
            db.add(qc_rec)
            db.commit()
            db.refresh(qc_rec)

        if stage == "INITIAL_QC":
            entry.status = "TIER1_QC_DONE"
        elif stage == "FINAL_QC":
            entry.status = "TIER2_QC_DONE"
            # If Material invoice already created, update bata in invoice
            mat_inv = (
                db.query(InwardInvoice)
                .filter(
                    InwardInvoice.inward_id == entry.id,
                    InwardInvoice.invoice_type.in_(["MATERIAL_COST", "VENDOR_PAYABLE"]),
                )
                .first()
            )
            if mat_inv:
                self._recalculate_material_invoice(db, entry, mat_inv)

        db.commit()
        return qc_rec

    def get_quality_summary(self, db: Session, token: str) -> QualityCheckSummaryOut:
        entry = self.get_inward_entry(db, token)
        checks = db.query(InwardQualityCheck).filter(InwardQualityCheck.inward_id == entry.id).all()

        initial_qc = next((c for c in checks if c.qc_stage == "INITIAL_QC"), None)
        final_qc = next((c for c in checks if c.qc_stage == "FINAL_QC"), None)

        def _to_qc_out(c: InwardQualityCheck | None) -> QualityCheckOut | None:
            if not c:
                return None
            inspector_name = c.inspector.full_name if c.inspector else None
            return QualityCheckOut(
                id=c.id,
                inward_id=c.inward_id,
                qc_stage=c.qc_stage,
                moisture_percent=c.moisture_percent,
                product_ratio_percent=c.product_ratio_percent,
                bata_kg=c.bata_kg,
                inspector_name=inspector_name,
                inspected_at=c.inspected_at,
                remarks=c.remarks,
            )

        avg_moisture = None
        avg_ratio = None
        if initial_qc and final_qc:
            avg_moisture = (initial_qc.moisture_percent + final_qc.moisture_percent) / Decimal("2.00")
            avg_ratio = (initial_qc.product_ratio_percent + final_qc.product_ratio_percent) / Decimal("2.00")

        total_bata = sum((c.bata_kg for c in checks), Decimal("0.00"))

        return QualityCheckSummaryOut(
            token=entry.gate_token,
            vehicle_number=entry.vehicle_number,
            initial_qc=_to_qc_out(initial_qc),
            final_qc=_to_qc_out(final_qc),
            display_avg_moisture=avg_moisture,
            display_avg_ratio=avg_ratio,
            total_bata_kg=total_bata,
        )

    # =========================================================================
    # 3. Godown Unloading & Invoice 1 (Labor)
    # =========================================================================

    def record_godown_unloading(
        self, db: Session, token: str, data: GodownUnloadingCreate, user_id: int
    ) -> tuple[InwardGodownUnloading, InwardInvoice]:
        entry = self.get_inward_entry(db, token)
        rates = self.get_or_create_labor_rates(db)

        total_bags = data.high_let_bags + data.low_let_bags
        unloading = db.query(InwardGodownUnloading).filter(InwardGodownUnloading.inward_id == entry.id).first()

        if unloading:
            unloading.high_let_bags = data.high_let_bags
            unloading.low_let_bags = data.low_let_bags
            unloading.total_bags = total_bags
            unloading.godown_number = data.godown_number
            unloading.supervisor_id = user_id
            unloading.supervisor_notes = data.supervisor_notes
        else:
            unloading = InwardGodownUnloading(
                inward_id=entry.id,
                high_let_bags=data.high_let_bags,
                low_let_bags=data.low_let_bags,
                total_bags=total_bags,
                godown_number=data.godown_number,
                supervisor_id=user_id,
                supervisor_notes=data.supervisor_notes,
            )
            db.add(unloading)

        db.flush()

        # Generate or update Invoice 1 (Labor Unloading Invoice)
        labor_subtotal = (data.high_let_bags * rates.high_let_rate) + (data.low_let_bags * rates.low_let_rate)

        inv1 = (
            db.query(InwardInvoice)
            .filter(
                InwardInvoice.inward_id == entry.id,
                InwardInvoice.invoice_type == "LABOR_UNLOADING",
            )
            .first()
        )
        if not inv1:
            inv1_number = f"INV-LBR-{datetime.now().strftime('%Y%m')}-{entry.id:04d}"
            inv1 = InwardInvoice(
                invoice_number=inv1_number,
                inward_id=entry.id,
                invoice_type="LABOR_UNLOADING",
                procurement_channel=entry.procurement_channel,
                payee_name=f"Godown Unloading Team ({data.godown_number})",
                high_let_bags=data.high_let_bags,
                high_let_rate=rates.high_let_rate,
                low_let_bags=data.low_let_bags,
                low_let_rate=rates.low_let_rate,
                subtotal_amount=labor_subtotal,
                total_amount=labor_subtotal,
                status="DRAFT_EDITABLE",
            )
            db.add(inv1)
        else:
            if not inv1.is_overridden:
                inv1.high_let_bags = data.high_let_bags
                inv1.high_let_rate = rates.high_let_rate
                inv1.low_let_bags = data.low_let_bags
                inv1.low_let_rate = rates.low_let_rate
                inv1.subtotal_amount = labor_subtotal
                inv1.total_amount = labor_subtotal

        entry.status = "GODOWN_UNLOADED"
        db.commit()
        db.refresh(unloading)
        db.refresh(inv1)
        return unloading, inv1

    def get_godown_unloading_details(self, db: Session, token: str) -> GodownUnloadingOut:
        entry = self.get_inward_entry(db, token)
        unloading = db.query(InwardGodownUnloading).filter(InwardGodownUnloading.inward_id == entry.id).first()
        if not unloading:
            raise LookupError(f"Godown unloading record not found for token '{token}'.")

        sup_name = unloading.supervisor.full_name if unloading.supervisor else None
        return GodownUnloadingOut(
            id=unloading.id,
            inward_id=unloading.inward_id,
            token=entry.gate_token,
            high_let_bags=unloading.high_let_bags,
            low_let_bags=unloading.low_let_bags,
            total_bags=unloading.total_bags,
            godown_number=unloading.godown_number,
            supervisor_name=sup_name,
            unloaded_at=unloading.unloaded_at,
            supervisor_notes=unloading.supervisor_notes,
        )

    # =========================================================================
    # 4. Tare Weighment & Invoice 2 Generation
    # =========================================================================

    def record_tare_weighment(
        self, db: Session, token: str, data: TareWeighmentCreate, user_id: int
    ) -> tuple[WeighmentRecord, InwardInvoice]:
        entry = self.get_inward_entry(db, token)
        weigh_rec = self.get_weighment_record(db, entry.id)

        now = datetime.now(timezone.utc)
        tare_slip = weigh_rec.tare_slip_number or f"SLIP-TARE-{datetime.now().strftime('%Y%m')}-{entry.id:04d}"

        weigh_rec.tare_weight = data.tare_weight_kg
        weigh_rec.tare_date_time = now
        weigh_rec.tare_slip_number = tare_slip
        weigh_rec.tare_operator_id = user_id
        weigh_rec.tare_manual_override = data.manual_override
        weigh_rec.tare_remarks = data.operator_remarks
        weigh_rec.net_weight_kg = weigh_rec.gross_weight - data.tare_weight_kg
        weigh_rec.status = "TARE_RECORDED"

        entry.status = "TARE_WEIGHED"
        db.flush()

        # Generate or update Invoice 2 (Material Cost / Vendor Payable Invoice)
        inv2_type = "MATERIAL_COST" if entry.procurement_channel == "Government Tender" else "VENDOR_PAYABLE"
        inv2 = (
            db.query(InwardInvoice)
            .filter(
                InwardInvoice.inward_id == entry.id,
                InwardInvoice.invoice_type.in_(["MATERIAL_COST", "VENDOR_PAYABLE"]),
            )
            .first()
        )
        if not inv2:
            inv2_num = f"INV-MAT-{datetime.now().strftime('%Y%m')}-{entry.id:04d}"
            inv2 = InwardInvoice(
                invoice_number=inv2_num,
                inward_id=entry.id,
                invoice_type=inv2_type,
                procurement_channel=entry.procurement_channel,
                payee_name=entry.source_name or entry.driver_name or "Vendor",
                status="DRAFT_EDITABLE",
            )
            db.add(inv2)

        self._recalculate_material_invoice(db, entry, inv2)

        db.commit()
        db.refresh(weigh_rec)
        db.refresh(inv2)
        return weigh_rec, inv2

    def _recalculate_material_invoice(self, db: Session, entry: GateInwardEntry, inv: InwardInvoice) -> None:
        if inv.is_overridden:
            return  # Respect Accounts manual override

        weigh_rec = db.query(WeighmentRecord).filter(WeighmentRecord.inward_id == entry.id).first()
        gross_wt = weigh_rec.gross_weight if weigh_rec else Decimal("0.00")
        tare_wt = weigh_rec.tare_weight if weigh_rec and weigh_rec.tare_weight else Decimal("0.00")
        gross_tare_diff = gross_wt - tare_wt

        # Total Bata from Quality Checks
        checks = db.query(InwardQualityCheck).filter(InwardQualityCheck.inward_id == entry.id).all()
        total_bata = sum((c.bata_kg for c in checks), Decimal("0.00"))

        net_weight = gross_tare_diff - total_bata
        if net_weight < Decimal("0.00"):
            net_weight = Decimal("0.00")

        # Rate
        rate_per_kg = entry.unit_price if entry.unit_price and entry.unit_price > 0 else Decimal("22.00")

        # Quality averages
        init_qc = next((c for c in checks if c.qc_stage == "INITIAL_QC"), None)
        final_qc = next((c for c in checks if c.qc_stage == "FINAL_QC"), None)
        if init_qc and final_qc:
            inv.avg_moisture_percent = (init_qc.moisture_percent + final_qc.moisture_percent) / Decimal("2.00")
            inv.avg_ratio_percent = (init_qc.product_ratio_percent + final_qc.product_ratio_percent) / Decimal("2.00")

        # Shortage calculation for Govt Tender
        challan_qty = entry.expected_quantity  # Stored in kg
        if challan_qty and challan_qty > 0 and entry.procurement_channel == "Government Tender":
            diff = net_weight - challan_qty
            inv.challan_quantity_kg = challan_qty
            inv.shortage_kg = abs(diff)
            inv.shortage_percentage = (diff / challan_qty) * Decimal("100.00")
            if diff < Decimal("-0.01"):
                inv.shortage_alert_level = "RED_SHORTAGE"
            elif diff > Decimal("0.01"):
                inv.shortage_alert_level = "YELLOW_EXCESS"
            else:
                inv.shortage_alert_level = "GREEN_MATCH"
        else:
            inv.shortage_alert_level = "NONE"

        total_payable = net_weight * rate_per_kg

        inv.gross_weight_kg = gross_wt
        inv.tare_weight_kg = tare_wt
        inv.bata_deduction_kg = total_bata
        inv.net_weight_kg = net_weight
        inv.rate_per_kg = rate_per_kg
        inv.subtotal_amount = total_payable
        inv.total_amount = total_payable

    # =========================================================================
    # 5. Shortage Check Service
    # =========================================================================

    def get_shortage_check(self, db: Session, token: str) -> ShortageCheckOut:
        entry = self.get_inward_entry(db, token)
        weigh_rec = self.get_weighment_record(db, entry.id)

        net_wt = weigh_rec.net_weight_kg or (weigh_rec.gross_weight - (weigh_rec.tare_weight or Decimal("0.00")))
        challan_qty = entry.expected_quantity

        diff = None
        diff_pct = None
        alert_level = "NONE"
        alert_msg = "No shortage calculation needed."

        if challan_qty and challan_qty > 0:
            diff = net_wt - challan_qty
            diff_pct = (diff / challan_qty) * Decimal("100.00")
            if diff < Decimal("-0.01"):
                alert_level = "RED_SHORTAGE"
                alert_msg = f"SHORTAGE DETECTED: {abs(diff):.2f} kg less than Challan Quantity ({diff_pct:.2f}%)"
            elif diff > Decimal("0.01"):
                alert_level = "YELLOW_EXCESS"
                alert_msg = f"EXCESS DETECTED: {diff:.2f} kg more than Challan Quantity (+{diff_pct:.2f}%)"
            else:
                alert_level = "GREEN_MATCH"
                alert_msg = "Weight matches Challan Quantity exactly."

        return ShortageCheckOut(
            token=entry.gate_token,
            vehicle_number=entry.vehicle_number,
            procurement_channel=entry.procurement_channel,
            tender_number=entry.tender_number,
            challan_quantity_kg=challan_qty,
            actual_net_weight_kg=net_wt,
            difference_kg=diff,
            difference_percentage=diff_pct,
            alert_level=alert_level,
            alert_message=alert_msg,
        )

    # =========================================================================
    # 6. Invoices Overview & Accounts Override
    # =========================================================================

    def _format_invoice_out(self, inv: InwardInvoice) -> InvoiceOut:
        audit_logs = [
            InvoiceAuditLogOut(
                id=a.id,
                field_name=a.field_name,
                old_value=a.old_value,
                new_value=a.new_value,
                reason=a.reason,
                modified_by_name=a.modified_by.full_name if a.modified_by else None,
                created_at=a.created_at,
            )
            for a in inv.audit_logs
        ]
        return InvoiceOut(
            id=inv.id,
            invoice_number=inv.invoice_number,
            inward_id=inv.inward_id,
            gate_token=inv.gate_inward_entry.gate_token if inv.gate_inward_entry else "",
            invoice_type=inv.invoice_type,
            procurement_channel=inv.procurement_channel,
            payee_name=inv.payee_name,
            gross_weight_kg=inv.gross_weight_kg,
            tare_weight_kg=inv.tare_weight_kg,
            bata_deduction_kg=inv.bata_deduction_kg,
            net_weight_kg=inv.net_weight_kg,
            rate_per_kg=inv.rate_per_kg,
            high_let_bags=inv.high_let_bags,
            high_let_rate=inv.high_let_rate,
            low_let_bags=inv.low_let_bags,
            low_let_rate=inv.low_let_rate,
            subtotal_amount=inv.subtotal_amount,
            total_amount=inv.total_amount,
            status=inv.status,
            is_overridden=inv.is_overridden,
            override_reason=inv.override_reason,
            challan_quantity_kg=inv.challan_quantity_kg,
            shortage_kg=inv.shortage_kg,
            shortage_alert_level=inv.shortage_alert_level,
            avg_moisture_percent=inv.avg_moisture_percent,
            avg_ratio_percent=inv.avg_ratio_percent,
            notes=inv.notes,
            created_at=inv.created_at,
            audit_logs=audit_logs,
        )

    def get_invoices_overview(self, db: Session, token: str) -> InwardInvoicesOverviewOut:
        entry = self.get_inward_entry(db, token)
        invoices = db.query(InwardInvoice).filter(InwardInvoice.inward_id == entry.id).all()

        inv1 = next((i for i in invoices if i.invoice_type == "LABOR_UNLOADING"), None)
        inv2 = next((i for i in invoices if i.invoice_type in ["MATERIAL_COST", "VENDOR_PAYABLE"]), None)

        shortage_check = None
        if entry.procurement_channel == "Government Tender":
            try:
                shortage_check = self.get_shortage_check(db, token)
            except Exception:
                pass

        return InwardInvoicesOverviewOut(
            token=entry.gate_token,
            vehicle_number=entry.vehicle_number,
            procurement_channel=entry.procurement_channel,
            current_stage=entry.status,
            invoice_1_labor=self._format_invoice_out(inv1) if inv1 else None,
            invoice_2_material=self._format_invoice_out(inv2) if inv2 else None,
            shortage_check=shortage_check,
        )

    def get_single_invoice(self, db: Session, invoice_id: int) -> InvoiceOut:
        inv = db.query(InwardInvoice).filter(InwardInvoice.id == invoice_id).first()
        if not inv:
            raise LookupError(f"Invoice #{invoice_id} not found.")
        return self._format_invoice_out(inv)

    def manual_override_invoice(
        self, db: Session, invoice_id: int, data: InvoiceManualOverrideRequest, user_id: int
    ) -> InwardInvoice:
        inv = db.query(InwardInvoice).filter(InwardInvoice.id == invoice_id).first()
        if not inv:
            raise LookupError(f"Invoice #{invoice_id} not found.")

        # Fields tracking
        fields_to_check = [
            ("net_weight_kg", data.override_net_weight_kg),
            ("rate_per_kg", data.override_rate_per_kg),
            ("high_let_bags", data.override_high_let_bags),
            ("low_let_bags", data.override_low_let_bags),
            ("high_let_rate", data.override_high_let_rate),
            ("low_let_rate", data.override_low_let_rate),
            ("bata_deduction_kg", data.override_bata_kg),
            ("total_amount", data.override_total_amount),
        ]

        changes_made = False
        for field, new_val in fields_to_check:
            if new_val is not None:
                old_val = getattr(inv, field)
                if old_val != new_val:
                    # Log audit
                    log_entry = InwardInvoiceAuditLog(
                        invoice_id=inv.id,
                        modified_by_id=user_id,
                        field_name=field,
                        old_value=str(old_val),
                        new_value=str(new_val),
                        reason=data.adjustment_reason,
                    )
                    db.add(log_entry)
                    setattr(inv, field, new_val)
                    changes_made = True

        if changes_made:
            inv.is_overridden = True
            inv.status = "OVERRIDDEN_BY_ACCOUNTS"
            inv.override_reason = data.adjustment_reason
            db.commit()
            db.refresh(inv)

        return inv

    def finalize_inward_settlement(self, db: Session, token: str, data: InwardFinalizeRequest, user_id: int) -> dict:
        entry = self.get_inward_entry(db, token)
        invoices = db.query(InwardInvoice).filter(InwardInvoice.inward_id == entry.id).all()

        now = datetime.now(timezone.utc)
        for inv in invoices:
            inv.status = "FINALIZED"
            inv.finalized_by_id = user_id
            inv.finalized_at = now
            if data.approval_notes:
                inv.notes = f"{inv.notes or ''}\n[Approved by user {user_id}]: {data.approval_notes}".strip()

        entry.status = "INWARD_COMPLETED"
        db.commit()
        return {
            "status": "success",
            "message": "Inward settlement finalized successfully.",
            "token": entry.gate_token,
            "vehicle_number": entry.vehicle_number,
            "finalized_at": now.isoformat(),
            "invoices_finalized": len(invoices),
        }

    def list_all_invoices(
        self,
        db: Session,
        channel: str | None = None,
        status_filter: str | None = None,
        invoice_type: str | None = None,
        skip: int = 0,
        limit: int = 50,
    ) -> list[InwardInvoiceSummaryItem]:
        if hasattr(channel, "default"):
            channel = channel.default
        if hasattr(status_filter, "default"):
            status_filter = status_filter.default
        if hasattr(invoice_type, "default"):
            invoice_type = invoice_type.default
        skip = getattr(skip, "default", skip)
        limit = getattr(limit, "default", limit)
        skip = int(skip) if skip is not None else 0
        limit = int(limit) if limit is not None else 50
        q = db.query(InwardInvoice)
        if channel:
            q = q.filter(InwardInvoice.procurement_channel == channel)
        if status_filter:
            q = q.filter(InwardInvoice.status == status_filter)
        if invoice_type:
            q = q.filter(InwardInvoice.invoice_type == invoice_type)

        q = q.order_by(desc(InwardInvoice.id)).offset(skip).limit(limit)
        invoices = q.all()

        items = []
        for inv in invoices:
            token = inv.gate_inward_entry.gate_token if inv.gate_inward_entry else ""
            veh = inv.gate_inward_entry.vehicle_number if inv.gate_inward_entry else ""
            items.append(
                InwardInvoiceSummaryItem(
                    id=inv.id,
                    invoice_number=inv.invoice_number,
                    token=token,
                    vehicle_number=veh,
                    invoice_type=inv.invoice_type,
                    procurement_channel=inv.procurement_channel,
                    payee_name=inv.payee_name,
                    net_weight_kg=inv.net_weight_kg,
                    total_amount=inv.total_amount,
                    status=inv.status,
                    is_overridden=inv.is_overridden,
                    shortage_alert_level=inv.shortage_alert_level,
                    created_at=inv.created_at,
                )
            )
        return items

    def list_inward_tokens(
        self,
        db: Session,
        search: str | None = None,
        status_filter: str | None = None,
        pending_unloading_only: bool = False,
        include_cancelled: bool = False,
        skip: int = 0,
        limit: int = 100,
    ) -> InwardTokenListResponse:
        """
        Return all entered inward gate_tokens and vehicle numbers for dropdowns/selectors
        in Inward Settlement and Godown Unloading sections.
        """
        query = db.query(GateInwardEntry).filter(GateInwardEntry.is_deleted.is_(False))

        if not include_cancelled:
            query = query.filter(GateInwardEntry.status != "CANCELLED")

        if status_filter and isinstance(status_filter, str) and status_filter.strip():
            query = query.filter(GateInwardEntry.status == status_filter.strip().upper())

        if search and isinstance(search, str) and search.strip():
            pattern = f"%{search.strip()}%"
            query = query.filter(
                or_(
                    GateInwardEntry.gate_token.ilike(pattern),
                    GateInwardEntry.vehicle_number.ilike(pattern),
                    GateInwardEntry.driver_name.ilike(pattern),
                    GateInwardEntry.mandi_name.ilike(pattern),
                )
            )

        unloaded_ids = {
            row[0]
            for row in db.query(InwardGodownUnloading.inward_id)
            .filter(InwardGodownUnloading.is_deleted.is_(False))
            .all()
        }
        if pending_unloading_only and unloaded_ids:
            query = query.filter(GateInwardEntry.id.notin_(unloaded_ids))

        total = query.count()
        entries = (
            query.order_by(desc(GateInwardEntry.id))
            .offset(max(0, int(skip)))
            .limit(max(1, int(limit)))
            .all()
        )

        items = [
            InwardTokenItem(
                inward_id=e.id,
                gate_token=e.gate_token,
                vehicle_number=e.vehicle_number,
                label=f"{e.gate_token} — {e.vehicle_number}",
                driver_name=e.driver_name,
                material_type=e.material_type,
                procurement_channel=e.procurement_channel,
                mandi_name=e.mandi_name,
                status=e.status,
                is_godown_unloaded=e.id in unloaded_ids,
                arrival_date_time=e.arrival_date_time,
            )
            for e in entries
        ]
        return InwardTokenListResponse(total=total, items=items)


inward_service = InwardWorkflowService()
