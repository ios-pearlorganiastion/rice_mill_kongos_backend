from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from sqlalchemy import and_, func, or_
from sqlalchemy.orm import Session

from app.auth.models import User
from app.core.barcode import generate_barcode_base64
from app.godown.service import godown_service
from app.notifications.service import notification_service
from app.staff.base_service import StaffService
from app.staff.gate_guard.models import GateInwardEntry
from app.staff.gate_guard.service import GateInwardService
from app.staff.inward.models import InwardGodownUnloading
from app.staff.weighbridge.models import WeighbridgeProfile, WeighmentRecord
from app.staff.weighbridge.schemas import (
    GrossWeighmentCreate,
    PendingWeighmentQueueItem,
    SupervisorMandiUpdate,
    SupervisorMandiUpdateOut,
    TareWeighmentCreate,
    WeighbridgeDashboardOut,
    WeighbridgeGodownStockItem,
    WeighbridgeInwardRegisterCreate,
    WeighbridgeInwardRegisterOut,
    WeighbridgeInwardUpdate,
    WeighbridgeLookupOut,
    WeighbridgeSlipOut,
)

weighbridge_service = StaffService(
    role_name="weighbridge",
    profile_model=WeighbridgeProfile,
    username_prefix="wb",
    label="Weighbridge",
)


