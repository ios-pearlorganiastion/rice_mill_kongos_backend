from datetime import date
from decimal import Decimal
from typing import Optional

from sqlalchemy.orm import Session

from app.attendance.models import AttendanceShift
from app.auth.models import User
from app.godown.service import godown_service
from app.notifications.service import notification_service
from app.milling.models import (
    MillingBatch,
    MillingBatchInput,
    MillingBatchManpower,
    MillingMachine,
    MillingOutput,
)

VALID_OUTPUT_TYPES = {"HEAD_RICE", "BROKEN_RICE", "HUSK", "BRAN", "DUST"}


def _next_batch_no(db: Session, ref_date: date) -> str:
    dp = ref_date.strftime("%Y%m%d")
    full = f"MB-{dp}-"
    cnt = db.query(MillingBatch).filter(MillingBatch.batch_number.like(f"{full}%")).count()
    return f"{full}{cnt + 1:04d}"


class MillingService:
    def create_machine(self, db: Session, data: dict, user_id: int) -> MillingMachine:
        code = data["code"].strip().upper()
        if db.query(MillingMachine).filter(MillingMachine.code == code).first():
            raise ValueError(f"Machine code '{code}' already exists")
        m = MillingMachine(
            name=data["name"].strip(),
            code=code,
            capacity_tph=Decimal(str(data.get("capacity_tph", 0))).quantize(Decimal("0.01")),
            created_by=user_id,
            updated_by=user_id,
        )
        db.add(m)
        db.commit()
        db.refresh(m)
        return m

    def list_machines(self, db: Session) -> list[MillingMachine]:
        return db.query(MillingMachine).filter(MillingMachine.is_deleted.is_(False)).order_by(MillingMachine.id.asc()).all()

    def create_batch(self, db: Session, data: dict, user_id: int) -> MillingBatch:
        machine = db.query(MillingMachine).filter(MillingMachine.id == data["machine_id"], MillingMachine.is_deleted.is_(False)).first()
        if not machine:
            raise LookupError("Milling machine not found")
        if data.get("shift_id"):
            if not db.query(AttendanceShift).filter(AttendanceShift.id == data["shift_id"]).first():
                raise LookupError("Attendance shift not found")

        b_date = data.get("batch_date") or date.today()
        input_kg = Decimal(str(data["input_paddy_kg"])).quantize(Decimal("0.01"))
        batch = MillingBatch(
            batch_number=_next_batch_no(db, b_date),
            batch_date=b_date,
            machine_id=machine.id,
            shift_id=data.get("shift_id"),
            supervisor_id=data.get("supervisor_id") or user_id,
            input_paddy_kg=input_kg,
            status="RUNNING",
            notes=data.get("notes"),
            created_by=user_id,
            updated_by=user_id,
        )
        db.add(batch)
        db.flush()

        # Consume paddy from Godown strictly in FIFO order
        allocations = godown_service.issue_paddy_fifo(
            db,
            quantity_kg=input_kg,
            variety=data.get("variety"),
            godown_id=data.get("godown_id"),
            issue_date=b_date,
            reference_type="MILLING_BATCH",
            reference_id=batch.id,
            remarks=f"FIFO issue for milling batch {batch.batch_number}",
            user_id=user_id,
            commit=False,
        )
        for alloc in allocations:
            db.add(
                MillingBatchInput(
                    batch_id=batch.id,
                    paddy_lot_id=alloc["paddy_lot_id"],
                    issued_kg=alloc["issued_kg"],
                    created_by=user_id,
                    updated_by=user_id,
                )
            )

        for uid in data.get("manpower_user_ids", []):
            if not db.query(User).filter(User.id == uid).first():
                raise LookupError(f"Manpower user {uid} not found")
            db.add(
                MillingBatchManpower(
                    batch_id=batch.id,
                    user_id=uid,
                    role_in_batch="Operator",
                    created_by=user_id,
                    updated_by=user_id,
                )
            )

        db.commit()
        db.refresh(batch)
        notification_service.notify_roles_safe(
            db,
            roles=["godown_incharge"],
            title="Paddy Issued to Milling",
            body=f"Milling Batch {batch.batch_number} started with {batch.input_paddy_kg} kg FIFO paddy.",
            notification_type="MILLING_STARTED",
            data={"batch_id": batch.id, "batch_number": batch.batch_number},
        )
        return batch

    def complete_batch(self, db: Session, batch_id: int, outputs: list[dict], user_id: int) -> MillingBatch:
        batch = db.query(MillingBatch).filter(MillingBatch.id == batch_id, MillingBatch.is_deleted.is_(False)).first()
        if not batch:
            raise LookupError("Milling batch not found")
        if batch.status == "COMPLETED":
            raise ValueError("Milling batch is already completed")

        total_out = Decimal("0.00")
        head_rice_kg = Decimal("0.00")

        for item in outputs:
            otype = item["output_type"].upper()
            if otype not in VALID_OUTPUT_TYPES:
                raise ValueError(f"Invalid output_type: {otype}")
            qty = Decimal(str(item["quantity_kg"])).quantize(Decimal("0.01"))
            yield_pct = ((qty / batch.input_paddy_kg) * Decimal("100")).quantize(Decimal("0.01"))
            total_out += qty
            if otype == "HEAD_RICE":
                head_rice_kg += qty

            db.add(
                MillingOutput(
                    batch_id=batch.id,
                    output_type=otype,
                    grade=item.get("grade"),
                    quantity_kg=qty,
                    yield_percent=yield_pct,
                    unit_price=Decimal(str(item.get("unit_price", 0))).quantize(Decimal("0.01")),
                    disposition_status=item.get("disposition_status", "STOCK").upper(),
                    notes=item.get("notes"),
                    created_by=user_id,
                    updated_by=user_id,
                )
            )

        if total_out > batch.input_paddy_kg:
            raise ValueError(f"Total output {total_out} kg cannot exceed input paddy {batch.input_paddy_kg} kg")

        batch.total_output_kg = total_out.quantize(Decimal("0.01"))
        batch.head_rice_recovery_percent = ((head_rice_kg / batch.input_paddy_kg) * Decimal("100")).quantize(Decimal("0.01"))
        batch.status = "COMPLETED"
        batch.updated_by = user_id

        db.commit()
        db.refresh(batch)
        notification_service.notify_roles_safe(
            db,
            roles=["packaging", "supervisor"],
            title="Milling Batch Completed",
            body=f"Batch {batch.batch_number} completed. Head Rice recovery: {batch.head_rice_recovery_percent}%. Ready for packing.",
            notification_type="MILLING_COMPLETED",
            data={"batch_id": batch.id, "batch_number": batch.batch_number},
        )
        return batch

    def list_batches(
        self,
        db: Session,
        machine_id: Optional[int] = None,
        shift_id: Optional[int] = None,
        status: Optional[str] = None,
    ) -> list[MillingBatch]:
        q = db.query(MillingBatch).filter(MillingBatch.is_deleted.is_(False))
        if machine_id:
            q = q.filter(MillingBatch.machine_id == machine_id)
        if shift_id:
            q = q.filter(MillingBatch.shift_id == shift_id)
        if status:
            q = q.filter(MillingBatch.status == status.upper())
        return q.order_by(MillingBatch.batch_date.desc(), MillingBatch.id.desc()).all()

    def list_output_stock(
        self,
        db: Session,
        output_type: Optional[str] = None,
        available_only: bool = True,
    ) -> list[dict]:
        q = (
            db.query(MillingOutput, MillingBatch)
            .join(MillingBatch, MillingOutput.batch_id == MillingBatch.id)
            .filter(MillingBatch.is_deleted.is_(False), MillingBatch.status == "COMPLETED")
        )
        if output_type:
            q = q.filter(MillingOutput.output_type == output_type.upper())
        rows = q.order_by(MillingBatch.batch_date.asc(), MillingOutput.id.asc()).all()
        out = []
        for mo, mb in rows:
            avail = (mo.quantity_kg - (mo.packed_kg or Decimal("0.00"))).quantize(Decimal("0.01"))
            if available_only and avail <= Decimal("0.00"):
                continue
            out.append(
                {
                    "output_id": mo.id,
                    "batch_id": mb.id,
                    "batch_number": mb.batch_number,
                    "batch_date": mb.batch_date,
                    "output_type": mo.output_type,
                    "grade": mo.grade,
                    "quantity_kg": mo.quantity_kg,
                    "packed_kg": mo.packed_kg or Decimal("0.00"),
                    "available_kg": avail,
                    "disposition_status": mo.disposition_status,
                }
            )
        return out

    def production_summary(
        self,
        db: Session,
        *,
        from_date: Optional[date] = None,
        to_date: Optional[date] = None,
        machine_id: Optional[int] = None,
        shift_id: Optional[int] = None,
    ) -> dict:
        q = db.query(MillingBatch).filter(MillingBatch.is_deleted.is_(False), MillingBatch.status == "COMPLETED")
        if from_date:
            q = q.filter(MillingBatch.batch_date >= from_date)
        if to_date:
            q = q.filter(MillingBatch.batch_date <= to_date)
        if machine_id:
            q = q.filter(MillingBatch.machine_id == machine_id)
        if shift_id:
            q = q.filter(MillingBatch.shift_id == shift_id)
        batches = q.all()

        shift_names = {s.id: s.name for s in db.query(AttendanceShift).all()}
        machine_groups: dict[int, dict] = {}
        shift_groups: dict[Optional[int], dict] = {}
        tot_in = Decimal("0.00")
        tot_out = Decimal("0.00")
        tot_head = Decimal("0.00")

        def _init_group(gid, gname):
            return {
                "group_id": gid,
                "group_name": gname,
                "batches_count": 0,
                "total_input_kg": Decimal("0.00"),
                "total_output_kg": Decimal("0.00"),
                "head_rice_kg": Decimal("0.00"),
                "broken_rice_kg": Decimal("0.00"),
                "husk_kg": Decimal("0.00"),
                "bran_kg": Decimal("0.00"),
                "dust_kg": Decimal("0.00"),
            }

        def _add_to_group(grp, b):
            grp["batches_count"] += 1
            grp["total_input_kg"] += b.input_paddy_kg
            grp["total_output_kg"] += b.total_output_kg
            for o in b.outputs:
                if o.output_type == "HEAD_RICE":
                    grp["head_rice_kg"] += o.quantity_kg
                elif o.output_type == "BROKEN_RICE":
                    grp["broken_rice_kg"] += o.quantity_kg
                elif o.output_type == "HUSK":
                    grp["husk_kg"] += o.quantity_kg
                elif o.output_type == "BRAN":
                    grp["bran_kg"] += o.quantity_kg
                elif o.output_type == "DUST":
                    grp["dust_kg"] += o.quantity_kg

        for b in batches:
            tot_in += b.input_paddy_kg
            tot_out += b.total_output_kg
            for o in b.outputs:
                if o.output_type == "HEAD_RICE":
                    tot_head += o.quantity_kg

            if b.machine_id not in machine_groups:
                mname = b.machine.name if b.machine else f"Machine #{b.machine_id}"
                machine_groups[b.machine_id] = _init_group(b.machine_id, mname)
            _add_to_group(machine_groups[b.machine_id], b)

            sid = b.shift_id
            if sid not in shift_groups:
                sname = shift_names.get(sid, "Shift-Free") if sid else "Shift-Free"
                shift_groups[sid] = _init_group(sid, sname)
            _add_to_group(shift_groups[sid], b)

        def _finalize(grps):
            res = []
            for g in grps.values():
                rec = ((g["head_rice_kg"] / g["total_input_kg"]) * Decimal("100")).quantize(Decimal("0.01")) if g["total_input_kg"] > 0 else Decimal("0.00")
                res.append(
                    {
                        "group_id": g["group_id"],
                        "group_name": g["group_name"],
                        "batches_count": g["batches_count"],
                        "total_input_kg": g["total_input_kg"].quantize(Decimal("0.01")),
                        "total_output_kg": g["total_output_kg"].quantize(Decimal("0.01")),
                        "avg_head_rice_recovery_percent": rec,
                        "head_rice_kg": g["head_rice_kg"].quantize(Decimal("0.01")),
                        "broken_rice_kg": g["broken_rice_kg"].quantize(Decimal("0.01")),
                        "husk_kg": g["husk_kg"].quantize(Decimal("0.01")),
                        "bran_kg": g["bran_kg"].quantize(Decimal("0.01")),
                        "dust_kg": g["dust_kg"].quantize(Decimal("0.01")),
                    }
                )
            return res

        overall_rec = ((tot_head / tot_in) * Decimal("100")).quantize(Decimal("0.01")) if tot_in > 0 else Decimal("0.00")
        return {
            "from_date": from_date,
            "to_date": to_date,
            "total_batches": len(batches),
            "total_input_kg": tot_in.quantize(Decimal("0.01")),
            "total_output_kg": tot_out.quantize(Decimal("0.01")),
            "overall_head_rice_recovery_percent": overall_rec,
            "by_machine": _finalize(machine_groups),
            "by_shift": _finalize(shift_groups),
        }


milling_service = MillingService()
