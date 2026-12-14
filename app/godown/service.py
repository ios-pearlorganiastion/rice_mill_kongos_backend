from datetime import date
from decimal import Decimal
from typing import Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.godown.models import Godown, GodownStockMovement, PaddyLot
from app.staff.inward.models import InwardInvoice


def _next_num(db: Session, model, col: str, prefix: str, ref_date: date) -> str:
    dp = ref_date.strftime("%Y%m%d")
    full = f"{prefix}-{dp}-"
    cnt = db.query(model).filter(getattr(model, col).like(f"{full}%")).count()
    return f"{full}{cnt + 1:04d}"


class GodownService:
    def create_godown(self, db: Session, data: dict, user_id: int) -> Godown:
        code = data["code"].strip().upper()
        if db.query(Godown).filter(Godown.code == code).first():
            raise ValueError(f"Godown code '{code}' already exists")
        g = Godown(
            name=data["name"].strip(),
            code=code,
            godown_type=data.get("godown_type", "RAW_PADDY").upper(),
            capacity_kg=Decimal(str(data.get("capacity_kg", 0))).quantize(Decimal("0.01")),
            location=data.get("location"),
            incharge_user_id=data.get("incharge_user_id"),
            created_by=user_id,
            updated_by=user_id,
        )
        db.add(g)
        db.commit()
        db.refresh(g)
        return g

    def list_godowns(self, db: Session, godown_type: Optional[str] = None) -> list[Godown]:
        q = db.query(Godown).filter(Godown.is_deleted.is_(False))
        if godown_type:
            q = q.filter(Godown.godown_type == godown_type.upper())
        return q.order_by(Godown.id.asc()).all()

    def _record_movement(
        self,
        db: Session,
        *,
        movement_date: date,
        movement_type: str,
        direction: str,
        godown_id: int,
        paddy_lot_id: int,
        quantity_kg: Decimal,
        balance_after_kg: Decimal,
        reference_type: Optional[str],
        reference_id: Optional[int],
        remarks: Optional[str],
        user_id: int,
    ) -> GodownStockMovement:
        mv = GodownStockMovement(
            movement_number=_next_num(db, GodownStockMovement, "movement_number", "GSM", movement_date),
            movement_date=movement_date,
            movement_type=movement_type,
            direction=direction,
            godown_id=godown_id,
            paddy_lot_id=paddy_lot_id,
            quantity_kg=quantity_kg.quantize(Decimal("0.01")),
            balance_after_kg=balance_after_kg.quantize(Decimal("0.01")),
            reference_type=reference_type,
            reference_id=reference_id,
            remarks=remarks,
            created_by=user_id,
            updated_by=user_id,
        )
        db.add(mv)
        db.flush()
        return mv

    def create_paddy_lot(self, db: Session, data: dict, user_id: int) -> PaddyLot:
        godown = db.query(Godown).filter(Godown.id == data["godown_id"], Godown.is_deleted.is_(False)).first()
        if not godown:
            raise LookupError("Godown not found")

        qty = data.get("initial_kg")
        moisture = data.get("moisture_percent")
        inward_id = data.get("inward_id")
        inward_invoice_id = data.get("inward_invoice_id")

        if inward_invoice_id:
            inv = db.query(InwardInvoice).filter(InwardInvoice.id == inward_invoice_id).first()
            if not inv:
                raise LookupError(f"InwardInvoice {inward_invoice_id} not found")
            if inward_id is None:
                inward_id = inv.inward_id
            if qty is None and inv.net_weight_kg:
                qty = Decimal(str(inv.net_weight_kg))
            if moisture is None and inv.avg_moisture_percent is not None:
                moisture = Decimal(str(inv.avg_moisture_percent))

        if qty is None or Decimal(str(qty)) <= Decimal("0.00"):
            raise ValueError("initial_kg must be greater than zero")

        qty_dec = Decimal(str(qty)).quantize(Decimal("0.01"))
        rec_date = data.get("received_date") or date.today()
        lot = PaddyLot(
            lot_number=_next_num(db, PaddyLot, "lot_number", "LOT", rec_date),
            godown_id=godown.id,
            inward_id=inward_id,
            inward_invoice_id=inward_invoice_id,
            variety=data.get("variety") or "Standard Paddy",
            moisture_percent=Decimal(str(moisture)).quantize(Decimal("0.01")) if moisture is not None else None,
            initial_kg=qty_dec,
            available_kg=qty_dec,
            received_date=rec_date,
            status="AVAILABLE",
            notes=data.get("notes"),
            created_by=user_id,
            updated_by=user_id,
        )
        db.add(lot)
        db.flush()

        self._record_movement(
            db,
            movement_date=rec_date,
            movement_type="INWARD",
            direction="IN",
            godown_id=godown.id,
            paddy_lot_id=lot.id,
            quantity_kg=qty_dec,
            balance_after_kg=qty_dec,
            reference_type="INWARD_INVOICE" if inward_invoice_id else "PADDY_LOT",
            reference_id=inward_invoice_id or lot.id,
            remarks=data.get("notes") or f"Inward lot {lot.lot_number}",
            user_id=user_id,
        )
        db.commit()
        db.refresh(lot)
        return lot

    def list_lots(
        self,
        db: Session,
        godown_id: Optional[int] = None,
        status: Optional[str] = None,
        milling_queue_only: bool = False,
    ) -> list[PaddyLot]:
        q = db.query(PaddyLot).filter(PaddyLot.is_deleted.is_(False))
        if godown_id:
            q = q.filter(PaddyLot.godown_id == godown_id)
        if status:
            q = q.filter(PaddyLot.status == status.upper())
        if milling_queue_only:
            q = q.filter(PaddyLot.available_kg > Decimal("0.00"), PaddyLot.status.in_(["AVAILABLE", "PARTIAL"]))
        return q.order_by(PaddyLot.received_date.asc(), PaddyLot.id.asc()).all()

    def transfer_stock(self, db: Session, data: dict, user_id: int) -> PaddyLot:
        lot = db.query(PaddyLot).filter(PaddyLot.id == data["paddy_lot_id"], PaddyLot.is_deleted.is_(False)).first()
        if not lot:
            raise LookupError("Source paddy lot not found")
        target = db.query(Godown).filter(Godown.id == data["target_godown_id"], Godown.is_deleted.is_(False)).first()
        if not target:
            raise LookupError("Target godown not found")
        if target.id == lot.godown_id:
            raise ValueError("Target godown must differ from source godown")

        qty = Decimal(str(data["quantity_kg"])).quantize(Decimal("0.01"))
        if qty > lot.available_kg:
            raise ValueError(f"Transfer quantity {qty} exceeds available lot stock {lot.available_kg}")

        t_date = data.get("transfer_date") or date.today()
        lot.available_kg = (lot.available_kg - qty).quantize(Decimal("0.01"))
        lot.status = "EXHAUSTED" if lot.available_kg == Decimal("0.00") else "PARTIAL"
        lot.updated_by = user_id

        self._record_movement(
            db,
            movement_date=t_date,
            movement_type="TRANSFER_OUT",
            direction="OUT",
            godown_id=lot.godown_id,
            paddy_lot_id=lot.id,
            quantity_kg=qty,
            balance_after_kg=lot.available_kg,
            reference_type="GODOWN_TRANSFER",
            reference_id=target.id,
            remarks=data.get("remarks") or f"Transferred to {target.name}",
            user_id=user_id,
        )

        new_lot = PaddyLot(
            lot_number=_next_num(db, PaddyLot, "lot_number", "LOT", t_date),
            godown_id=target.id,
            inward_id=lot.inward_id,
            inward_invoice_id=lot.inward_invoice_id,
            variety=lot.variety,
            moisture_percent=lot.moisture_percent,
            initial_kg=qty,
            available_kg=qty,
            received_date=lot.received_date,  # Preserve original FIFO date!
            status="AVAILABLE",
            notes=f"Transferred from lot {lot.lot_number}",
            created_by=user_id,
            updated_by=user_id,
        )
        db.add(new_lot)
        db.flush()

        self._record_movement(
            db,
            movement_date=t_date,
            movement_type="TRANSFER_IN",
            direction="IN",
            godown_id=target.id,
            paddy_lot_id=new_lot.id,
            quantity_kg=qty,
            balance_after_kg=qty,
            reference_type="GODOWN_TRANSFER",
            reference_id=lot.id,
            remarks=data.get("remarks") or f"Received from lot {lot.lot_number}",
            user_id=user_id,
        )
        db.commit()
        db.refresh(new_lot)
        return new_lot

    def adjust_stock(self, db: Session, data: dict, user_id: int) -> PaddyLot:
        lot = db.query(PaddyLot).filter(PaddyLot.id == data["paddy_lot_id"], PaddyLot.is_deleted.is_(False)).first()
        if not lot:
            raise LookupError("Paddy lot not found")
        adj = Decimal(str(data["adjustment_kg"])).quantize(Decimal("0.01"))
        if adj == Decimal("0.00"):
            raise ValueError("adjustment_kg cannot be zero")
        new_bal = (lot.available_kg + adj).quantize(Decimal("0.01"))
        if new_bal < Decimal("0.00"):
            raise ValueError(f"Adjustment would make stock negative ({new_bal})")

        lot.available_kg = new_bal
        lot.status = "EXHAUSTED" if new_bal == Decimal("0.00") else ("AVAILABLE" if new_bal >= lot.initial_kg else "PARTIAL")
        lot.updated_by = user_id

        self._record_movement(
            db,
            movement_date=data.get("adjustment_date") or date.today(),
            movement_type="ADJUSTMENT",
            direction="IN" if adj > 0 else "OUT",
            godown_id=lot.godown_id,
            paddy_lot_id=lot.id,
            quantity_kg=abs(adj),
            balance_after_kg=new_bal,
            reference_type="STOCK_ADJUSTMENT",
            reference_id=lot.id,
            remarks=data["remarks"],
            user_id=user_id,
        )
        db.commit()
        db.refresh(lot)
        return lot

    def issue_paddy_fifo(
        self,
        db: Session,
        *,
        quantity_kg: Decimal,
        variety: Optional[str] = None,
        godown_id: Optional[int] = None,
        issue_date: Optional[date] = None,
        reference_type: str = "MILL_ISSUE",
        reference_id: Optional[int] = None,
        remarks: Optional[str] = None,
        user_id: int = 1,
        commit: bool = True,
    ) -> list[dict]:
        needed = Decimal(str(quantity_kg)).quantize(Decimal("0.01"))
        if needed <= Decimal("0.00"):
            raise ValueError("quantity_kg must be greater than zero")

        q = db.query(PaddyLot).filter(
            PaddyLot.is_deleted.is_(False),
            PaddyLot.available_kg > Decimal("0.00"),
            PaddyLot.status.in_(["AVAILABLE", "PARTIAL"]),
        )
        if godown_id:
            q = q.filter(PaddyLot.godown_id == godown_id)
        if variety:
            q = q.filter(PaddyLot.variety.ilike(variety.strip()))

        lots = q.order_by(PaddyLot.received_date.asc(), PaddyLot.id.asc()).all()
        total_avail = sum((l.available_kg for l in lots), Decimal("0.00"))
        if total_avail < needed:
            raise ValueError(f"Insufficient paddy stock: requested {needed} kg, available {total_avail} kg")

        i_date = issue_date or date.today()
        allocations = []
        remaining = needed
        for lot in lots:
            if remaining <= Decimal("0.00"):
                break
            take = min(lot.available_kg, remaining).quantize(Decimal("0.01"))
            lot.available_kg = (lot.available_kg - take).quantize(Decimal("0.01"))
            lot.status = "EXHAUSTED" if lot.available_kg == Decimal("0.00") else "PARTIAL"
            lot.updated_by = user_id
            remaining = (remaining - take).quantize(Decimal("0.01"))

            self._record_movement(
                db,
                movement_date=i_date,
                movement_type="MILL_ISSUE",
                direction="OUT",
                godown_id=lot.godown_id,
                paddy_lot_id=lot.id,
                quantity_kg=take,
                balance_after_kg=lot.available_kg,
                reference_type=reference_type,
                reference_id=reference_id,
                remarks=remarks or f"FIFO issue for {reference_type}",
                user_id=user_id,
            )
            allocations.append(
                {
                    "paddy_lot_id": lot.id,
                    "lot_number": lot.lot_number,
                    "godown_id": lot.godown_id,
                    "issued_kg": take,
                    "remaining_lot_kg": lot.available_kg,
                }
            )

        if commit:
            db.commit()
        else:
            db.flush()
        return allocations

    def list_movements(self, db: Session, paddy_lot_id: Optional[int] = None, godown_id: Optional[int] = None) -> list[GodownStockMovement]:
        q = db.query(GodownStockMovement).filter(GodownStockMovement.is_deleted.is_(False))
        if paddy_lot_id:
            q = q.filter(GodownStockMovement.paddy_lot_id == paddy_lot_id)
        if godown_id:
            q = q.filter(GodownStockMovement.godown_id == godown_id)
        return q.order_by(GodownStockMovement.movement_date.desc(), GodownStockMovement.id.desc()).all()

    def stock_summary(self, db: Session) -> list[dict]:
        godowns = self.list_godowns(db)
        out = []
        for g in godowns:
            avail, cnt = db.query(
                func.coalesce(func.sum(PaddyLot.available_kg), 0),
                func.count(PaddyLot.id),
            ).filter(
                PaddyLot.godown_id == g.id,
                PaddyLot.is_deleted.is_(False),
                PaddyLot.available_kg > Decimal("0.00"),
            ).one()
            out.append(
                {
                    "godown_id": g.id,
                    "godown_name": g.name,
                    "godown_code": g.code,
                    "godown_type": g.godown_type,
                    "capacity_kg": g.capacity_kg,
                    "available_kg": Decimal(str(avail)).quantize(Decimal("0.01")),
                    "active_lots": int(cnt),
                }
            )
        return out


godown_service = GodownService()
