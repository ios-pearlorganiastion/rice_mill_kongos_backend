from datetime import date, datetime, time, timezone
from decimal import Decimal
from fastapi import UploadFile
from sqlalchemy import desc, func, or_
from sqlalchemy.orm import Session

from app.auth.models import User
from app.core.uploads import upload_image_to_cloudinary
from app.notifications.service import notification_service
from app.staff.gate_guard.models import GateInwardEntry
from app.staff.weighbridge.models import WeighmentRecord
from app.staff.inward.models import (
    InwardLaborRate,
    InwardQualityCheck,
    InwardQCAuditLog,
    InwardQCStandard,
    InwardGodownUnloading,
    InwardInvoice,
    InwardInvoiceAuditLog,
)
from app.staff.inward.schemas import (
    AdminQCAnalyticsOut,
    AdminQCOverrideRequest,
    AdminQCReviewRequest,
    CheckerDashboardOut,
    CheckerQueueItemOut,
    CheckerQueueListResponse,
    InspectorAnalyticsItem,
    LaborRateUpdate,
    MandiQCAnalyticsItem,
    QCAuditLogOut,
    QCDecisionRequest,
    QCStandardOut,
    QCStandardUpsertRequest,
    QualityCheckCreate,
    QualityCheckOut,
    QualityCheckSummaryOut,
    QualityCheckUpdate,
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

    def format_qc_out(self, c: InwardQualityCheck) -> QualityCheckOut:
        entry = c.gate_inward_entry
        inspector_name = c.inspector.full_name if c.inspector else None
        reviewer_name = c.admin_reviewer.full_name if c.admin_reviewer else None
        return QualityCheckOut(
            id=c.id,
            inward_id=c.inward_id,
            gate_token=entry.gate_token if entry else None,
            vehicle_number=entry.vehicle_number if entry else None,
            material_type=entry.material_type if entry else None,
            qc_stage=c.qc_stage,
            moisture_percent=c.moisture_percent,
            product_ratio_percent=c.product_ratio_percent,
            bata_kg=c.bata_kg,
            inspector_name=inspector_name,
            inspected_at=c.inspected_at,
            remarks=c.remarks,
            sample_photo_url=c.sample_photo_url,
            decision=c.decision,
            is_flagged=c.is_flagged,
            flag_reason=c.flag_reason,
            admin_review_status=c.admin_review_status,
            admin_reviewed_by_name=reviewer_name,
            admin_reviewed_at=c.admin_reviewed_at,
            admin_review_notes=c.admin_review_notes,
        )

    def get_effective_qc_standard(self, db: Session, material_type: str | None) -> InwardQCStandard:
        mat = (material_type or "DEFAULT").strip()
        std = (
            db.query(InwardQCStandard)
            .filter(
                func.lower(InwardQCStandard.material_type) == mat.lower(),
                InwardQCStandard.is_active.is_(True),
                InwardQCStandard.is_deleted.is_(False),
            )
            .first()
        )
        if not std:
            std = (
                db.query(InwardQCStandard)
                .filter(
                    func.lower(InwardQCStandard.material_type) == "default",
                    InwardQCStandard.is_active.is_(True),
                    InwardQCStandard.is_deleted.is_(False),
                )
                .first()
            )
        if not std:
            std = InwardQCStandard(
                material_type="DEFAULT",
                max_moisture_percent=Decimal("17.00"),
                min_product_ratio_percent=Decimal("65.00"),
                max_bata_kg=Decimal("500.00"),
                is_active=True,
            )
            db.add(std)
            db.commit()
            db.refresh(std)
        return std

    def _evaluate_qc_flags(
        self,
        db: Session,
        material_type: str | None,
        moisture: Decimal,
        ratio: Decimal,
        bata: Decimal,
        decision: str,
    ) -> tuple[bool, str | None]:
        std = self.get_effective_qc_standard(db, material_type)
        reasons: list[str] = []
        if decision != "APPROVED":
            reasons.append(f"QC Decision: {decision}")
        if Decimal(moisture) > Decimal(std.max_moisture_percent):
            reasons.append(f"Moisture {moisture}% exceeds limit {std.max_moisture_percent}%")
        if Decimal(ratio) < Decimal(std.min_product_ratio_percent):
            reasons.append(f"Ratio {ratio}% below min {std.min_product_ratio_percent}%")
        if Decimal(bata) > Decimal(std.max_bata_kg):
            reasons.append(f"Bata {bata}kg exceeds limit {std.max_bata_kg}kg")
        return (len(reasons) > 0, "; ".join(reasons) if reasons else None)

    def _log_qc_audit(
        self,
        db: Session,
        qc: InwardQualityCheck,
        user_id: int,
        action: str,
        field_name: str,
        old_val: object,
        new_val: object,
        reason: str,
    ) -> None:
        db.add(
            InwardQCAuditLog(
                qc_id=qc.id,
                inward_id=qc.inward_id,
                modified_by_id=user_id,
                action=action,
                field_name=field_name,
                old_value=str(old_val),
                new_value=str(new_val),
                reason=reason,
            )
        )

    def _ensure_qc_editable(self, db: Session, inward_id: int) -> None:
        finalized = (
            db.query(InwardInvoice)
            .filter(
                InwardInvoice.inward_id == inward_id,
                InwardInvoice.status == "FINALIZED",
                InwardInvoice.is_deleted.is_(False),
            )
            .first()
        )
        if finalized:
            raise ValueError(
                f"Cannot modify QC because settlement invoice '{finalized.invoice_number}' is already FINALIZED. Use Admin override instead."
            )

    def _sync_material_invoice_if_exists(self, db: Session, entry: GateInwardEntry) -> None:
        mat_inv = (
            db.query(InwardInvoice)
            .filter(
                InwardInvoice.inward_id == entry.id,
                InwardInvoice.invoice_type.in_(["MATERIAL_COST", "VENDOR_PAYABLE"]),
                InwardInvoice.is_deleted.is_(False),
            )
            .first()
        )
        if mat_inv:
            self._recalculate_material_invoice(db, entry, mat_inv)

    def record_quality_check(
        self, db: Session, token: str, stage: str, data: QualityCheckCreate, user_id: int
    ) -> InwardQualityCheck:
        entry = self.get_inward_entry(db, token)

        existing = (
            db.query(InwardQualityCheck)
            .filter(
                InwardQualityCheck.inward_id == entry.id,
                InwardQualityCheck.qc_stage == stage,
                InwardQualityCheck.is_deleted.is_(False),
            )
            .first()
        )
        is_flagged, flag_reason = self._evaluate_qc_flags(
            db, entry.material_type, data.moisture_percent, data.product_ratio_percent, data.bata_kg, "APPROVED"
        )
        review_status = "PENDING_ADMIN_REVIEW" if is_flagged else None

        if existing:
            existing.moisture_percent = data.moisture_percent
            existing.product_ratio_percent = data.product_ratio_percent
            existing.bata_kg = data.bata_kg
            existing.remarks = data.remarks
            existing.inspector_id = user_id
            existing.is_flagged = is_flagged
            existing.flag_reason = flag_reason
            existing.admin_review_status = review_status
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
                decision="APPROVED",
                is_flagged=is_flagged,
                flag_reason=flag_reason,
                admin_review_status=review_status,
            )
            db.add(qc_rec)
            db.commit()
            db.refresh(qc_rec)

        if stage == "INITIAL_QC":
            entry.status = "TIER1_QC_DONE"
        elif stage == "FINAL_QC":
            entry.status = "TIER2_QC_DONE"
            self._sync_material_invoice_if_exists(db, entry)

        db.commit()
        if qc_rec.is_flagged:
            notification_service.notify_roles_safe(
                db,
                roles=["admin", "owner", "supervisor"],
                title="QC Flagged Alert",
                body=f"{entry.vehicle_number} ({entry.gate_token}) flagged during {stage}: {qc_rec.flag_reason or 'Quality threshold'}",
                notification_type="QC_FLAGGED",
                data={"gate_token": entry.gate_token, "qc_id": qc_rec.id, "inward_id": entry.id},
            )
        return qc_rec

    def get_quality_summary(self, db: Session, token: str) -> QualityCheckSummaryOut:
        entry = self.get_inward_entry(db, token)
        checks = (
            db.query(InwardQualityCheck)
            .filter(
                InwardQualityCheck.inward_id == entry.id,
                InwardQualityCheck.is_deleted.is_(False),
            )
            .all()
        )

        initial_qc = next((c for c in checks if c.qc_stage == "INITIAL_QC"), None)
        final_qc = next((c for c in checks if c.qc_stage == "FINAL_QC"), None)

        avg_moisture = None
        avg_ratio = None
        if initial_qc and final_qc:
            avg_moisture = (initial_qc.moisture_percent + final_qc.moisture_percent) / Decimal("2.00")
            avg_ratio = (initial_qc.product_ratio_percent + final_qc.product_ratio_percent) / Decimal("2.00")

        total_bata = sum((c.bata_kg for c in checks), Decimal("0.00"))

        return QualityCheckSummaryOut(
            token=entry.gate_token,
            vehicle_number=entry.vehicle_number,
            initial_qc=self.format_qc_out(initial_qc) if initial_qc else None,
            final_qc=self.format_qc_out(final_qc) if final_qc else None,
            display_avg_moisture=avg_moisture,
            display_avg_ratio=avg_ratio,
            total_bata_kg=total_bata,
        )

    def attach_qc_photo(
        self, db: Session, token: str, qc_stage: str, photo_file: UploadFile, user_id: int
    ) -> InwardQualityCheck:
        entry = self.get_inward_entry(db, token)
        qc_rec = (
            db.query(InwardQualityCheck)
            .filter(
                InwardQualityCheck.inward_id == entry.id,
                InwardQualityCheck.qc_stage == qc_stage,
                InwardQualityCheck.is_deleted.is_(False),
            )
            .first()
        )
        if not qc_rec:
            raise LookupError(f"No '{qc_stage}' record found for '{token}'. Submit the QC check first.")

        photo_url = upload_image_to_cloudinary(photo_file, folder="kognos_crm/qc_samples")
        old_url = qc_rec.sample_photo_url
        qc_rec.sample_photo_url = photo_url
        self._log_qc_audit(db, qc_rec, user_id, "EDIT", "sample_photo_url", old_url, photo_url, "Uploaded QC sample photo")
        db.commit()
        db.refresh(qc_rec)
        return qc_rec

    def update_quality_check(
        self, db: Session, token: str, qc_id: int, data: QualityCheckUpdate, user_id: int
    ) -> InwardQualityCheck:
        entry = self.get_inward_entry(db, token)
        qc_rec = (
            db.query(InwardQualityCheck)
            .filter(
                InwardQualityCheck.id == qc_id,
                InwardQualityCheck.inward_id == entry.id,
                InwardQualityCheck.is_deleted.is_(False),
            )
            .first()
        )
        if not qc_rec:
            raise LookupError(f"Quality check #{qc_id} not found for inward '{token}'.")

        self._ensure_qc_editable(db, entry.id)

        for field in ("moisture_percent", "product_ratio_percent", "bata_kg", "remarks"):
            new_val = getattr(data, field)
            if new_val is not None:
                old_val = getattr(qc_rec, field)
                if old_val != new_val:
                    self._log_qc_audit(db, qc_rec, user_id, "EDIT", field, old_val, new_val, data.reason)
                    setattr(qc_rec, field, new_val)

        is_flagged, flag_reason = self._evaluate_qc_flags(
            db,
            entry.material_type,
            qc_rec.moisture_percent,
            qc_rec.product_ratio_percent,
            qc_rec.bata_kg,
            qc_rec.decision,
        )
        qc_rec.is_flagged = is_flagged
        qc_rec.flag_reason = flag_reason
        if is_flagged and not qc_rec.admin_review_status:
            qc_rec.admin_review_status = "PENDING_ADMIN_REVIEW"

        self._sync_material_invoice_if_exists(db, entry)
        db.commit()
        db.refresh(qc_rec)
        return qc_rec

    def delete_quality_check(
        self, db: Session, token: str, qc_id: int, user_id: int, reason: str = "Deleted by checker"
    ) -> dict:
        entry = self.get_inward_entry(db, token)
        qc_rec = (
            db.query(InwardQualityCheck)
            .filter(
                InwardQualityCheck.id == qc_id,
                InwardQualityCheck.inward_id == entry.id,
                InwardQualityCheck.is_deleted.is_(False),
            )
            .first()
        )
        if not qc_rec:
            raise LookupError(f"Quality check #{qc_id} not found for inward '{token}'.")

        self._ensure_qc_editable(db, entry.id)
        qc_rec.is_deleted = True
        self._log_qc_audit(db, qc_rec, user_id, "DELETE", "is_deleted", False, True, reason)

        remaining = (
            db.query(InwardQualityCheck)
            .filter(
                InwardQualityCheck.inward_id == entry.id,
                InwardQualityCheck.is_deleted.is_(False),
                InwardQualityCheck.id != qc_id,
            )
            .all()
        )
        stages = {r.qc_stage for r in remaining}
        if "FINAL_QC" in stages:
            entry.status = "TIER2_QC_DONE"
        elif "INITIAL_QC" in stages:
            entry.status = "TIER1_QC_DONE"
        elif entry.status in ("TIER1_QC_DONE", "TIER2_QC_DONE", "QC_ON_HOLD", "QC_REJECTED"):
            entry.status = "SUPERVISOR_UPDATED" if entry.mandi_name else "GATE_ENTRY_COMPLETED"

        self._sync_material_invoice_if_exists(db, entry)
        db.commit()
        return {
            "status": "success",
            "detail": f"Quality check #{qc_id} ({qc_rec.qc_stage}) deleted for '{entry.gate_token}'.",
            "qc_id": qc_id,
            "gate_token": entry.gate_token,
            "entry_status": entry.status,
        }

    def record_qc_decision(
        self, db: Session, token: str, data: QCDecisionRequest, user_id: int
    ) -> InwardQualityCheck:
        entry = self.get_inward_entry(db, token)
        qc_rec = (
            db.query(InwardQualityCheck)
            .filter(
                InwardQualityCheck.inward_id == entry.id,
                InwardQualityCheck.qc_stage == data.qc_stage,
                InwardQualityCheck.is_deleted.is_(False),
            )
            .first()
        )
        if not qc_rec:
            raise LookupError(f"No '{data.qc_stage}' record found for '{token}'. Submit the QC check first.")

        old_decision = qc_rec.decision
        qc_rec.decision = data.decision
        is_flagged, flag_reason = self._evaluate_qc_flags(
            db,
            entry.material_type,
            qc_rec.moisture_percent,
            qc_rec.product_ratio_percent,
            qc_rec.bata_kg,
            data.decision,
        )
        qc_rec.is_flagged = is_flagged
        qc_rec.flag_reason = flag_reason or data.reason
        if data.decision != "APPROVED":
            qc_rec.admin_review_status = "PENDING_ADMIN_REVIEW"
            entry.status = "QC_ON_HOLD" if data.decision == "ON_HOLD" else "QC_REJECTED"
        else:
            entry.status = "TIER2_QC_DONE" if data.qc_stage == "FINAL_QC" else "TIER1_QC_DONE"

        self._log_qc_audit(db, qc_rec, user_id, "DECISION", "decision", old_decision, data.decision, data.reason)
        db.commit()
        db.refresh(qc_rec)
        if data.decision != "APPROVED":
            notification_service.notify_roles_safe(
                db,
                roles=["supervisor", "gate_guard", "admin", "owner"],
                title=f"QC Decision: {data.decision}",
                body=f"{entry.vehicle_number} ({entry.gate_token}) marked {data.decision}.",
                notification_type="QC_DECISION",
                data={"gate_token": entry.gate_token, "decision": data.decision, "inward_id": entry.id},
            )
        return qc_rec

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

        # Resolve godown_id if provided or matching godown code/name
        resolved_godown_id = data.godown_id
        if resolved_godown_id is None and data.godown_number:
            from app.godown.models import Godown
            g_match = db.query(Godown).filter(
                (Godown.code.ilike(data.godown_number.strip())) | (Godown.name.ilike(data.godown_number.strip())),
                Godown.is_deleted.is_(False),
            ).first()
            if g_match:
                resolved_godown_id = g_match.id

        if unloading:
            unloading.high_let_bags = data.high_let_bags
            unloading.low_let_bags = data.low_let_bags
            unloading.total_bags = total_bags
            unloading.godown_id = resolved_godown_id
            unloading.godown_number = data.godown_number
            unloading.supervisor_id = user_id
            unloading.supervisor_notes = data.supervisor_notes
        else:
            unloading = InwardGodownUnloading(
                inward_id=entry.id,
                high_let_bags=data.high_let_bags,
                low_let_bags=data.low_let_bags,
                total_bags=total_bags,
                godown_id=resolved_godown_id,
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
        notification_service.notify_roles_safe(
            db,
            roles=["weighbridge"],
            title="Godown Unloading Completed",
            body=f"{entry.vehicle_number} ({entry.gate_token}) unloaded into {unloading.godown_number}. Ready for Tare Weight.",
            notification_type="GODOWN_UNLOADED",
            data={"gate_token": entry.gate_token, "godown_number": unloading.godown_number, "inward_id": entry.id},
        )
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
        notification_service.notify_roles_safe(
            db,
            roles=["supervisor", "accounts"],
            title="Tare Weighment & Draft Invoice Ready",
            body=f"{entry.vehicle_number} ({entry.gate_token}) tare recorded. Ready for rate entry & settlement.",
            notification_type="TARE_WEIGHED",
            data={"gate_token": entry.gate_token, "invoice_id": inv2.id, "inward_id": entry.id},
        )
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

        # Rate (no hardcoded fallback; Supervisor or Accounts sets rate_per_kg)
        rate_per_kg = entry.unit_price if entry.unit_price and entry.unit_price > 0 else (
            inv.rate_per_kg if inv.rate_per_kg and inv.rate_per_kg > 0 else None
        )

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

        total_payable = (net_weight * rate_per_kg).quantize(Decimal("0.01")) if rate_per_kg is not None else Decimal("0.00")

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
        from sqlalchemy.orm import object_session
        from app.accounts.models import PurchaseBill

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
        bill_id = None
        pay_status = None
        paid_amt = None
        pend_amt = None
        sess = object_session(inv)
        if sess is not None and inv.invoice_type in ("MATERIAL", "MATERIAL_COST", "VENDOR_PAYABLE"):
            bill = (
                sess.query(PurchaseBill)
                .filter(
                    PurchaseBill.inward_invoice_id == inv.id,
                    PurchaseBill.status != "CANCELLED",
                    PurchaseBill.is_deleted.is_(False),
                )
                .first()
            )
            if bill:
                bill_id = bill.id
                pay_status = bill.status
                paid_amt = bill.paid_amount
                pend_amt = (bill.total_amount - bill.paid_amount).quantize(Decimal("0.01"))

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
            purchase_bill_id=bill_id,
            payment_status=pay_status,
            paid_amount=paid_amt,
            pending_amount=pend_amt,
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
        self,
        db: Session,
        invoice_id: int,
        data: InvoiceManualOverrideRequest,
        user_id: int,
        user_role: str = "accounts",
    ) -> InwardInvoice:
        inv = db.query(InwardInvoice).filter(InwardInvoice.id == invoice_id).first()
        if not inv:
            raise LookupError(f"Invoice #{invoice_id} not found.")
        if inv.status == "FINALIZED" and user_role not in ("accounts", "admin", "owner"):
            raise ValueError("Invoice is already finalized; only Accounts, Admin, or Owner can modify it.")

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

        # Recalculate net_weight_kg if bata changed without explicit net_weight override
        if inv.invoice_type in ("MATERIAL", "MATERIAL_COST", "VENDOR_PAYABLE"):
            if data.override_bata_kg is not None and data.override_net_weight_kg is None:
                gross_wt = inv.gross_weight_kg or Decimal("0.00")
                tare_wt = inv.tare_weight_kg or Decimal("0.00")
                bata_wt = inv.bata_deduction_kg or Decimal("0.00")
                inv.net_weight_kg = max(Decimal("0.00"), (gross_wt - tare_wt - bata_wt).quantize(Decimal("0.01")))
                changes_made = True
            if data.override_total_amount is None and (data.override_rate_per_kg is not None or data.override_net_weight_kg is not None or data.override_bata_kg is not None):
                if inv.net_weight_kg is not None and inv.rate_per_kg is not None:
                    calc_total = (inv.net_weight_kg * inv.rate_per_kg).quantize(Decimal("0.01"))
                    inv.subtotal_amount = calc_total
                    inv.total_amount = calc_total

        if changes_made:
            inv.is_overridden = True
            inv.status = "OVERRIDDEN_BY_SUPERVISOR" if user_role == "supervisor" else "OVERRIDDEN_BY_ACCOUNTS"
            inv.override_reason = data.adjustment_reason
            db.commit()
            db.refresh(inv)

        return inv

    def finalize_inward_settlement(self, db: Session, token: str, data: InwardFinalizeRequest, user_id: int) -> dict:
        from app.accounts.models import PartyAccount, PurchaseBill
        from app.accounts.service import accounts_finance_service

        entry = self.get_inward_entry(db, token)
        invoices = db.query(InwardInvoice).filter(InwardInvoice.inward_id == entry.id).all()

        is_Date = entry.procurement_channel != "Government Tender"
        for inv in invoices:
            if is_private and inv.invoice_type in ("MATERIAL", "MATERIAL_COST", "VENDOR_PAYABLE") and (
                inv.rate_per_kg is None or inv.rate_per_kg <= Decimal("0.00")
            ):
                raise ValueError("Rate per kg must be set by Supervisor or Accounts before finalizing settlement.")

        now = datetime.now(timezone.utc)
        created_bills: list[dict] = []
        created_lots: list[dict] = []

        for inv in invoices:
            inv.status = "FINALIZED"
            inv.finalized_by_id = user_id
            inv.finalized_at = now
            if data.approval_notes:
                inv.notes = f"{inv.notes or ''}\n[Approved by user {user_id}]: {data.approval_notes}".strip()

            # Auto-create Farmer PurchaseBill ONLY for Private channel (not Government Tender)
            if is_private and inv.invoice_type in ("MATERIAL", "MATERIAL_COST", "VENDOR_PAYABLE") and inv.total_amount > Decimal("0.00"):
                existing_bill = (
                    db.query(PurchaseBill)
                    .filter(
                        PurchaseBill.inward_invoice_id == inv.id,
                        PurchaseBill.status != "CANCELLED",
                        PurchaseBill.is_deleted.is_(False),
                    )
                    .first()
                )
                if not existing_bill:
                    farmer_id = getattr(entry, "farmer_party_id", None)
                    if not farmer_id:
                        payee = (inv.payee_name or entry.source_name or "Walk-in Farmer").strip()
                        party = (
                            db.query(PartyAccount)
                            .filter(
                                PartyAccount.name.ilike(payee),
                                PartyAccount.party_type == "FARMER",
                                PartyAccount.is_deleted.is_(False),
                            )
                            .first()
                        )
                        if not party:
                            party = PartyAccount(
                                name=payee,
                                party_type="FARMER",
                                address=entry.source_location or None,
                                created_by=user_id,
                                updated_by=user_id,
                            )
                            db.add(party)
                            db.flush()
                        farmer_id = party.id
                        entry.farmer_party_id = farmer_id

                    bill = accounts_finance_service.create_purchase_bill(
                        db,
                        {
                            "bill_date": now.date(),
                            "bill_category": "FARMER",
                            "party_id": farmer_id,
                            "inward_invoice_id": inv.id,
                            "notes": f"Auto-created from inward settlement {entry.gate_token}",
                        },
                        user_id,
                    )
                    created_bills.append({"bill_id": bill.id, "bill_number": bill.bill_number, "party_id": farmer_id})

            # Auto-create PaddyLot in Godown for BOTH Private and Government Tender channels
            if inv.invoice_type in ("MATERIAL", "MATERIAL_COST", "VENDOR_PAYABLE"):
                from app.godown.models import Godown, PaddyLot
                from app.godown.service import godown_service

                existing_lot = (
                    db.query(PaddyLot)
                    .filter(PaddyLot.inward_invoice_id == inv.id, PaddyLot.is_deleted.is_(False))
                    .first()
                )
                if not existing_lot and inv.net_weight_kg and inv.net_weight_kg > Decimal("0.00"):
                    unloading = db.query(InwardGodownUnloading).filter(InwardGodownUnloading.inward_id == entry.id).first()
                    target_godown_id = unloading.godown_id if unloading else None
                    if not target_godown_id:
                        g_fallback = (
                            db.query(Godown)
                            .filter(Godown.godown_type == "RAW_PADDY", Godown.is_deleted.is_(False))
                            .order_by(Godown.id.asc())
                            .first()   
                        )
                        if g_fallback:
                            target_godown_id = g_fallback.id
                    if target_godown_id:
                        lot = godown_service.create_paddy_lot(
                            db,
                            {
                                "godown_id": target_godown_id,
                                "inward_id": entry.id,
                                "inward_invoice_id": inv.id,
                                "variety": entry.material_type or "Paddy",
                                "initial_bags": unloading.total_bags if unloading else 0,
                                "received_date": now.date(),
                                "notes": f"Auto-stocked from {entry.gate_token}",
                            },
                            user_id,
                            commit=False,
                        )
                        created_lots.append({"lot_id": lot.id, "lot_number": lot.lot_number, "godown_id": lot.godown_id})

        entry.status = "INWARD_COMPLETED"
        db.commit()
        fin_roles = ["godown_incharge"]
        if is_private:
            fin_roles.append("accounts")
        notification_service.notify_roles_safe(
            db,
            roles=fin_roles,
            title="Inward Settlement Finalized",
            body=f"{entry.vehicle_number} ({entry.gate_token}) finalized and stocked into Godown.",
            notification_type="SETTLEMENT_FINALIZED",
            data={"gate_token": entry.gate_token, "lots_created": len(created_lots), "bills_created": len(created_bills)},
        )
        return {
            "status": "success",
            "message": "Inward settlement finalized successfully.",
            "token": entry.gate_token,
            "vehicle_number": entry.vehicle_number,
            "finalized_at": now.isoformat(),
            "invoices_finalized": len(invoices),
            "purchase_bills_created": created_bills,
            "paddy_lots_created": created_lots,
        }

    # =========================================================================
    # 7. Vehicle Master & Farmer Purchase History
    # =========================================================================

    def create_vehicle(self, db: Session, data: dict, user_id: int):
        from app.staff.gate_guard.models import Vehicle

        vnum = data["vehicle_number"].strip().upper()
        if db.query(Vehicle).filter(Vehicle.vehicle_number == vnum, Vehicle.is_deleted.is_(False)).first():
            raise ValueError(f"Vehicle '{vnum}' already exists.")
        v = Vehicle(
            vehicle_number=vnum,
            vehicle_type=data.get("vehicle_type", "Truck"),
            transporter_name=data.get("transporter_name"),
            default_driver_name=data.get("default_driver_name"),
            default_driver_mobile=data.get("default_driver_mobile"),
            capacity_kg=data.get("capacity_kg"),
            created_by=user_id,
            updated_by=user_id,
        )
        db.add(v)
        db.commit()
        db.refresh(v)
        return v

    def list_vehicles(self, db: Session, search: str | None = None):
        from app.staff.gate_guard.models import Vehicle

        q = db.query(Vehicle).filter(Vehicle.is_deleted.is_(False))
        if search:
            q = q.filter(Vehicle.vehicle_number.ilike(f"%{search.strip()}%"))
        return q.order_by(Vehicle.vehicle_number.asc()).all()

    def get_farmer_purchase_history(self, db: Session, party_id: int) -> dict:
        from app.accounts.models import PartyAccount, PurchaseBill

        party = db.query(PartyAccount).filter(PartyAccount.id == party_id, PartyAccount.is_deleted.is_(False)).first()
        if not party:
            raise LookupError("Farmer party not found.")

        entries = (
            db.query(GateInwardEntry)
            .filter(GateInwardEntry.farmer_party_id == party_id, GateInwardEntry.is_deleted.is_(False))
            .order_by(GateInwardEntry.arrival_date_time.desc())
            .all()
        )
        total_kg = Decimal("0.00")
        total_billed = Decimal("0.00")
        total_paid = Decimal("0.00")
        deliveries = []
        for e in entries:
            inv = (
                db.query(InwardInvoice)
                .filter(InwardInvoice.inward_id == e.id, InwardInvoice.invoice_type.in_(["MATERIAL", "MATERIAL_COST", "VENDOR_PAYABLE"]))
                .first()
            )
            bill = None
            if inv:
                bill = (
                    db.query(PurchaseBill)
                    .filter(PurchaseBill.inward_invoice_id == inv.id, PurchaseBill.status != "CANCELLED", PurchaseBill.is_deleted.is_(False))
                    .first()
                )
            net_kg = inv.net_weight_kg if inv and inv.net_weight_kg else Decimal("0.00")
            amt = inv.total_amount if inv else Decimal("0.00")
            paid = bill.paid_amount if bill else Decimal("0.00")
            pend = (bill.total_amount - bill.paid_amount).quantize(Decimal("0.01")) if bill else amt
            pstat = bill.status if bill else "NOT_BILLED"
            total_kg += net_kg
            total_billed += amt
            total_paid += paid
            deliveries.append(
                {
                    "inward_id": e.id,
                    "gate_token": e.gate_token,
                    "arrival_date_time": e.arrival_date_time,
                    "vehicle_number": e.vehicle_number,
                    "procurement_channel": e.procurement_channel,
                    "net_weight_kg": inv.net_weight_kg if inv else None,
                    "rate_per_kg": inv.rate_per_kg if inv else None,
                    "total_amount": amt,
                    "paid_amount": paid,
                    "pending_amount": pend,
                    "payment_status": pstat,
                }
            )
        return {
            "party_id": party.id,
            "farmer_name": party.name,
            "phone": party.phone,
            "total_deliveries": len(deliveries),
            "total_paddy_kg": total_kg.quantize(Decimal("0.01")),
            "total_billed_amount": total_billed.quantize(Decimal("0.01")),
            "total_paid_amount": total_paid.quantize(Decimal("0.01")),
            "total_pending_amount": (total_billed - total_paid).quantize(Decimal("0.01")),
            "deliveries": deliveries,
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

    # =========================================================================
    # 7. Checker Dashboard, Queue, History & Admin QC Controls
    # =========================================================================

    def _date_range_utc(self, target_date: date | None) -> tuple[date, datetime, datetime]:
        resolved = target_date or datetime.now(timezone.utc).date()
        start_dt = datetime.combine(resolved, time.min, tzinfo=timezone.utc)
        end_dt = datetime.combine(resolved, time.max, tzinfo=timezone.utc)
        return resolved, start_dt, end_dt

    def get_checker_dashboard(
        self, db: Session, current_user: User, target_date: date | None = None
    ) -> CheckerDashboardOut:
        resolved_date, day_start, day_end = self._date_range_utc(target_date)
        active_qc = db.query(InwardQualityCheck).filter(InwardQualityCheck.is_deleted.is_(False))

        total_qc = active_qc.count()
        today_qc_rows = active_qc.filter(
            InwardQualityCheck.inspected_at >= day_start,
            InwardQualityCheck.inspected_at <= day_end,
        ).all()
        today_qc = len(today_qc_rows)
        initial_qc_count = active_qc.filter(InwardQualityCheck.qc_stage == "INITIAL_QC").count()
        final_qc_count = active_qc.filter(InwardQualityCheck.qc_stage == "FINAL_QC").count()
        my_total = active_qc.filter(InwardQualityCheck.inspector_id == current_user.id).count()
        my_today = sum(1 for r in today_qc_rows if r.inspector_id == current_user.id)

        flagged_count = active_qc.filter(InwardQualityCheck.is_flagged.is_(True)).count()
        on_hold_count = active_qc.filter(InwardQualityCheck.decision == "ON_HOLD").count()
        rejected_count = active_qc.filter(InwardQualityCheck.decision == "REJECTED").count()

        # Pending queues across active inward entries
        active_entries = (
            db.query(GateInwardEntry)
            .filter(
                GateInwardEntry.is_deleted.is_(False),
                GateInwardEntry.status.notin_(["CANCELLED", "QC_REJECTED"]),
            )
            .all()
        )
        initial_done_ids = {
            r[0]
            for r in db.query(InwardQualityCheck.inward_id)
            .filter(InwardQualityCheck.qc_stage == "INITIAL_QC", InwardQualityCheck.is_deleted.is_(False))
            .all()
        }
        final_done_ids = {
            r[0]
            for r in db.query(InwardQualityCheck.inward_id)
            .filter(InwardQualityCheck.qc_stage == "FINAL_QC", InwardQualityCheck.is_deleted.is_(False))
            .all()
        }
        unloaded_ids = {
            r[0]
            for r in db.query(InwardGodownUnloading.inward_id)
            .filter(InwardGodownUnloading.is_deleted.is_(False))
            .all()
        }

        pending_initial = sum(
            1
            for e in active_entries
            if e.id not in initial_done_ids
            and e.status in ("GATE_ENTRY_COMPLETED", "SUPERVISOR_UPDATED", "REGISTERED")
        )
        pending_final = sum(
            1
            for e in active_entries
            if e.id in unloaded_ids and e.id not in final_done_ids
        )

        if today_qc > 0:
            avg_m = round(sum((r.moisture_percent for r in today_qc_rows), Decimal("0.00")) / Decimal(today_qc), 2)
            avg_r = round(sum((r.product_ratio_percent for r in today_qc_rows), Decimal("0.00")) / Decimal(today_qc), 2)
            tot_bata = round(sum((r.bata_kg for r in today_qc_rows), Decimal("0.00")), 2)
        else:
            avg_m = Decimal("0.00")
            avg_r = Decimal("0.00")
            tot_bata = Decimal("0.00")

        return CheckerDashboardOut(
            target_date=resolved_date,
            checker_id=current_user.id,
            checker_name=current_user.full_name,
            role=current_user.role.name if current_user.role else "checker",
            total_qc_checks=total_qc,
            today_qc_checks=today_qc,
            initial_qc_count=initial_qc_count,
            final_qc_count=final_qc_count,
            my_total_qc_checks=my_total,
            my_today_qc_checks=my_today,
            pending_initial_qc_count=pending_initial,
            pending_final_qc_count=pending_final,
            flagged_qc_count=flagged_count,
            on_hold_count=on_hold_count,
            rejected_count=rejected_count,
            today_avg_moisture=avg_m,
            today_avg_ratio=avg_r,
            today_total_bata_kg=tot_bata,
        )

    def list_checker_queue(
        self,
        db: Session,
        stage: str | None = None,
        search: str | None = None,
        skip: int = 0,
        limit: int = 50,
    ) -> CheckerQueueListResponse:
        query = db.query(GateInwardEntry).filter(
            GateInwardEntry.is_deleted.is_(False),
            GateInwardEntry.status != "CANCELLED",
            GateInwardEntry.procurement_channel != "Government Tender",
        )
        if search and search.strip():
            term = f"%{search.strip()}%"
            query = query.filter(
                or_(
                    GateInwardEntry.gate_token.ilike(term),
                    GateInwardEntry.vehicle_number.ilike(term),
                    GateInwardEntry.driver_name.ilike(term),
                    GateInwardEntry.mandi_name.ilike(term),
                )
            )

        entries = query.order_by(desc(GateInwardEntry.id)).all()
        all_qcs = db.query(InwardQualityCheck).filter(InwardQualityCheck.is_deleted.is_(False)).all()
        qc_by_inward: dict[int, list[InwardQualityCheck]] = {}
        for q in all_qcs:
            qc_by_inward.setdefault(q.inward_id, []).append(q)
        unloaded_ids = {
            r[0]
            for r in db.query(InwardGodownUnloading.inward_id)
            .filter(InwardGodownUnloading.is_deleted.is_(False))
            .all()
        }

        filtered: list[CheckerQueueItemOut] = []
        stage_norm = (stage or "").strip().upper()
        for e in entries:
            qcs = qc_by_inward.get(e.id, [])
            has_init = any(q.qc_stage == "INITIAL_QC" for q in qcs)
            has_final = any(q.qc_stage == "FINAL_QC" for q in qcs)
            is_flagged = any(q.is_flagged for q in qcs)
            latest_decision = qcs[-1].decision if qcs else None

            if not has_init and e.status not in ("QC_ON_HOLD", "QC_REJECTED"):
                needed = "INITIAL_QC"
            elif e.id in unloaded_ids and not has_final and e.status not in ("QC_ON_HOLD", "QC_REJECTED"):
                needed = "FINAL_QC"
            elif has_init and has_final:
                needed = "COMPLETED"
            else:
                needed = "AWAITING_UNLOADING"

            if stage_norm == "INITIAL_PENDING" and needed != "INITIAL_QC":
                continue
            if stage_norm == "FINAL_PENDING" and needed != "FINAL_QC":
                continue
            if stage_norm == "COMPLETED" and not (has_init or has_final):
                continue
            if stage_norm == "FLAGGED" and not is_flagged:
                continue

            filtered.append(
                CheckerQueueItemOut(
                    inward_id=e.id,
                    gate_token=e.gate_token,
                    vehicle_number=e.vehicle_number,
                    driver_name=e.driver_name,
                    material_type=e.material_type,
                    procurement_channel=e.procurement_channel,
                    mandi_name=e.mandi_name,
                    entry_status=e.status,
                    has_initial_qc=has_init,
                    has_final_qc=has_final,
                    qc_stage_needed=needed,
                    is_flagged=is_flagged,
                    latest_decision=latest_decision,
                    arrival_date_time=e.arrival_date_time,
                )
            )

        total = len(filtered)
        sliced = filtered[max(0, skip) : max(0, skip) + max(1, limit)]
        return CheckerQueueListResponse(total=total, items=sliced)

    def list_checker_history(
        self,
        db: Session,
        inspector_id: int | None = None,
        skip: int = 0,
        limit: int = 50,
    ) -> tuple[list[QualityCheckOut], int]:
        query = db.query(InwardQualityCheck).filter(InwardQualityCheck.is_deleted.is_(False))
        if inspector_id is not None:
            query = query.filter(InwardQualityCheck.inspector_id == inspector_id)
        total = query.count()
        rows = (
            query.order_by(desc(InwardQualityCheck.inspected_at))
            .offset(max(0, skip))
            .limit(max(1, limit))
            .all()
        )
        return [self.format_qc_out(r) for r in rows], total

    def list_qc_standards(self, db: Session) -> list[QCStandardOut]:
        self.get_effective_qc_standard(db, "DEFAULT")
        rows = (
            db.query(InwardQCStandard)
            .filter(InwardQCStandard.is_deleted.is_(False))
            .order_by(InwardQCStandard.material_type.asc())
            .all()
        )
        return [
            QCStandardOut(
                id=s.id,
                material_type=s.material_type,
                max_moisture_percent=s.max_moisture_percent,
                min_product_ratio_percent=s.min_product_ratio_percent,
                max_bata_kg=s.max_bata_kg,
                is_active=s.is_active,
                updated_at=s.updated_at,
                updated_by_name=s.updated_by.full_name if s.updated_by else None,
            )
            for s in rows
        ]

    def upsert_qc_standard(
        self, db: Session, data: QCStandardUpsertRequest, user_id: int
    ) -> QCStandardOut:
        mat = data.material_type.strip()
        std = (
            db.query(InwardQCStandard)
            .filter(
                func.lower(InwardQCStandard.material_type) == mat.lower(),
                InwardQCStandard.is_deleted.is_(False),
            )
            .first()
        )
        if std:
            std.material_type = mat
            std.max_moisture_percent = data.max_moisture_percent
            std.min_product_ratio_percent = data.min_product_ratio_percent
            std.max_bata_kg = data.max_bata_kg
            std.is_active = data.is_active
            std.updated_by_id = user_id
        else:
            std = InwardQCStandard(
                material_type=mat,
                max_moisture_percent=data.max_moisture_percent,
                min_product_ratio_percent=data.min_product_ratio_percent,
                max_bata_kg=data.max_bata_kg,
                is_active=data.is_active,
                updated_by_id=user_id,
            )
            db.add(std)
        db.commit()
        db.refresh(std)
        return QCStandardOut(
            id=std.id,
            material_type=std.material_type,
            max_moisture_percent=std.max_moisture_percent,
            min_product_ratio_percent=std.min_product_ratio_percent,
            max_bata_kg=std.max_bata_kg,
            is_active=std.is_active,
            updated_at=std.updated_at,
            updated_by_name=std.updated_by.full_name if std.updated_by else None,
        )

    def get_admin_qc_analytics(
        self, db: Session, target_date: date | None = None
    ) -> AdminQCAnalyticsOut:
        _, day_start, day_end = self._date_range_utc(target_date)
        rows = (
            db.query(InwardQualityCheck)
            .filter(InwardQualityCheck.is_deleted.is_(False))
            .all()
        )
        total = len(rows)
        today_count = sum(1 for r in rows if r.inspected_at and day_start <= r.inspected_at.replace(tzinfo=timezone.utc if r.inspected_at.tzinfo is None else r.inspected_at.tzinfo) <= day_end)
        flagged = sum(1 for r in rows if r.is_flagged)
        pending_review = sum(1 for r in rows if r.admin_review_status == "PENDING_ADMIN_REVIEW")
        on_hold = sum(1 for r in rows if r.decision == "ON_HOLD")
        rejected = sum(1 for r in rows if r.decision == "REJECTED")

        if total > 0:
            avg_m = round(sum((r.moisture_percent for r in rows), Decimal("0.00")) / Decimal(total), 2)
            avg_r = round(sum((r.product_ratio_percent for r in rows), Decimal("0.00")) / Decimal(total), 2)
            tot_b = round(sum((r.bata_kg for r in rows), Decimal("0.00")), 2)
        else:
            avg_m = avg_r = tot_b = Decimal("0.00")

        by_inspector: dict[int, list[InwardQualityCheck]] = {}
        by_mandi: dict[str, list[InwardQualityCheck]] = {}
        for r in rows:
            by_inspector.setdefault(r.inspector_id, []).append(r)
            mandi = (r.gate_inward_entry.mandi_name if r.gate_inward_entry and r.gate_inward_entry.mandi_name else "Unspecified / Private")
            by_mandi.setdefault(mandi, []).append(r)

        inspector_items = []
        for insp_id, grp in by_inspector.items():
            cnt = len(grp)
            name = grp[0].inspector.full_name if grp[0].inspector else f"User #{insp_id}"
            inspector_items.append(
                InspectorAnalyticsItem(
                    inspector_id=insp_id,
                    inspector_name=name,
                    total_checks=cnt,
                    avg_moisture_percent=round(sum((x.moisture_percent for x in grp), Decimal("0.00")) / Decimal(cnt), 2),
                    avg_ratio_percent=round(sum((x.product_ratio_percent for x in grp), Decimal("0.00")) / Decimal(cnt), 2),
                    total_bata_kg=round(sum((x.bata_kg for x in grp), Decimal("0.00")), 2),
                    flagged_count=sum(1 for x in grp if x.is_flagged),
                )
            )

        mandi_items = []
        for mandi_name, grp in by_mandi.items():
            cnt = len(grp)
            mandi_items.append(
                MandiQCAnalyticsItem(
                    mandi_name=mandi_name,
                    total_checks=cnt,
                    avg_moisture_percent=round(sum((x.moisture_percent for x in grp), Decimal("0.00")) / Decimal(cnt), 2),
                    avg_ratio_percent=round(sum((x.product_ratio_percent for x in grp), Decimal("0.00")) / Decimal(cnt), 2),
                    total_bata_kg=round(sum((x.bata_kg for x in grp), Decimal("0.00")), 2),
                    flagged_count=sum(1 for x in grp if x.is_flagged),
                )
            )

        return AdminQCAnalyticsOut(
            total_checks=total,
            today_checks=today_count,
            flagged_count=flagged,
            pending_admin_review_count=pending_review,
            on_hold_count=on_hold,
            rejected_count=rejected,
            overall_avg_moisture=avg_m,
            overall_avg_ratio=avg_r,
            overall_total_bata_kg=tot_b,
            inspector_breakdown=inspector_items,
            mandi_breakdown=mandi_items,
        )

    def list_flagged_qc_records(
        self,
        db: Session,
        review_status: str | None = None,
        skip: int = 0,
        limit: int = 50,
    ) -> tuple[list[QualityCheckOut], int]:
        query = db.query(InwardQualityCheck).filter(
            InwardQualityCheck.is_deleted.is_(False),
            or_(
                InwardQualityCheck.is_flagged.is_(True),
                InwardQualityCheck.decision != "APPROVED",
            ),
        )
        if review_status:
            query = query.filter(InwardQualityCheck.admin_review_status == review_status.strip().upper())
        total = query.count()
        rows = (
            query.order_by(desc(InwardQualityCheck.inspected_at))
            .offset(max(0, skip))
            .limit(max(1, limit))
            .all()
        )
        return [self.format_qc_out(r) for r in rows], total

    def admin_review_qc(
        self, db: Session, qc_id: int, data: AdminQCReviewRequest, admin_user_id: int
    ) -> InwardQualityCheck:
        qc_rec = (
            db.query(InwardQualityCheck)
            .filter(InwardQualityCheck.id == qc_id, InwardQualityCheck.is_deleted.is_(False))
            .first()
        )
        if not qc_rec:
            raise LookupError(f"Quality check #{qc_id} not found.")

        old_status = qc_rec.admin_review_status
        qc_rec.admin_review_status = data.action
        qc_rec.admin_reviewed_by_id = admin_user_id
        qc_rec.admin_reviewed_at = datetime.now(timezone.utc)
        qc_rec.admin_review_notes = data.notes

        entry = qc_rec.gate_inward_entry
        if data.action == "ADMIN_APPROVED":
            qc_rec.decision = "APPROVED"
            if entry and entry.status in ("QC_ON_HOLD", "QC_REJECTED"):
                entry.status = "TIER2_QC_DONE" if qc_rec.qc_stage == "FINAL_QC" else "TIER1_QC_DONE"
        elif data.action == "RECHECK_REQUESTED":
            qc_rec.decision = "ON_HOLD"
            if entry:
                entry.status = "QC_ON_HOLD"
        elif data.action == "REJECTED":
            qc_rec.decision = "REJECTED"
            if entry:
                entry.status = "QC_REJECTED"

        self._log_qc_audit(db, qc_rec, admin_user_id, "ADMIN_REVIEW", "admin_review_status", old_status, data.action, data.notes)
        db.commit()
        db.refresh(qc_rec)
        return qc_rec

    def admin_override_qc(
        self, db: Session, qc_id: int, data: AdminQCOverrideRequest, admin_user_id: int
    ) -> InwardQualityCheck:
        qc_rec = (
            db.query(InwardQualityCheck)
            .filter(InwardQualityCheck.id == qc_id, InwardQualityCheck.is_deleted.is_(False))
            .first()
        )
        if not qc_rec:
            raise LookupError(f"Quality check #{qc_id} not found.")

        for field in ("moisture_percent", "product_ratio_percent", "bata_kg", "decision", "remarks"):
            new_val = getattr(data, field)
            if new_val is not None:
                old_val = getattr(qc_rec, field)
                if old_val != new_val:
                    self._log_qc_audit(db, qc_rec, admin_user_id, "ADMIN_OVERRIDE", field, old_val, new_val, data.reason)
                    setattr(qc_rec, field, new_val)

        qc_rec.admin_review_status = "ADMIN_APPROVED" if qc_rec.decision == "APPROVED" else qc_rec.admin_review_status
        qc_rec.admin_reviewed_by_id = admin_user_id
        qc_rec.admin_reviewed_at = datetime.now(timezone.utc)
        qc_rec.admin_review_notes = data.reason

        entry = qc_rec.gate_inward_entry
        if entry:
            self._sync_material_invoice_if_exists(db, entry)

        db.commit()
        db.refresh(qc_rec)
        return qc_rec

    def list_qc_audit_logs(
        self, db: Session, qc_id: int | None = None, skip: int = 0, limit: int = 50
    ) -> list[QCAuditLogOut]:
        query = db.query(InwardQCAuditLog)
        if qc_id is not None:
            query = query.filter(InwardQCAuditLog.qc_id == qc_id)
        rows = (
            query.order_by(desc(InwardQCAuditLog.created_at))
            .offset(max(0, skip))
            .limit(max(1, limit))
            .all()
        )
        return [
            QCAuditLogOut(
                id=r.id,
                qc_id=r.qc_id,
                inward_id=r.inward_id,
                action=r.action,
                field_name=r.field_name,
                old_value=r.old_value,
                new_value=r.new_value,
                reason=r.reason,
                modified_by_name=r.modified_by.full_name if r.modified_by else None,
                created_at=r.created_at,
            )
            for r in rows
        ]


inward_service = InwardWorkflowService()