class WeighmentService:
    @staticmethod
    def generate_gross_slip_number(db: Session, target_date: datetime | None = None) -> str:
        current_dt = target_date or datetime.now(timezone.utc)
        date_str = current_dt.strftime("%Y%m%d")
        prefix = f"WB-GR-{date_str}-"

        latest_entry = (
            db.query(WeighmentRecord.gross_slip_number)
            .filter(WeighmentRecord.gross_slip_number.like(f"{prefix}%"))
            .order_by(WeighmentRecord.id.desc())
            .first()
        )

        next_seq = 1
        if latest_entry and latest_entry[0]:
            parts = latest_entry[0].split("-")
            if len(parts) == 4 and parts[3].isdigit():
                next_seq = int(parts[3]) + 1

        return f"{prefix}{next_seq:04d}"

    @staticmethod
    def generate_tare_slip_number(db: Session, target_date: datetime | None = None) -> str:
        current_dt = target_date or datetime.now(timezone.utc)
        date_str = current_dt.strftime("%Y%m%d")
        prefix = f"WB-TR-{date_str}-"

        latest_entry = (
            db.query(WeighmentRecord.tare_slip_number)
            .filter(WeighmentRecord.tare_slip_number.like(f"{prefix}%"))
            .order_by(WeighmentRecord.id.desc())
            .first()
        )

        next_seq = 1
        if latest_entry and latest_entry[0]:
            parts = latest_entry[0].split("-")
            if len(parts) == 4 and parts[3].isdigit():
                next_seq = int(parts[3]) + 1

        return f"{prefix}{next_seq:04d}"

    @staticmethod
    def convert_expected_to_kg(quantity: Decimal | None, unit: str | None) -> Decimal | None:
        if quantity is None:
            return None
        cleaned_unit = (unit or "").strip().lower()
        if cleaned_unit in ("quintals", "quintal", "qtl"):
            return Decimal(quantity) * Decimal(100)
        elif cleaned_unit in ("mt", "metric ton", "metric tons", "ton", "tons"):
            return Decimal(quantity) * Decimal(1000)
        elif cleaned_unit in ("kg", "kgs", "kilogram", "kilograms"):
            return Decimal(quantity)
        return None

    def find_inward_entry(self, db: Session, identifier: str) -> GateInwardEntry:
        clean_id = identifier.strip().upper().replace(" ", "")
        clean_no_hyphen = clean_id.replace("-", "")

        # 1. Try exact gate token match
        entry = (
            db.query(GateInwardEntry)
            .filter(
                GateInwardEntry.gate_token == clean_id,
                GateInwardEntry.is_deleted.is_(False),
            )
            .first()
        )
        if entry:
            return entry

        # 2. Try active vehicle number match (not completed/cancelled)
        entry = (
            db.query(GateInwardEntry)
            .filter(
                or_(
                    GateInwardEntry.vehicle_number == clean_id,
                    GateInwardEntry.vehicle_number == clean_no_hyphen,
                    func.replace(GateInwardEntry.vehicle_number, "-", "") == clean_no_hyphen,
                ),
                GateInwardEntry.status.notin_(["COMPLETED", "CANCELLED"]),
                GateInwardEntry.is_deleted.is_(False),
            )
            .order_by(GateInwardEntry.id.desc())
            .first()
        )
        if entry:
            return entry

        # 3. Try any vehicle number match (fallback for lookup / history / slip reprint)
        entry = (
            db.query(GateInwardEntry)
            .filter(
                or_(
                    GateInwardEntry.vehicle_number == clean_id,
                    GateInwardEntry.vehicle_number == clean_no_hyphen,
                    func.replace(GateInwardEntry.vehicle_number, "-", "") == clean_no_hyphen,
                ),
                GateInwardEntry.is_deleted.is_(False),
            )
            .order_by(GateInwardEntry.id.desc())
            .first()
        )
        if entry:
            return entry

        # 4. Try primary key ID if integer
        if clean_id.isdigit():
            entry = (
                db.query(GateInwardEntry)
                .filter(
                    GateInwardEntry.id == int(clean_id),
                    GateInwardEntry.is_deleted.is_(False),
                )
                .first()
            )
            if entry:
                return entry

        raise LookupError(f"Gate Inward entry not found for identifier '{identifier}'.")

    def lookup_for_weighment(self, db: Session, identifier: str) -> WeighbridgeLookupOut:
        entry = self.find_inward_entry(db, identifier)

        record = (
            db.query(WeighmentRecord)
            .filter(
                WeighmentRecord.inward_id == entry.id,
                WeighmentRecord.is_deleted.is_(False),
            )
            .first()
        )

        existing_gross = None
        existing_gross_slip = None
        if record:
            existing_gross = record.gross_weight
            existing_gross_slip = record.gross_slip_number

        return WeighbridgeLookupOut(
            inward_id=entry.id,
            gate_token=entry.gate_token,
            procurement_channel=getattr(entry, "procurement_channel", "Government Tender"),
            mandi_name=getattr(entry, "mandi_name", None),
            vehicle_number=entry.vehicle_number,
            driver_name=entry.driver_name,
            driver_mobile=entry.driver_mobile,
            material_type=entry.material_type,
            inward_status=entry.status,
            existing_gross_weight=existing_gross,
            existing_gross_slip_number=existing_gross_slip,
            arrival_date_time=entry.arrival_date_time,
        )

    def record_gross_weighment(
        self, db: Session, data: GrossWeighmentCreate, user_id: int
    ) -> WeighmentRecord:
        identifier = (data.vehicle_number or data.gate_token or "").strip()
        if not identifier:
            raise ValueError("Either 'gate_token' or 'vehicle_number' must be provided.")
        entry = self.find_inward_entry(db, identifier)

        if entry.status != "REGISTERED":
            raise ValueError(
                f"Cannot record Gross Weighment: Gate Inward '{entry.gate_token}' is in status '{entry.status}'. Gross weighment can only be recorded when status is 'REGISTERED'."
            )

        existing_record = (
            db.query(WeighmentRecord)
            .filter(
                WeighmentRecord.inward_id == entry.id,
                WeighmentRecord.is_deleted.is_(False),
            )
            .first()
        )
        if existing_record:
            raise ValueError(
                f"Gross weighment has already been recorded for '{entry.gate_token}' under Slip '{existing_record.gross_slip_number}'."
            )

        gross_slip = data.slip_number.strip() if data.slip_number else self.generate_gross_slip_number(db)

        # Check slip number uniqueness if manual
        if data.slip_number:
            conflict = db.query(WeighmentRecord).filter(WeighmentRecord.gross_slip_number == gross_slip).first()
            if conflict:
                raise ValueError(f"Gross slip number '{gross_slip}' is already in use.")

        expected_kg = self.convert_expected_to_kg(entry.expected_quantity, entry.expected_quantity_unit)

        record = WeighmentRecord(
            inward_id=entry.id,
            gate_token=entry.gate_token,
            vehicle_number=entry.vehicle_number,
            gross_weight=Decimal(data.gross_weight),
            gross_date_time=datetime.now(timezone.utc),
            gross_slip_number=gross_slip,
            gross_operator_id=user_id,
            gross_manual_override=data.is_manual_override,
            gross_remarks=data.remarks.strip() if data.remarks else None,
            expected_weight_kg=expected_kg,
            status="GROSS_RECORDED",
        )
        record.created_by = user_id

        # Update entry status and optional mandi/tender details
        entry.status = "WEIGHMENT_GROSS_DONE"
        if data.mandi_name:
            entry.mandi_name = data.mandi_name.strip()
        if data.tender_number:
            entry.tender_number = data.tender_number.strip()
        if data.unit_price is not None:
            entry.unit_price = data.unit_price
        entry.updated_by = user_id

        db.add(record)
        db.commit()
        db.refresh(record)
        roles_to_notify = ["supervisor", "godown_incharge"]
        if entry.procurement_channel != "Government Tender":
            roles_to_notify.append("checker")
        notification_service.notify_roles_safe(
            db,
            roles=roles_to_notify,
            title="Gross Weight Recorded",
            body=f"{entry.vehicle_number} ({entry.gate_token}) gross weighed: {record.gross_weight} kg.",
            notification_type="GROSS_WEIGHED",
            data={"gate_token": entry.gate_token, "vehicle_number": entry.vehicle_number, "inward_id": entry.id},
        )
        return record

    def record_tare_weighment(
        self, db: Session, data: TareWeighmentCreate, user_id: int
    ) -> WeighmentRecord:
        identifier = (data.vehicle_number or data.gate_token or "").strip()
        if not identifier:
            raise ValueError("Either 'gate_token' or 'vehicle_number' must be provided.")
        entry = self.find_inward_entry(db, identifier)

        record = (
            db.query(WeighmentRecord)
            .filter(
                WeighmentRecord.inward_id == entry.id,
                WeighmentRecord.is_deleted.is_(False),
            )
            .first()
        )
        if not record:
            raise ValueError(
                f"Cannot record Tare Weighment: Gross weight has not been recorded yet for Gate Token '{entry.gate_token}'. Please record gross weight first."
            )

        if record.tare_weight is not None:
            raise ValueError(
                f"Tare weighment has already been recorded for '{entry.gate_token}' under Slip '{record.tare_slip_number}'."
            )

        tare_wt = Decimal(data.tare_weight)
        gross_wt = Decimal(record.gross_weight)

        if tare_wt >= gross_wt:
            raise ValueError(
                f"Tare weight ({tare_wt:.2f} kg) must be strictly less than Gross loaded weight ({gross_wt:.2f} kg). The empty vehicle cannot weigh equal or more than the loaded vehicle."
            )

        tare_slip = data.slip_number.strip() if data.slip_number else self.generate_tare_slip_number(db)
        if data.slip_number:
            conflict = db.query(WeighmentRecord).filter(WeighmentRecord.tare_slip_number == tare_slip).first()
            if conflict:
                raise ValueError(f"Tare slip number '{tare_slip}' is already in use.")

        # Automatic calculations
        net_kg = gross_wt - tare_wt
        net_qtl = round(net_kg / Decimal(100), 2)
        net_mt = round(net_kg / Decimal(1000), 3)

        # Discrepancy analysis against declared expected quantity
        weight_diff_kg = None
        weight_diff_qtl = None
        discrepancy_pct = None
        has_disc = False
        disc_reason = None
        disc_status = "NONE"

        if record.expected_weight_kg is not None and record.expected_weight_kg > 0:
            exp_kg = Decimal(record.expected_weight_kg)
            weight_diff_kg = round(net_kg - exp_kg, 2)
            weight_diff_qtl = round(weight_diff_kg / Decimal(100), 2)
            discrepancy_pct = round((weight_diff_kg / exp_kg) * Decimal(100), 2)

            # Tolerance check: Flag if deviation exceeds +/- 1.00% or absolute difference > 50 kg
            if abs(discrepancy_pct) > Decimal("1.00") or abs(weight_diff_kg) > Decimal("50.00"):
                has_disc = True
                disc_status = "FLAGGED"
                disc_reason = (
                    f"Net weight ({net_kg:.2f} kg / {net_qtl:.2f} Qtl) differs from declared quantity "
                    f"({exp_kg:.2f} kg) by {weight_diff_kg:+.2f} kg ({discrepancy_pct:+.2f}%), "
                    f"exceeding standard 1% tolerance."
                )

        record.tare_weight = tare_wt
        record.tare_date_time = datetime.now(timezone.utc)
        record.tare_slip_number = tare_slip
        record.tare_operator_id = user_id
        record.tare_manual_override = data.is_manual_override
        record.tare_remarks = data.remarks.strip() if data.remarks else None

        record.net_weight_kg = net_kg
        record.net_weight_quintals = net_qtl
        record.net_weight_mt = net_mt
        record.weight_difference_kg = weight_diff_kg
        record.weight_difference_quintals = weight_diff_qtl
        record.discrepancy_percentage = discrepancy_pct
        record.has_discrepancy = has_disc
        record.discrepancy_reason = disc_reason
        record.discrepancy_status = disc_status
        record.status = "TARE_RECORDED"
        record.updated_by = user_id

        # Update entry status to WEIGHMENT_TARE_DONE
        entry.status = "WEIGHMENT_TARE_DONE"
        entry.updated_by = user_id

        db.commit()
        db.refresh(record)
        notification_service.notify_roles_safe(
            db,
            roles=["supervisor", "accounts"],
            title="Tare Weight Recorded",
            body=f"{entry.vehicle_number} ({entry.gate_token}) tare weighed. Net: {record.net_weight_kg} kg.",
            notification_type="TARE_WEIGHED",
            data={"gate_token": entry.gate_token, "vehicle_number": entry.vehicle_number, "inward_id": entry.id},
        )
        return record

    def get_by_id(self, db: Session, record_id: int) -> WeighmentRecord:
        record = (
            db.query(WeighmentRecord)
            .filter(
                WeighmentRecord.id == record_id,
                WeighmentRecord.is_deleted.is_(False),
            )
            .first()
        )
        if not record:
            raise LookupError(f"Weighment record with ID {record_id} not found.")
        return record

    def get_by_token(self, db: Session, token: str) -> WeighmentRecord:
        record = (
            db.query(WeighmentRecord)
            .filter(
                WeighmentRecord.gate_token == token.strip().upper(),
                WeighmentRecord.is_deleted.is_(False),
            )
            .first()
        )
        if not record:
            raise LookupError(f"Weighment record with Gate Token '{token}' not found.")
        return record

    def get_by_token_or_slip(self, db: Session, identifier: str) -> WeighmentRecord:
        clean_id = identifier.strip().upper().replace(" ", "")
        clean_no_hyphen = clean_id.replace("-", "")
        record = (
            db.query(WeighmentRecord)
            .filter(
                or_(
                    WeighmentRecord.gate_token == clean_id,
                    WeighmentRecord.gross_slip_number == clean_id,
                    WeighmentRecord.tare_slip_number == clean_id,
                    WeighmentRecord.vehicle_number == clean_id,
                    WeighmentRecord.vehicle_number == clean_no_hyphen,
                    func.replace(WeighmentRecord.vehicle_number, "-", "") == clean_no_hyphen,
                ),
                WeighmentRecord.is_deleted.is_(False),
            )
            .order_by(WeighmentRecord.id.desc())
            .first()
        )
        if record:
            return record

        if clean_id.isdigit():
            record = (
                db.query(WeighmentRecord)
                .filter(
                    WeighmentRecord.id == int(clean_id),
                    WeighmentRecord.is_deleted.is_(False),
                )
                .first()
            )
            if record:
                return record

        raise LookupError(f"Weighment record not found for '{identifier}'.")

    def review_discrepancy(
        self, db: Session, record_id: int, action: str, notes: str, user_id: int
    ) -> WeighmentRecord:
        record = self.get_by_id(db, record_id)

        action_upper = action.strip().upper()
        if action_upper not in ("APPROVE", "REJECT"):
            raise ValueError("Discrepancy review action must be either 'APPROVE' or 'REJECT'.")

        record.discrepancy_status = "APPROVED_BY_ADMIN" if action_upper == "APPROVE" else "REJECTED_BY_ADMIN"
        record.discrepancy_reviewed_by = user_id
        record.discrepancy_reviewed_at = datetime.now(timezone.utc)
        record.discrepancy_review_notes = notes.strip()
        record.updated_by = user_id

        db.commit()
        db.refresh(record)
        notification_service.notify_roles_safe(
            db,
            roles=["admin", "owner"],
            title=f"Weighment Discrepancy {action_upper}",
            body=f"Weighment record #{record.id} ({record.gate_token}) discrepancy {action_upper.lower()}.",
            notification_type="WEIGHMENT_DISCREPANCY",
            data={"gate_token": record.gate_token, "record_id": record.id},
        )
        return record
