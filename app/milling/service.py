from datetime import date
from decimal import Decimal
from typing import Optional

from sqlalchemy.orm import Session

from app.attendance.models import AttendanceShift
from app.auth.models import User
from app.godown.service import godown_service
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


milling_service = MillingService()
