from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from sqlalchemy import and_, func, or_
from sqlalchemy.orm import Session

from app.auth.models import User
from app.core.barcode import generate_barcode_base64, generate_barcode_svg_bytes
from app.godown.service import godown_service
from app.notifications.service import notification_service
from app.staff.base_service import StaffService
from app.staff.gate_guard.models import GateGuardProfile, GateInwardEntry
from app.staff.gate_guard.schemas import (
    GateGuardDashboardOut,
    GateGuardEntryUpdate,
    GateGuardGodownStockItem,
    GateGuardRecentEntryItem,
    GateGuardVehicleEntryCreate,
    GateGuardVehicleVerifyOut,
    GateInwardCreate,
    GateInwardUpdate,
    GatePassOut,
)
from app.staff.inward.models import InwardGodownUnloading
from app.staff.weighbridge.models import WeighmentRecord

gate_guard_service = StaffService(
    role_name="gate_guard",
    profile_model=GateGuardProfile,
    username_prefix="gg",
    label="Gate Guard",
)


class GateInwardService:
    @staticmethod
    def generate_gate_token(db: Session, target_date: datetime | None = None) -> str:
        current_dt = target_date or datetime.now(timezone.utc)
        date_str = current_dt.strftime("%Y%m%d")
        prefix = f"GIN-{date_str}-"

        # Find the latest token for today
        latest_entry = (
            db.query(GateInwardEntry.gate_token)
            .filter(GateInwardEntry.gate_token.like(f"{prefix}%"))
            .order_by(GateInwardEntry.id.desc())
            .first()
        )

        next_seq = 1
        if latest_entry and latest_entry[0]:
            parts = latest_entry[0].split("-")
            if len(parts) == 3 and parts[2].isdigit():
                next_seq = int(parts[2]) + 1

        return f"{prefix}{next_seq:04d}"

    def create_inward(
        self, db: Session, data: GateInwardCreate, user_id: int
    ) -> GateInwardEntry:
        # Standardize vehicle registration
        vehicle_num = data.vehicle_number.strip().upper().replace(" ", "")

        # Check for active inward entry for the same vehicle
        active_entry = (
            db.query(GateInwardEntry)
            .filter(
                GateInwardEntry.vehicle_number == vehicle_num,
                GateInwardEntry.status.notin_(["COMPLETED", "CANCELLED"]),
                GateInwardEntry.is_deleted.is_(False),
            )
            .first()
        )
        if active_entry:
            raise ValueError(
                f"Vehicle '{vehicle_num}' is currently active in the mill under Gate Token '{active_entry.gate_token}' (Status: {active_entry.status}). Complete or cancel the active entry before creating a new one."
            )

        arrival_time = data.arrival_date_time or datetime.now(timezone.utc)
        gate_token = self.generate_gate_token(db, target_date=arrival_time)

        proc_channel = (
            data.procurement_channel.value
            if hasattr(data.procurement_channel, "value")
            else str(data.procurement_channel)
        )
        mandi_name = data.mandi_name.strip() if data.mandi_name else None
        tender_num = (
            data.tender_number.strip()
            if data.tender_number
            else (data.reference_number.strip() if data.reference_number else None)
        )
        unit_price = data.unit_price

        src_name = data.source_name.strip() if data.source_name else (mandi_name or "Direct Source")
        src_loc = data.source_location.strip() if data.source_location else (mandi_name or "Direct Location")
        drv_name = data.driver_name.strip() if data.driver_name else "Driver"
        drv_mob = data.driver_mobile.strip() if data.driver_mobile else ""
        trans_name = data.transporter_name.strip() if data.transporter_name else ""

        entry = GateInwardEntry(
            gate_token=gate_token,
            arrival_date_time=arrival_time,
            procurement_channel=proc_channel,
            mandi_name=mandi_name,
            tender_number=tender_num,
            unit_price=unit_price,
            vehicle_number=vehicle_num,
            driver_name=drv_name,
            driver_mobile=drv_mob,
            transporter_name=trans_name,
            material_type=data.material_type.value,
            material_type_other=data.material_type_other.strip() if data.material_type_other else None,
            source_type=data.source_type.value if data.source_type else "Supplier",
            source_name=src_name,
            source_location=src_loc,
            reference_number=tender_num,
            challan_number=data.challan_number.strip() if data.challan_number else None,
            expected_quantity=data.expected_quantity,
            expected_quantity_unit=data.expected_quantity_unit.value if hasattr(data.expected_quantity_unit, "value") else str(data.expected_quantity_unit),
            expected_bags=data.expected_bags,
            remarks=data.remarks.strip() if data.remarks else None,
            status="REGISTERED",
        )
        entry.created_by = user_id

        db.add(entry)
        db.commit()
        db.refresh(entry)
        notification_service.notify_roles_safe(
            db,
            roles=["weighbridge", "supervisor"],
            title="New Truck at Gate",
            body=f"Vehicle {entry.vehicle_number} ({entry.gate_token}) entered under {entry.procurement_channel}.",
            notification_type="GATE_ENTRY",
            data={"gate_token": entry.gate_token, "vehicle_number": entry.vehicle_number, "inward_id": entry.id},
        )
        return entry

    def get_by_id(self, db: Session, entry_id: int) -> GateInwardEntry:
        entry = (
            db.query(GateInwardEntry)
            .filter(
                GateInwardEntry.id == entry_id,
                GateInwardEntry.is_deleted.is_(False),
            )
            .first()
        )
        if not entry:
            raise LookupError(f"Gate inward entry with ID {entry_id} not found.")
        return entry

    def get_by_token(self, db: Session, token: str) -> GateInwardEntry:
        entry = (
            db.query(GateInwardEntry)
            .filter(
                GateInwardEntry.gate_token == token.strip().upper(),
                GateInwardEntry.is_deleted.is_(False),
            )
            .first()
        )
        if not entry:
            raise LookupError(f"Gate inward entry with Token '{token}' not found.")
        return entry

    def get_by_token_or_id(self, db: Session, identifier: str) -> GateInwardEntry:
        identifier = identifier.strip()
        if identifier.isdigit():
            entry = (
                db.query(GateInwardEntry)
                .filter(
                    GateInwardEntry.id == int(identifier),
                    GateInwardEntry.is_deleted.is_(False),
                )
                .first()
            )
            if entry:
                return entry

        return self.get_by_token(db, identifier)

    def list_inwards(
        self,
        db: Session,
        status: str | None = None,
        material_type: str | None = None,
        search: str | None = None,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
        skip: int = 0,
        limit: int = 50,
    ) -> tuple[list[GateInwardEntry], int]:
        query = db.query(GateInwardEntry).filter(GateInwardEntry.is_deleted.is_(False))

        if status:
            query = query.filter(GateInwardEntry.status == status)
        if material_type:
            query = query.filter(GateInwardEntry.material_type == material_type)
        if start_date:
            query = query.filter(GateInwardEntry.arrival_date_time >= start_date)
        if end_date:
            query = query.filter(GateInwardEntry.arrival_date_time <= end_date)

        if search:
            pattern = f"%{search.strip()}%"
            query = query.filter(
                or_(
                    GateInwardEntry.gate_token.ilike(pattern),
                    GateInwardEntry.vehicle_number.ilike(pattern),
                    GateInwardEntry.driver_name.ilike(pattern),
                    GateInwardEntry.driver_mobile.ilike(pattern),
                    GateInwardEntry.transporter_name.ilike(pattern),
                    GateInwardEntry.source_name.ilike(pattern),
                    GateInwardEntry.source_location.ilike(pattern),
                    GateInwardEntry.reference_number.ilike(pattern),
                    GateInwardEntry.challan_number.ilike(pattern),
                )
            )

        total = query.count()
        entries = query.order_by(GateInwardEntry.arrival_date_time.desc()).offset(skip).limit(limit).all()
        return entries, total

    def update_inward(
        self, db: Session, entry_id: int, data: GateInwardUpdate, user_id: int
    ) -> GateInwardEntry:
        entry = self.get_by_id(db, entry_id)

        if entry.status != "REGISTERED":
            raise ValueError(
                f"Cannot edit Gate Inward entry once it has moved to status '{entry.status}'. Only 'REGISTERED' entries can be edited."
            )

        if data.procurement_channel is not None:
            entry.procurement_channel = (
                data.procurement_channel.value
                if hasattr(data.procurement_channel, "value")
                else str(data.procurement_channel)
            )
        if data.mandi_name is not None:
            entry.mandi_name = data.mandi_name.strip() or None
        if data.tender_number is not None:
            entry.tender_number = data.tender_number.strip() or None
        if data.unit_price is not None:
            entry.unit_price = data.unit_price

        if data.vehicle_number is not None:
            clean_vnum = data.vehicle_number.strip().upper().replace(" ", "")
            # Check if this new number conflicts with an active entry
            if clean_vnum != entry.vehicle_number:
                conflict = (
                    db.query(GateInwardEntry)
                    .filter(
                        GateInwardEntry.vehicle_number == clean_vnum,
                        GateInwardEntry.status.notin_(["COMPLETED", "CANCELLED"]),
                        GateInwardEntry.id != entry.id,
                        GateInwardEntry.is_deleted.is_(False),
                    )
                    .first()
                )
                if conflict:
                    raise ValueError(
                        f"Vehicle '{clean_vnum}' is already active under Gate Token '{conflict.gate_token}'."
                    )
            entry.vehicle_number = clean_vnum

        if data.driver_name is not None:
            entry.driver_name = data.driver_name.strip()
        if data.driver_mobile is not None:
            entry.driver_mobile = data.driver_mobile.strip()
        if data.transporter_name is not None:
            entry.transporter_name = data.transporter_name.strip()
        if data.material_type is not None:
            entry.material_type = data.material_type.value
        if data.material_type_other is not None:
            entry.material_type_other = data.material_type_other.strip() or None
        if data.source_type is not None:
            entry.source_type = data.source_type.value
        if data.source_name is not None:
            entry.source_name = data.source_name.strip()
        if data.source_location is not None:
            entry.source_location = data.source_location.strip()
        if data.reference_number is not None:
            entry.reference_number = data.reference_number.strip() or None
        if data.challan_number is not None:
            entry.challan_number = data.challan_number.strip() or None
        if data.expected_quantity is not None:
            entry.expected_quantity = data.expected_quantity
        if data.expected_quantity_unit is not None:
            entry.expected_quantity_unit = data.expected_quantity_unit.value
        if data.expected_bags is not None:
            entry.expected_bags = data.expected_bags
        if data.remarks is not None:
            entry.remarks = data.remarks.strip() or None

        entry.updated_by = user_id
        db.commit()
        db.refresh(entry)
        return entry

    def cancel_inward(
        self, db: Session, entry_id: int, reason: str, user_id: int
    ) -> GateInwardEntry:
        entry = self.get_by_id(db, entry_id)

        if entry.status != "REGISTERED":
            raise ValueError(
                f"Cannot cancel inward entry with status '{entry.status}'. Only 'REGISTERED' entries can be cancelled."
            )

        entry.status = "CANCELLED"
        entry.cancellation_reason = reason.strip()
        entry.cancelled_at = datetime.now(timezone.utc)
        entry.cancelled_by = user_id
        entry.updated_by = user_id

        db.commit()
        db.refresh(entry)
        return entry

    def delete_inward(self, db: Session, identifier: str | int, user_id: int) -> GateInwardEntry:
        entry = self.get_by_token_or_id(db, str(identifier))

        if entry.status not in ("REGISTERED", "CANCELLED"):
            raise ValueError(
                f"Cannot delete inward entry with status '{entry.status}'. Only 'REGISTERED' or 'CANCELLED' entries can be deleted."
            )

        entry.is_deleted = True
        entry.updated_by = user_id

        db.commit()
        return entry

    def get_gate_pass(self, db: Session, identifier: str) -> GatePassOut:
        entry = self.get_by_token_or_id(db, identifier)
        operator_name = None
        if entry.created_by:
            user = db.query(User).filter(User.id == entry.created_by).first()
            if user:
                operator_name = user.full_name

        return GatePassOut(
            gate_token=entry.gate_token,
            mill_name="Kongos Rice Mill",
            procurement_channel=getattr(entry, "procurement_channel", "Government Tender"),
            mandi_name=getattr(entry, "mandi_name", None),
            tender_number=getattr(entry, "tender_number", None),
            unit_price=getattr(entry, "unit_price", None),
            arrival_date_time=entry.arrival_date_time,
            vehicle_number=entry.vehicle_number,
            driver_name=entry.driver_name,
            driver_mobile=entry.driver_mobile,
            transporter_name=entry.transporter_name,
            material_type=entry.material_type,
            source_type=entry.source_type,
            source_name=entry.source_name,
            source_location=entry.source_location,
            reference_number=entry.reference_number,
            challan_number=entry.challan_number,
            expected_quantity=entry.expected_quantity,
            expected_quantity_unit=entry.expected_quantity_unit,
            expected_bags=entry.expected_bags,
            status=entry.status,
            operator_name=operator_name,
            barcode_data=entry.gate_token,
            barcode_image=generate_barcode_base64(entry.gate_token),
        )

    def get_barcode_svg(self, db: Session, identifier: str) -> bytes:
        entry = self.get_by_token_or_id(db, identifier)
        return generate_barcode_svg_bytes(entry.gate_token)

    def verify_and_complete_gate_entry(
        self, db: Session, data: GateGuardVehicleEntryCreate, user_id: int
    ) -> GateGuardVehicleVerifyOut:
        raw_vnum = data.vehicle_number.strip().upper()
        clean_vnum = raw_vnum.replace(" ", "")
        clean_no_hyphen = clean_vnum.replace("-", "")

        # Find the active entry registered at weighbridge
        entry = (
            db.query(GateInwardEntry)
            .filter(
                or_(
                    GateInwardEntry.vehicle_number == clean_vnum,
                    GateInwardEntry.vehicle_number == clean_no_hyphen,
                    func.replace(GateInwardEntry.vehicle_number, "-", "") == clean_no_hyphen,
                    GateInwardEntry.gate_token == clean_vnum,
                ),
                GateInwardEntry.is_deleted.is_(False),
            )
            .order_by(GateInwardEntry.id.desc())
            .first()
        )

        if not entry:
            raise LookupError(
                f"Vehicle '{data.vehicle_number}' is not registered. Please direct the vehicle to Weighbridge Operator for initial registration."
            )

        if entry.status != "WEIGHBRIDGE_REGISTERED":
            if entry.status in ("GATE_ENTRY_COMPLETED", "SUPERVISOR_UPDATED", "WEIGHMENT_GROSS_DONE", "UNLOADING_DONE", "COMPLETED"):
                entry_time_str = entry.gate_entry_date_time.strftime('%Y-%m-%d %H:%M') if entry.gate_entry_date_time else 'prior shift'
                raise ValueError(
                    f"Vehicle '{entry.vehicle_number}' has already completed Gate Entry on {entry_time_str} (Current Status: {entry.status})."
                )
            if entry.status == "CANCELLED":
                raise ValueError(f"Vehicle '{entry.vehicle_number}' registration under token '{entry.gate_token}' was cancelled.")

        # Complete gate entry
        entry.status = "GATE_ENTRY_COMPLETED"
        entry.gate_entry_date_time = datetime.now(timezone.utc)
        entry.gate_verified_by = user_id
        if data.remarks:
            entry.remarks = f"{entry.remarks or ''} | Gate: {data.remarks.strip()}".strip(" |")

        db.commit()
        db.refresh(entry)
        notification_service.notify_roles_safe(
            db,
            roles=["weighbridge", "supervisor"],
            title="Gate Entry Verified",
            body=f"Vehicle {entry.vehicle_number} ({entry.gate_token}) verified at gate.",
            notification_type="GATE_ENTRY",
            data={"gate_token": entry.gate_token, "vehicle_number": entry.vehicle_number, "inward_id": entry.id},
        )

        # Retrieve gross weight from linked weighment record
        gross_wt = None
        weigh_rec = db.query(WeighmentRecord).filter(WeighmentRecord.inward_id == entry.id).first()
        if weigh_rec:
            gross_wt = weigh_rec.gross_weight

        guard_user = db.query(User).filter(User.id == user_id).first()
        guard_name = guard_user.full_name if guard_user else None

        return self._verify_out(db, entry, guard_name_override=guard_name)

    def _find_entry_by_identifier(self, db: Session, identifier: str) -> GateInwardEntry:
        raw = str(identifier).strip()
        clean_id = raw.upper().replace(" ", "")
        clean_no_hyphen = clean_id.replace("-", "")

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

        if raw.isdigit():
            entry = (
                db.query(GateInwardEntry)
                .filter(
                    GateInwardEntry.id == int(raw),
                    GateInwardEntry.is_deleted.is_(False),
                )
                .first()
            )
            if entry:
                return entry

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

        raise LookupError(f"Gate inward entry not found for identifier '{identifier}'.")

    def _verify_out(
        self,
        db: Session,
        entry: GateInwardEntry,
        guard_name_override: str | None = None,
    ) -> GateGuardVehicleVerifyOut:
        gross_wt = None
        weigh_rec = (
            db.query(WeighmentRecord)
            .filter(WeighmentRecord.inward_id == entry.id, WeighmentRecord.is_deleted.is_(False))
            .first()
        )
        if weigh_rec:
            gross_wt = weigh_rec.gross_weight

        guard_name = guard_name_override
        if guard_name is None and entry.gate_verified_by:
            guard_user = db.query(User).filter(User.id == entry.gate_verified_by).first()
            if guard_user:
                guard_name = guard_user.full_name

        return GateGuardVehicleVerifyOut(
            inward_id=entry.id,
            gate_token=entry.gate_token,
            vehicle_number=entry.vehicle_number,
            driver_name=entry.driver_name,
            transporter_name=entry.transporter_name,
            material_type=entry.material_type,
            procurement_channel=entry.procurement_channel,
            gross_weight_kg=gross_wt,
            gate_entry_date_time=entry.gate_entry_date_time,
            status=entry.status,
            remarks=entry.remarks,
            gate_verified_by_name=guard_name,
        )

    def update_gate_entry(
        self,
        db: Session,
        identifier: str,
        data: GateGuardEntryUpdate,
        user_id: int,
    ) -> GateGuardVehicleVerifyOut:
        """
        Edit gate entry verification details.
        Allowed ONLY while status is 'GATE_ENTRY_COMPLETED' (or legacy 'REGISTERED').
        """
        entry = self._find_entry_by_identifier(db, identifier)

        if entry.status not in ("GATE_ENTRY_COMPLETED", "REGISTERED"):
            raise ValueError(
                f"Cannot edit gate entry '{entry.gate_token}': current status is '{entry.status}'. "
                "Editing is only allowed while status is 'GATE_ENTRY_COMPLETED'."
            )

        fields_set = data.model_fields_set

        if "driver_name" in fields_set:
            if not data.driver_name or not data.driver_name.strip():
                raise ValueError("driver_name cannot be empty.")
            entry.driver_name = data.driver_name.strip()

        if "driver_mobile" in fields_set:
            entry.driver_mobile = data.driver_mobile.strip() if data.driver_mobile else ""

        if "transporter_name" in fields_set:
            entry.transporter_name = data.transporter_name.strip() if data.transporter_name else ""

        if "challan_number" in fields_set:
            entry.challan_number = data.challan_number.strip() if data.challan_number else None

        if "gate_entry_date_time" in fields_set:
            if data.gate_entry_date_time is None:
                raise ValueError("gate_entry_date_time cannot be null.")
            entry.gate_entry_date_time = data.gate_entry_date_time

        if "remarks" in fields_set:
            entry.remarks = data.remarks.strip() if data.remarks else None

        entry.updated_by = user_id
        db.commit()
        db.refresh(entry)
        return self._verify_out(db, entry)

    def delete_gate_entry(
        self,
        db: Session,
        identifier: str,
        user_id: int,
        permanent: bool = False,
    ) -> dict:
        """
        Delete or revert a Gate Guard entry.
        - If status == 'GATE_ENTRY_COMPLETED':
            - permanent=False (default): reverts gate verification back to 'WEIGHBRIDGE_REGISTERED'
              (clears gate_entry_date_time and gate_verified_by while keeping weighbridge registration).
            - permanent=True: soft-deletes the GateInwardEntry and linked WeighmentRecord.
        - If status in ('REGISTERED', 'CANCELLED'): soft-deletes the entry cleanly.
        """
        entry = self._find_entry_by_identifier(db, identifier)

        if entry.status not in ("GATE_ENTRY_COMPLETED", "REGISTERED", "CANCELLED"):
            raise ValueError(
                f"Cannot delete gate entry '{entry.gate_token}': current status is '{entry.status}'. "
                "Deletion is only allowed while status is 'GATE_ENTRY_COMPLETED'."
            )

        if entry.status == "GATE_ENTRY_COMPLETED" and not permanent:
            entry.status = "WEIGHBRIDGE_REGISTERED"
            entry.gate_entry_date_time = None
            entry.gate_verified_by = None
            entry.updated_by = user_id
            db.commit()
            return {
                "status": "success",
                "action_taken": "reverted_to_weighbridge_registered",
                "detail": (
                    f"Gate entry verification for '{entry.gate_token}' (Vehicle: {entry.vehicle_number}) "
                    "deleted/reverted. Truck is back in 'WEIGHBRIDGE_REGISTERED' queue."
                ),
                "inward_id": entry.id,
                "gate_token": entry.gate_token,
                "vehicle_number": entry.vehicle_number,
                "current_entry_status": entry.status,
            }

        # Soft-delete inward entry & any linked weighment records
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
        return {
            "status": "success",
            "action_taken": "soft_deleted",
            "detail": f"Gate entry '{entry.gate_token}' (Vehicle: {entry.vehicle_number}) deleted successfully.",
            "inward_id": entry.id,
            "gate_token": entry.gate_token,
            "vehicle_number": entry.vehicle_number,
            "current_entry_status": "DELETED",
        }

    def get_dashboard_summary(
        self,
        db: Session,
        current_user: User,
        target_date: date | None = None,
    ) -> GateGuardDashboardOut:
        """
        Return total truck entries verified by Gate Guard, today's counts, personal counts,
        pending gate verification queue, inside-mill count, procurement breakdown,
        gross weight verified today, and recent gate entries.
        """
        resolved_date = target_date or datetime.now(timezone.utc).date()
        day_start = datetime(
            resolved_date.year, resolved_date.month, resolved_date.day, tzinfo=timezone.utc
        )
        day_end = day_start + timedelta(days=1)

        verified_filter = and_(
            GateInwardEntry.is_deleted.is_(False),
            GateInwardEntry.status != "CANCELLED",
            GateInwardEntry.gate_entry_date_time.is_not(None),
        )
        today_verified_filter = and_(
            verified_filter,
            GateInwardEntry.gate_entry_date_time >= day_start,
            GateInwardEntry.gate_entry_date_time < day_end,
        )

        total_done = db.query(func.count(GateInwardEntry.id)).filter(verified_filter).scalar() or 0
        today_done = db.query(func.count(GateInwardEntry.id)).filter(today_verified_filter).scalar() or 0
        my_total_done = (
            db.query(func.count(GateInwardEntry.id))
            .filter(verified_filter, GateInwardEntry.gate_verified_by == current_user.id)
            .scalar()
            or 0
        )
        my_today_done = (
            db.query(func.count(GateInwardEntry.id))
            .filter(today_verified_filter, GateInwardEntry.gate_verified_by == current_user.id)
            .scalar()
            or 0
        )

        pending_gate_verification_count = (
            db.query(func.count(GateInwardEntry.id))
            .filter(
                GateInwardEntry.status == "WEIGHBRIDGE_REGISTERED",
                GateInwardEntry.is_deleted.is_(False),
            )
            .scalar()
            or 0
        )
        trucks_inside_mill_count = (
            db.query(func.count(GateInwardEntry.id))
            .filter(
                verified_filter,
                GateInwardEntry.status != "COMPLETED",
            )
            .scalar()
            or 0
        )
        completed_exited_trucks_count = (
            db.query(func.count(GateInwardEntry.id))
            .filter(
                verified_filter,
                GateInwardEntry.status == "COMPLETED",
            )
            .scalar()
            or 0
        )
        cancelled_entries_count = (
            db.query(func.count(GateInwardEntry.id))
            .filter(
                GateInwardEntry.status == "CANCELLED",
                GateInwardEntry.is_deleted.is_(False),
            )
            .scalar()
            or 0
        )
        legacy_registered_count = (
            db.query(func.count(GateInwardEntry.id))
            .filter(
                GateInwardEntry.status == "REGISTERED",
                GateInwardEntry.is_deleted.is_(False),
            )
            .scalar()
            or 0
        )

        # Procurement channel breakdown (for verified entries)
        govt_count = (
            db.query(func.count(GateInwardEntry.id))
            .filter(
                verified_filter,
                func.lower(GateInwardEntry.procurement_channel).like("%gov%"),
            )
            .scalar()
            or 0
        )
        private_count = (
            db.query(func.count(GateInwardEntry.id))
            .filter(
                verified_filter,
                func.lower(GateInwardEntry.procurement_channel).like("%private%"),
            )
            .scalar()
            or 0
        )

        # Total gross weight of trucks verified through the gate on target_date
        today_gross_kg_raw = (
            db.query(func.coalesce(func.sum(WeighmentRecord.gross_weight), 0))
            .join(GateInwardEntry, WeighmentRecord.inward_id == GateInwardEntry.id)
            .filter(
                today_verified_filter,
                WeighmentRecord.is_deleted.is_(False),
            )
            .scalar()
        )
        today_gross_kg = round(Decimal(today_gross_kg_raw or 0), 2)
        today_gross_mt = round(today_gross_kg / Decimal("1000"), 3)

        # Recent 5 verified gate entries
        recent_rows = (
            db.query(GateInwardEntry)
            .filter(verified_filter)
            .order_by(GateInwardEntry.gate_entry_date_time.desc())
            .limit(5)
            .all()
        )
        recent_items: list[GateGuardRecentEntryItem] = []
        for entry in recent_rows:
            weigh_rec = (
                db.query(WeighmentRecord)
                .filter(
                    WeighmentRecord.inward_id == entry.id,
                    WeighmentRecord.is_deleted.is_(False),
                )
                .first()
            )
            guard_name = (
                entry.gate_verified_by_user.full_name
                if entry.gate_verified_by_user
                else None
            )
            unloading_rec = (
                db.query(InwardGodownUnloading)
                .filter(
                    InwardGodownUnloading.inward_id == entry.id,
                    InwardGodownUnloading.is_deleted.is_(False),
                )
                .first()
            )
            recent_items.append(
                GateGuardRecentEntryItem(
                    inward_id=entry.id,
                    gate_token=entry.gate_token,
                    vehicle_number=entry.vehicle_number,
                    driver_name=entry.driver_name,
                    material_type=entry.material_type,
                    procurement_channel=entry.procurement_channel,
                    gross_weight_kg=weigh_rec.gross_weight if weigh_rec else None,
                    godown_number=unloading_rec.godown_number if unloading_rec else None,
                    gate_entry_date_time=entry.gate_entry_date_time,
                    status=entry.status,
                    verified_by_name=guard_name,
                )
            )

        godown_snap = godown_service.operational_snapshot(db, day_start, day_end)

        return GateGuardDashboardOut(
            target_date=resolved_date,
            guard_id=current_user.id,
            guard_name=current_user.full_name,
            role=current_user.role.name if current_user.role else "unknown",
            total_gate_entries_done=total_done,
            today_gate_entries_done=today_done,
            my_total_gate_entries_done=my_total_done,
            my_today_gate_entries_done=my_today_done,
            pending_gate_verification_count=pending_gate_verification_count,
            trucks_inside_mill_count=trucks_inside_mill_count,
            completed_exited_trucks_count=completed_exited_trucks_count,
            cancelled_entries_count=cancelled_entries_count,
            legacy_registered_entries_count=legacy_registered_count,
            government_channel_entries_count=govt_count,
            private_channel_entries_count=private_count,
            today_total_gross_weight_kg=today_gross_kg,
            today_total_gross_weight_mt=today_gross_mt,
            pending_godown_unloading_count=godown_snap["pending_godown_unloading_count"],
            godown_unloaded_today_count=godown_snap["godown_unloaded_today_count"],
            godown_stock_summary=[
                GateGuardGodownStockItem(
                    godown_id=g["godown_id"],
                    godown_name=g["godown_name"],
                    available_kg=g["available_kg"],
                    available_bags=g["available_bags"],
                )
                for g in godown_snap["godowns"]
            ],
            recent_gate_entries=recent_items,
        )


gate_inward_service = GateInwardService()