# getslip api
    def get_slip(self, db: Session, identifier: str) -> WeighbridgeSlipOut:
        record = self.get_by_token_or_slip(db, identifier)
        entry = db.query(GateInwardEntry).filter(GateInwardEntry.id == record.inward_id).first()
        if not entry:
            raise LookupError(f"Associated Gate Inward entry not found for weighment record ID {record.id}.")

        gross_op_name = None
        if record.gross_operator_id:
            guser = db.query(User).filter(User.id == record.gross_operator_id).first()
            if guser:
                gross_op_name = guser.full_name

        tare_op_name = None
        if record.tare_operator_id:
            tuser = db.query(User).filter(User.id == record.tare_operator_id).first()
            if tuser:
                tare_op_name = tuser.full_name

        is_complete = record.tare_weight is not None
        slip_title = (
            "Weighbridge Final Weighment Certificate" if is_complete else "Weighbridge Gross Weighment Slip"
        )
        active_slip_num = record.tare_slip_number if is_complete else record.gross_slip_number
 
        expected_text = None
        if entry.expected_quantity:
            expected_text = f"{entry.expected_quantity} {entry.expected_quantity_unit}"
            if entry.expected_bags:
                expected_text += f" ({entry.expected_bags} Bags)"

        next_step = (
            "Proceed to Accounts for settlement / Inward Gate Clearance" 
            if is_complete
            else "Proceed to Godown / Unloading Yard for quality inspection & unloading"
        )

        instructions = (
            [
                "1. Weighment is complete. Net incoming material quantity has been finalized.",
                "2. Submit this slip to Accounts for billing/payment settlement.",
                "3. Present gate pass at Exit Gate for vehicle clearance.",
            ]
            if is_complete
            else [
                "1. Gross weighment recorded. Vehicle is authorized to enter mill premises.",
                "2. Proceed directly to Godown / Unloading area as instructed by Incharge.",
                "3. After complete unloading, vehicle MUST return to Weighbridge for empty Tare weight recording.",
            ]
        )

        return WeighbridgeSlipOut(
            mill_name="Kongos Rice Mill",
            slip_title=slip_title,
            slip_number=active_slip_num,
            gate_token=record.gate_token,
            procurement_channel=getattr(entry, "procurement_channel", "Government Tender"),
            mandi_name=getattr(entry, "mandi_name", None),
            vehicle_number=record.vehicle_number,
            driver_name=entry.driver_name,
            driver_mobile=entry.driver_mobile,
            material_type=entry.material_type,
            source_type=entry.source_type,
            reference_number=entry.reference_number,
            gross_weight_kg=record.gross_weight,
            gross_date_time=record.gross_date_time,
            supervisor_name=gross_op_name,
            gross_operator_name=gross_op_name,
            barcode_data=record.gate_token,
            barcode_image=generate_barcode_base64(record.gate_token),
            next_step=next_step,
        )

    def list_records(
        self,
        db: Session,
        has_discrepancy: bool | None = None,
        discrepancy_status: str | None = None,
        status: str | None = None,
        search: str | None = None,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
        skip: int = 0,
        limit: int = 50,
    ) -> tuple[list[WeighmentRecord], int]:
        query = db.query(WeighmentRecord).filter(WeighmentRecord.is_deleted.is_(False))

        if has_discrepancy is not None:
            query = query.filter(WeighmentRecord.has_discrepancy == has_discrepancy)
        if discrepancy_status:
            query = query.filter(WeighmentRecord.discrepancy_status == discrepancy_status)
        if status:
            query = query.filter(WeighmentRecord.status == status)
        if start_date:
            query = query.filter(WeighmentRecord.gross_date_time >= start_date)
        if end_date:
            query = query.filter(WeighmentRecord.gross_date_time <= end_date)

        if search:
            pattern = f"%{search.strip()}%"
            query = query.filter(
                or_(
                    WeighmentRecord.gate_token.ilike(pattern),
                    WeighmentRecord.vehicle_number.ilike(pattern),
                    WeighmentRecord.gross_slip_number.ilike(pattern),
                    WeighmentRecord.tare_slip_number.ilike(pattern),
                )
            )

        total = query.count()
        records = query.order_by(WeighmentRecord.gross_date_time.desc()).offset(skip).limit(limit).all()
        return records, total

    def get_pending_gross_queue(self, db: Session) -> list[PendingWeighmentQueueItem]:
        # Vehicles registered at gate but not yet gross-weighed
        entries = (
            db.query(GateInwardEntry)
            .filter(
                GateInwardEntry.status == "REGISTERED",
                GateInwardEntry.is_deleted.is_(False),
            )
            .order_by(GateInwardEntry.arrival_date_time.asc())
            .all()
        )

        return [
            PendingWeighmentQueueItem(
                inward_id=e.id,
                gate_token=e.gate_token,
                procurement_channel=getattr(e, "procurement_channel", "Government Tender"),
                mandi_name=getattr(e, "mandi_name", None),
                tender_number=getattr(e, "tender_number", None),
                vehicle_number=e.vehicle_number,
                driver_name=e.driver_name,
                driver_mobile=e.driver_mobile,
                transporter_name=e.transporter_name,
                material_type=e.material_type,
                source_name=e.source_name,
                expected_quantity=e.expected_quantity,
                expected_quantity_unit=e.expected_quantity_unit,
                expected_bags=e.expected_bags,
                arrival_date_time=e.arrival_date_time,
                inward_status=e.status,
            )
            for e in entries
        ]

    def get_pending_tare_queue(self, db: Session) -> list[PendingWeighmentQueueItem]:
        # Vehicles with gross weight done but tare weight pending
        records = (
            db.query(WeighmentRecord, GateInwardEntry)
            .join(GateInwardEntry, WeighmentRecord.inward_id == GateInwardEntry.id)
            .filter(
                WeighmentRecord.tare_weight.is_(None),
                WeighmentRecord.is_deleted.is_(False),
                GateInwardEntry.is_deleted.is_(False),
                GateInwardEntry.status.notin_(["CANCELLED", "COMPLETED"]),
            )
            .order_by(WeighmentRecord.gross_date_time.asc())
            .all()
        )

        return [
            PendingWeighmentQueueItem(
                inward_id=e.id,
                gate_token=e.gate_token,
                procurement_channel=getattr(e, "procurement_channel", "Government Tender"),
                mandi_name=getattr(e, "mandi_name", None),
                tender_number=getattr(e, "tender_number", None),
                vehicle_number=e.vehicle_number,
                driver_name=e.driver_name,
                driver_mobile=e.driver_mobile,
                transporter_name=e.transporter_name,
                material_type=e.material_type,
                source_name=e.source_name,
                expected_quantity=e.expected_quantity,
                expected_quantity_unit=e.expected_quantity_unit,
                expected_bags=e.expected_bags,
                arrival_date_time=e.arrival_date_time,
                inward_status=e.status,
                gross_weight=rec.gross_weight,
                gross_date_time=rec.gross_date_time,
                gross_slip_number=rec.gross_slip_number,
            )
            for rec, e in records
        ]

    # ========================================================
    # Revised Workflow: Step 1 Registration & Step 3 Mandi
    # ========================================================

    def register_inward_truck(
        self, db: Session, data: WeighbridgeInwardRegisterCreate, user_id: int
    ) -> WeighbridgeInwardRegisterOut:
        vnum = data.vehicle_number.strip().upper().replace(" ", "")

        # 1. Prevent duplicate active registration
        active = (
            db.query(GateInwardEntry)
            .filter(
                GateInwardEntry.vehicle_number == vnum,
                GateInwardEntry.status.notin_(["COMPLETED", "CANCELLED"]),
                GateInwardEntry.is_deleted.is_(False),
            )
            .first()
        )
        if active:
            raise ValueError(
                f"Vehicle '{vnum}' is already actively registered under token '{active.gate_token}' (Status: {active.status})."
            )

        arrival_time = data.arrival_date_time or datetime.now(timezone.utc)
        gate_token = GateInwardService.generate_gate_token(db, target_date=arrival_time)
        gross_slip = self.generate_gross_slip_number(db, target_date=arrival_time)

        # 2. Create GateInwardEntry with WEIGHBRIDGE_REGISTERED status
        inward_entry = GateInwardEntry(
            gate_token=gate_token,
            arrival_date_time=arrival_time,
            procurement_channel=data.procurement_channel.strip(),
            vehicle_number=vnum,
            driver_name=data.driver_name.strip(),
            transporter_name=data.transporter_name.strip() if data.transporter_name else "",
            material_type=data.material_type.strip(),
            expected_quantity_unit=data.expected_quantity_unit.strip(),
            challan_number=data.challan_number.strip() if data.challan_number else None,
            private_procurement_details=data.private_procurement_details.strip() if data.private_procurement_details else None,
            status="WEIGHBRIDGE_REGISTERED",
            remarks=data.remarks.strip() if data.remarks else None,
        )
        inward_entry.created_by = user_id
        db.add(inward_entry)
        db.flush()

        # 3. Create initial WeighmentRecord capturing gross weight
        gross_wt = Decimal(data.gross_weight)
        weighment_rec = WeighmentRecord(
            inward_id=inward_entry.id,
            gate_token=gate_token,
            vehicle_number=vnum,
            gross_weight=gross_wt,
            gross_date_time=arrival_time,
            gross_slip_number=gross_slip,
            gross_operator_id=user_id,
            gross_manual_override=False,
            gross_remarks=data.remarks.strip() if data.remarks else None,
            status="GROSS_RECORDED",
        )
        weighment_rec.created_by = user_id
        db.add(weighment_rec)
        db.commit()
        db.refresh(inward_entry)
        db.refresh(weighment_rec)
        notification_service.notify_roles_safe(
            db,
            roles=["gate_guard", "supervisor"],
            title="Truck Registered at Weighbridge",
            body=f"Vehicle {inward_entry.vehicle_number} ({inward_entry.gate_token}) gross weighed ({gross_wt} kg). Pending Gate Guard verification.",
            notification_type="WEIGHBRIDGE_REGISTERED",
            data={"gate_token": inward_entry.gate_token, "vehicle_number": inward_entry.vehicle_number, "inward_id": inward_entry.id},
        )

        return WeighbridgeInwardRegisterOut(
            inward_id=inward_entry.id,
            gate_token=inward_entry.gate_token,
            vehicle_number=inward_entry.vehicle_number,
            driver_name=inward_entry.driver_name,
            transporter_name=inward_entry.transporter_name,
            material_type=inward_entry.material_type,
            expected_quantity_unit=inward_entry.expected_quantity_unit,
            procurement_channel=inward_entry.procurement_channel,
            gross_weight_kg=gross_wt,
            gross_slip_number=gross_slip,
            arrival_date_time=inward_entry.arrival_date_time,
            status=inward_entry.status,
            challan_number=inward_entry.challan_number,
            private_procurement_details=inward_entry.private_procurement_details,
            remarks=inward_entry.remarks,
            barcode_data=inward_entry.gate_token,
            barcode_image=generate_barcode_base64(inward_entry.gate_token),
        )

    def update_inward_truck(
        self,
        db: Session,
        identifier: str,
        data: WeighbridgeInwardUpdate,
        user_id: int,
    ) -> GateInwardEntry:
        """
        Allow Weighbridge Operator to edit an inward registration ONLY while its
        status is 'WEIGHBRIDGE_REGISTERED' (before Gate Guard verification or downstream stages).
        """
        entry = self.find_inward_entry(db, identifier)

        if entry.status != "WEIGHBRIDGE_REGISTERED":
            raise ValueError(
                f"Cannot edit inward record '{entry.gate_token}': current status is '{entry.status}'. "
                "Editing is only allowed while status is 'WEIGHBRIDGE_REGISTERED'."
            )

        weigh_rec = (
            db.query(WeighmentRecord)
            .filter(
                WeighmentRecord.inward_id == entry.id,
                WeighmentRecord.is_deleted.is_(False),
            )
            .first()
        )

        fields_set = data.model_fields_set

        if "vehicle_number" in fields_set:
            if not data.vehicle_number or not data.vehicle_number.strip():
                raise ValueError("vehicle_number cannot be empty.")
            vnum = data.vehicle_number.strip().upper().replace(" ", "")
            if len(vnum) < 4:
                raise ValueError("vehicle_number must have at least 4 non-space characters.")
            if vnum != entry.vehicle_number:
                active = (
                    db.query(GateInwardEntry)
                    .filter(
                        GateInwardEntry.id != entry.id,
                        GateInwardEntry.vehicle_number == vnum,
                        GateInwardEntry.status.notin_(["COMPLETED", "CANCELLED"]),
                        GateInwardEntry.is_deleted.is_(False),
                    )
                    .first()
                )
                if active:
                    raise ValueError(
                        f"Vehicle '{vnum}' is already actively registered under token '{active.gate_token}' (Status: {active.status})."
                    )
                entry.vehicle_number = vnum
                if weigh_rec:
                    weigh_rec.vehicle_number = vnum

        for field_name in (
            "driver_name",
            "material_type",
            "expected_quantity_unit",
            "procurement_channel",
        ):
            if field_name in fields_set:
                val = getattr(data, field_name)
                if not val or not val.strip():
                    raise ValueError(f"{field_name} cannot be empty.")
                setattr(entry, field_name, val.strip())

        if "arrival_date_time" in fields_set:
            if data.arrival_date_time is None:
                raise ValueError("arrival_date_time cannot be null.")
            entry.arrival_date_time = data.arrival_date_time
            if weigh_rec:
                weigh_rec.gross_date_time = data.arrival_date_time

        if "transporter_name" in fields_set:
            entry.transporter_name = data.transporter_name.strip() if data.transporter_name else ""

        if "challan_number" in fields_set:
            entry.challan_number = data.challan_number.strip() if data.challan_number else None

        if "private_procurement_details" in fields_set:
            entry.private_procurement_details = (
                data.private_procurement_details.strip()
                if data.private_procurement_details
                else None
            )

        if "remarks" in fields_set:
            clean_remarks = data.remarks.strip() if data.remarks else None
            entry.remarks = clean_remarks
            if weigh_rec:
                weigh_rec.gross_remarks = clean_remarks

        if "gross_weight" in fields_set:
            if data.gross_weight is None or Decimal(data.gross_weight) <= 0:
                raise ValueError("gross_weight must be greater than 0.")
            if weigh_rec:
                weigh_rec.gross_weight = Decimal(data.gross_weight)

        entry.updated_by = user_id
        if weigh_rec:
            weigh_rec.updated_by = user_id

        db.commit()
        db.refresh(entry)
        return entry

    def delete_inward_truck(
        self,
        db: Session,
        identifier: str,
        user_id: int,
    ) -> GateInwardEntry:
        """
        Soft-delete an inward truck registration and its linked weighment record
        ONLY while its status is 'WEIGHBRIDGE_REGISTERED'.
        """
        entry = self.find_inward_entry(db, identifier)

        if entry.status != "WEIGHBRIDGE_REGISTERED":
            raise ValueError(
                f"Cannot delete inward record '{entry.gate_token}': current status is '{entry.status}'. "
                "Deletion is only allowed while status is 'WEIGHBRIDGE_REGISTERED'."
            )

        weigh_records = (
            db.query(WeighmentRecord)
            .filter(
                WeighmentRecord.inward_id == entry.id,
                WeighmentRecord.is_deleted.is_(False),
            )
            .all()
        )
        for rec in weigh_records:
            rec.is_deleted = True
            rec.updated_by = user_id

        entry.is_deleted = True
        entry.updated_by = user_id
        db.commit()
        return entry

    def update_mandi_name(
        self, db: Session, identifier: str, data: SupervisorMandiUpdate, user_id: int
    ) -> SupervisorMandiUpdateOut:
        entry = self.find_inward_entry(db, identifier)
        if entry.status == "CANCELLED":
            raise ValueError(f"Cannot update Mandi: Inward entry '{entry.gate_token}' is cancelled.")

        entry.mandi_name = data.mandi_name.strip()
        entry.mandi_updated_by = user_id
        entry.mandi_updated_at = datetime.now(timezone.utc)
        entry.status = "SUPERVISOR_UPDATED"
        if data.remarks:
            entry.remarks = f"{entry.remarks or ''} | Supervisor: {data.remarks.strip()}".strip(" |")

        db.commit()
        db.refresh(entry)
        notification_service.notify_roles_safe(
            db,
            roles=["weighbridge", "godown_incharge"],
            title="Mandi Details Updated",
            body=f"Mandi '{entry.mandi_name}' updated for {entry.vehicle_number} ({entry.gate_token}).",
            notification_type="MANDI_UPDATED",
            data={"gate_token": entry.gate_token, "vehicle_number": entry.vehicle_number, "inward_id": entry.id},
        )

        return SupervisorMandiUpdateOut(
            inward_id=entry.id,
            gate_token=entry.gate_token,
            vehicle_number=entry.vehicle_number,
            mandi_name=entry.mandi_name,
            status=entry.status,
            mandi_updated_at=entry.mandi_updated_at,
            remarks=entry.remarks,
        )

    def list_inward_trucks(
        self,
        db: Session,
        status_filter: str | None = None,
        search: str | None = None,
        skip: int = 0,
        limit: int = 50,
    ) -> tuple[list[GateInwardEntry], int]:
        q = db.query(GateInwardEntry).filter(GateInwardEntry.is_deleted.is_(False))
        if status_filter and isinstance(status_filter, str):
            q = q.filter(GateInwardEntry.status == status_filter.strip().upper())
        if search and isinstance(search, str):
            s = f"%{search.strip().upper()}%"
            q = q.filter(
                or_(
                    GateInwardEntry.vehicle_number.ilike(s),
                    GateInwardEntry.gate_token.ilike(s),
                    GateInwardEntry.driver_name.ilike(s),
                    GateInwardEntry.transporter_name.ilike(s),
                    GateInwardEntry.mandi_name.ilike(s),
                )
            )
        total = q.count()
        skip_val = skip if isinstance(skip, int) else 0
        limit_val = limit if isinstance(limit, int) else 50
        entries = q.order_by(GateInwardEntry.id.desc()).offset(skip_val).limit(limit_val).all()
        return entries, total

    def format_entry_summary(self, db: Session, entry: GateInwardEntry) -> dict:
        """
        Format an inward truck summary including weighment weights, operator info,
        printable slip payload, and Code 128 barcode image for View / Print UI actions.
        """
        weigh_rec = (
            db.query(WeighmentRecord)
            .filter(
                WeighmentRecord.inward_id == entry.id,
                WeighmentRecord.is_deleted.is_(False),
            )
            .first()
        )
        gross_wt = weigh_rec.gross_weight if weigh_rec else None
        gross_slip = weigh_rec.gross_slip_number if weigh_rec else None
        gross_dt = weigh_rec.gross_date_time if weigh_rec else None
        tare_wt = weigh_rec.tare_weight if weigh_rec else None
        tare_slip = weigh_rec.tare_slip_number if weigh_rec else None
        tare_dt = weigh_rec.tare_date_time if weigh_rec else None
        net_wt = weigh_rec.net_weight_kg if weigh_rec else None

        gross_op_name = None
        if weigh_rec and weigh_rec.gross_operator_id:
            g_user = db.query(User).filter(User.id == weigh_rec.gross_operator_id).first()
            if g_user:
                gross_op_name = g_user.full_name

        tare_op_name = None
        if weigh_rec and weigh_rec.tare_operator_id:
            t_user = db.query(User).filter(User.id == weigh_rec.tare_operator_id).first()
            if t_user:
                tare_op_name = t_user.full_name

        is_tare_done = weigh_rec is not None and tare_wt is not None
        barcode_data = entry.gate_token
        barcode_image = generate_barcode_base64(barcode_data) if barcode_data else None
        slip_title = (
            "Weighbridge Final Weighment Certificate"
            if is_tare_done
            else "Weighbridge Gross Weighment Slip"
        )
        active_slip_number = (
            tare_slip if (is_tare_done and tare_slip) else gross_slip
        )
        next_step = (
            "Proceed to Accounts for settlement / Inward Gate Clearance"
            if is_tare_done
            else (
                "Send the truck to the Gate Guard for physical verification."
                if entry.status == "WEIGHBRIDGE_REGISTERED"
                else "Proceed to Godown / Unloading Yard for inspection & unloading"
            )
        )

        slip_payload = {
            "mill_name": "Kongos Rice Mill",
            "slip_title": slip_title,
            "slip_number": active_slip_number,
            "gross_slip_number": gross_slip,
            "tare_slip_number": tare_slip,
            "gate_token": entry.gate_token,
            "vehicle_number": entry.vehicle_number,
            "driver_name": entry.driver_name,
            "transporter_name": entry.transporter_name,
            "material_type": entry.material_type,
            "expected_quantity_unit": entry.expected_quantity_unit,
            "procurement_channel": entry.procurement_channel,
            "mandi_name": entry.mandi_name,
            "challan_number": entry.challan_number,
            "private_procurement_details": entry.private_procurement_details,
            "gross_weight_kg": gross_wt,
            "gross_date_time": gross_dt or entry.arrival_date_time,
            "tare_weight_kg": tare_wt,
            "tare_date_time": tare_dt,
            "net_weight_kg": net_wt,
            "gross_operator_name": gross_op_name,
            "tare_operator_name": tare_op_name,
            "arrival_date_time": entry.arrival_date_time,
            "remarks": entry.remarks,
            "status": entry.status,
            "barcode_data": barcode_data,
            "barcode_image": barcode_image,
            "next_step": next_step,
        }

        return {
            "inward_id": entry.id,
            "gate_token": entry.gate_token,
            "vehicle_number": entry.vehicle_number,
            "driver_name": entry.driver_name,
            "transporter_name": entry.transporter_name,
            "material_type": entry.material_type,
            "expected_quantity_unit": entry.expected_quantity_unit,
            "procurement_channel": entry.procurement_channel,
            "mandi_name": entry.mandi_name,
            "mandi_updated_at": entry.mandi_updated_at,
            "gross_weight_kg": gross_wt,
            "gross_slip_number": gross_slip,
            "gross_date_time": gross_dt,
            "gross_operator_name": gross_op_name,
            "tare_weight_kg": tare_wt,
            "tare_slip_number": tare_slip,
            "tare_date_time": tare_dt,
            "tare_operator_name": tare_op_name,
            "net_weight_kg": net_wt,
            "arrival_date_time": entry.arrival_date_time,
            "gate_entry_date_time": entry.gate_entry_date_time,
            "status": entry.status,
            "challan_number": entry.challan_number,
            "private_procurement_details": entry.private_procurement_details,
            "remarks": entry.remarks,
            "barcode_data": barcode_data,
            "barcode_image": barcode_image,
            "slip": slip_payload,
        }

    def get_dashboard_summary(
        self,
        db: Session,
        current_user: User,
        target_date: date | None = None,
    ) -> WeighbridgeDashboardOut:
        """
        Return weighbridge completion counts, pending queues, personal operator counts,
        and net material totals for the dashboard.
        """
        resolved_date = target_date or datetime.now(timezone.utc).date()
        day_start = datetime(
            resolved_date.year, resolved_date.month, resolved_date.day, tzinfo=timezone.utc
        )
        day_end = day_start + timedelta(days=1)

        active_filter = and_(
            WeighmentRecord.is_deleted.is_(False),
            WeighmentRecord.status != "CANCELLED",
        )
        completed_filter = and_(
            active_filter,
            WeighmentRecord.tare_weight.is_not(None),
        )

        # Overall counts across weighbridge
        total_gross = db.query(func.count(WeighmentRecord.id)).filter(active_filter).scalar() or 0
        total_completed = (
            db.query(func.count(WeighmentRecord.id)).filter(completed_filter).scalar() or 0
        )

        # Daily counts for resolved_date
        today_gross = (
            db.query(func.count(WeighmentRecord.id))
            .filter(
                active_filter,
                WeighmentRecord.gross_date_time >= day_start,
                WeighmentRecord.gross_date_time < day_end,
            )
            .scalar()
            or 0
        )
        today_completed_filter = and_(
            completed_filter,
            WeighmentRecord.tare_date_time.is_not(None),
            WeighmentRecord.tare_date_time >= day_start,
            WeighmentRecord.tare_date_time < day_end,
        )
        today_completed = (
            db.query(func.count(WeighmentRecord.id)).filter(today_completed_filter).scalar() or 0
        )

        # Logged-in operator personal counts
        my_gross = (
            db.query(func.count(WeighmentRecord.id))
            .filter(active_filter, WeighmentRecord.gross_operator_id == current_user.id)
            .scalar()
            or 0
        )
        my_completed = (
            db.query(func.count(WeighmentRecord.id))
            .filter(completed_filter, WeighmentRecord.tare_operator_id == current_user.id)
            .scalar()
            or 0
        )
        my_today_gross = (
            db.query(func.count(WeighmentRecord.id))
            .filter(
                active_filter,
                WeighmentRecord.gross_operator_id == current_user.id,
                WeighmentRecord.gross_date_time >= day_start,
                WeighmentRecord.gross_date_time < day_end,
            )
            .scalar()
            or 0
        )
        my_today_completed = (
            db.query(func.count(WeighmentRecord.id))
            .filter(
                today_completed_filter,
                WeighmentRecord.tare_operator_id == current_user.id,
            )
            .scalar()
            or 0
        )

        # Pending queues & flags
        pending_gross_count = (
            db.query(func.count(GateInwardEntry.id))
            .filter(
                GateInwardEntry.status == "REGISTERED",
                GateInwardEntry.is_deleted.is_(False),
            )
            .scalar()
            or 0
        )
        pending_tare_count = (
            db.query(func.count(WeighmentRecord.id))
            .join(GateInwardEntry, WeighmentRecord.inward_id == GateInwardEntry.id)
            .filter(
                WeighmentRecord.tare_weight.is_(None),
                WeighmentRecord.is_deleted.is_(False),
                WeighmentRecord.status != "CANCELLED",
                GateInwardEntry.is_deleted.is_(False),
                GateInwardEntry.status.notin_(["CANCELLED", "COMPLETED"]),
            )
            .scalar()
            or 0
        )
        discrepancy_flagged_count = (
            db.query(func.count(WeighmentRecord.id))
            .filter(
                active_filter,
                WeighmentRecord.has_discrepancy.is_(True),
                WeighmentRecord.discrepancy_status == "FLAGGED",
            )
            .scalar()
            or 0
        )
        cancelled_count = (
            db.query(func.count(WeighmentRecord.id))
            .filter(
                WeighmentRecord.is_deleted.is_(False),
                WeighmentRecord.status == "CANCELLED",
            )
            .scalar()
            or 0
        )

        # Net weights (completed weighments)
        net_kg_expr = func.coalesce(
            WeighmentRecord.net_weight_kg,
            WeighmentRecord.gross_weight - WeighmentRecord.tare_weight,
        )
        total_net_kg_raw = (
            db.query(func.coalesce(func.sum(net_kg_expr), 0))
            .filter(completed_filter)
            .scalar()
        )
        today_net_kg_raw = (
            db.query(func.coalesce(func.sum(net_kg_expr), 0))
            .filter(today_completed_filter)
            .scalar()
        )

        total_net_kg = round(Decimal(total_net_kg_raw or 0), 2)
        today_net_kg = round(Decimal(today_net_kg_raw or 0), 2)

        godown_snap = godown_service.operational_snapshot(db, day_start, day_end)
        ready_for_tare_after_unloading = (
            db.query(func.count(WeighmentRecord.id))
            .join(GateInwardEntry, WeighmentRecord.inward_id == GateInwardEntry.id)
            .join(InwardGodownUnloading, InwardGodownUnloading.inward_id == GateInwardEntry.id)
            .filter(
                WeighmentRecord.tare_weight.is_(None),
                WeighmentRecord.is_deleted.is_(False),
                WeighmentRecord.status != "CANCELLED",
                GateInwardEntry.is_deleted.is_(False),
                GateInwardEntry.status.notin_(["CANCELLED", "COMPLETED"]),
                InwardGodownUnloading.is_deleted.is_(False),
            )
            .scalar()
            or 0
        )

        return WeighbridgeDashboardOut(
            target_date=resolved_date,
            operator_id=current_user.id,
            operator_name=current_user.full_name,
            role=current_user.role.name if current_user.role else "unknown",
            total_completed_weighments=total_completed,
            total_gross_weighments=total_gross,
            total_tare_weighments=total_completed,
            today_completed_weighments=today_completed,
            today_gross_weighments=today_gross,
            today_tare_weighments=today_completed,
            my_completed_weighments=my_completed,
            my_gross_weighments=my_gross,
            my_today_completed_weighments=my_today_completed,
            my_today_gross_weighments=my_today_gross,
            pending_gross_count=pending_gross_count,
            pending_tare_count=pending_tare_count,
            discrepancy_flagged_count=discrepancy_flagged_count,
            cancelled_count=cancelled_count,
            total_net_weight_kg=total_net_kg,
            total_net_weight_quintals=round(total_net_kg / Decimal("100"), 2),
            total_net_weight_mt=round(total_net_kg / Decimal("1000"), 3),
            today_net_weight_kg=today_net_kg,
            today_net_weight_quintals=round(today_net_kg / Decimal("100"), 2),
            today_net_weight_mt=round(today_net_kg / Decimal("1000"), 3),
            pending_godown_unloading_count=godown_snap["pending_godown_unloading_count"],
            godown_unloaded_today_count=godown_snap["godown_unloaded_today_count"],
            ready_for_tare_after_unloading_count=int(ready_for_tare_after_unloading),
            godown_stock_summary=[
                WeighbridgeGodownStockItem(
                    godown_id=g["godown_id"],
                    godown_name=g["godown_name"],
                    available_kg=g["available_kg"],
                    available_bags=g["available_bags"],
                )
                for g in godown_snap["godowns"]
            ],
        )


weighment_service = WeighmentService()

