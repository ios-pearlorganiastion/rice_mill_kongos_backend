from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.godown.models import Godown, GodownStockMovement, PaddyLot
from app.notifications.service import notification_service
from app.staff.inward.models import InwardGodownUnloading, InwardInvoice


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

    def _check_godown_capacity(self, db: Session, godown: Godown, incoming_kg: Decimal) -> None:
        if godown.capacity_kg and godown.capacity_kg > Decimal("0.00"):
            current_kg = db.query(func.coalesce(func.sum(PaddyLot.available_kg), 0)).filter(
                PaddyLot.godown_id == godown.id,
                PaddyLot.is_deleted.is_(False),
                PaddyLot.available_kg > Decimal("0.00"),
            ).scalar() or Decimal("0.00")
            if (Decimal(str(current_kg)) + incoming_kg) > godown.capacity_kg:
                raise ValueError(
                    f"Godown '{godown.name}' capacity ({godown.capacity_kg} kg) exceeded: "
                    f"current {current_kg} kg + incoming {incoming_kg} kg"
                )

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
        bags_count: int = 0,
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
            bags_count=max(0, int(bags_count)),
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

    def create_paddy_lot(self, db: Session, data: dict, user_id: int, *, commit: bool = True) -> PaddyLot:
        godown = db.query(Godown).filter(Godown.id == data["godown_id"], Godown.is_deleted.is_(False)).first()
        if not godown:
            raise LookupError("Godown not found")

        qty = data.get("initial_kg")
        bags = int(data.get("initial_bags") or 0)
        moisture = data.get("moisture_percent")
        inward_id = data.get("inward_id")
        inward_invoice_id = data.get("inward_invoice_id")

        if inward_invoice_id:
            existing_lot = (
                db.query(PaddyLot)
                .filter(PaddyLot.inward_invoice_id == inward_invoice_id, PaddyLot.is_deleted.is_(False))
                .first()
            )
            if existing_lot:
                raise ValueError(f"InwardInvoice {inward_invoice_id} is already stocked in lot {existing_lot.lot_number}")
            inv = db.query(InwardInvoice).filter(InwardInvoice.id == inward_invoice_id).first()
            if not inv:
                raise LookupError(f"InwardInvoice {inward_invoice_id} not found")
            if inward_id is None:
                inward_id = inv.inward_id
            if qty is None and inv.net_weight_kg:
                qty = Decimal(str(inv.net_weight_kg))
            if moisture is None and inv.avg_moisture_percent is not None:
                moisture = Decimal(str(inv.avg_moisture_percent))
            if bags == 0 and inward_id:
                unloading = db.query(InwardGodownUnloading).filter(InwardGodownUnloading.inward_id == inward_id).first()
                if unloading and unloading.total_bags:
                    bags = int(unloading.total_bags)

        if qty is None or Decimal(str(qty)) <= Decimal("0.00"):
            raise ValueError("initial_kg must be greater than zero")

        qty_dec = Decimal(str(qty)).quantize(Decimal("0.01"))
        self._check_godown_capacity(db, godown, qty_dec)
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
            initial_bags=bags,
            available_bags=bags,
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
            bags_count=bags,
            balance_after_kg=qty_dec,
            reference_type="INWARD_INVOICE" if inward_invoice_id else "PADDY_LOT",
            reference_id=inward_invoice_id or lot.id,
            remarks=data.get("notes") or f"Inward lot {lot.lot_number}",
            user_id=user_id,
        )
        if commit:
            db.commit()
            db.refresh(lot)
        else:
            db.flush()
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
        self._check_godown_capacity(db, target, qty)

        bags = int(data.get("bags_count") or 0)
        if bags == 0 and lot.available_bags > 0 and lot.available_kg > 0:
            bags = int(round((qty / lot.available_kg) * lot.available_bags))
        if bags > lot.available_bags:
            bags = lot.available_bags

        t_date = data.get("transfer_date") or date.today()
        lot.available_kg = (lot.available_kg - qty).quantize(Decimal("0.01"))
        lot.available_bags = max(0, lot.available_bags - bags)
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
            bags_count=bags,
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
            inward_invoice_id=None,  # Keep inward_invoice_id unique on origin lot
            variety=lot.variety,
            moisture_percent=lot.moisture_percent,
            initial_kg=qty,
            available_kg=qty,
            initial_bags=bags,
            available_bags=bags,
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
            bags_count=bags,
            balance_after_kg=qty,
            reference_type="GODOWN_TRANSFER",
            reference_id=lot.id,
            remarks=data.get("remarks") or f"Received from lot {lot.lot_number}",
            user_id=user_id,
        )
        db.commit()
        db.refresh(new_lot)
        notification_service.notify_roles_safe(
            db,
            roles=["godown_incharge", "supervisor"],
            title="Inter-Godown Stock Transfer",
            body=f"Transferred {qty} kg ({bags} bags) from {lot.lot_number} to {target.name} ({new_lot.lot_number}).",
            notification_type="GODOWN_TRANSFER",
            data={"lot_id": new_lot.id, "lot_number": new_lot.lot_number, "target_godown_id": target.id},
        )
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

        lots = q.order_by(PaddyLot.received_date.asc(), PaddyLot.id.asc()).with_for_update().all()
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
            take_bags = 0
            if lot.available_bags > 0 and lot.available_kg > 0:
                take_bags = lot.available_bags if take >= lot.available_kg else min(lot.available_bags, int(round((take / lot.available_kg) * lot.available_bags)))
            lot.available_kg = (lot.available_kg - take).quantize(Decimal("0.01"))
            lot.available_bags = max(0, lot.available_bags - take_bags)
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
                bags_count=take_bags,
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
            avail, bags, cnt = db.query(
                func.coalesce(func.sum(PaddyLot.available_kg), 0),
                func.coalesce(func.sum(PaddyLot.available_bags), 0),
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
                    "available_bags": int(bags or 0),
                    "active_lots": int(cnt),
                }
            )
        return out

    def godown_to_machine_analytics(
        self,
        db: Session,
        *,
        period: str = "daily",
        godown_id: Optional[int] = None,
        from_date: Optional[date] = None,
        to_date: Optional[date] = None,
    ) -> list[dict]:
        from app.milling.models import MillingBatch, MillingMachine

        p_mode = period.lower()
        if p_mode not in {"daily", "weekly", "monthly"}:
            raise ValueError("period must be daily, weekly, or monthly")

        def _label(d: date) -> str:
            if p_mode == "daily":
                return d.isoformat()
            if p_mode == "weekly":
                iso = d.isocalendar()
                return f"{iso.year}-W{iso.week:02d}"
            return f"{d.year}-{d.month:02d}"

        q = db.query(GodownStockMovement).filter(
            GodownStockMovement.is_deleted.is_(False),
            GodownStockMovement.movement_type.in_(["INWARD", "MILL_ISSUE"]),
        )
        if godown_id:
            q = q.filter(GodownStockMovement.godown_id == godown_id)
        if from_date:
            q = q.filter(GodownStockMovement.movement_date >= from_date)
        if to_date:
            q = q.filter(GodownStockMovement.movement_date <= to_date)
        movements = q.all()

        godown_names = {g.id: g.name for g in db.query(Godown).all()}
        batches = {b.id: b for b in db.query(MillingBatch).all()}
        machines = {m.id: m.name for m in db.query(MillingMachine).all()}

        buckets: dict[tuple[str, int], dict] = {}
        for mv in movements:
            lbl = _label(mv.movement_date)
            key = (lbl, mv.godown_id)
            if key not in buckets:
                buckets[key] = {
                    "period_label": lbl,
                    "godown_id": mv.godown_id,
                    "godown_name": godown_names.get(mv.godown_id, f"Godown #{mv.godown_id}"),
                    "received_kg": Decimal("0.00"),
                    "received_bags": 0,
                    "issued_to_mill_kg": Decimal("0.00"),
                    "issued_to_mill_bags": 0,
                    "_machines": {},
                }
            b = buckets[key]
            if mv.movement_type == "INWARD":
                b["received_kg"] = (b["received_kg"] + mv.quantity_kg).quantize(Decimal("0.01"))
                b["received_bags"] += mv.bags_count
            elif mv.movement_type == "MILL_ISSUE":
                b["issued_to_mill_kg"] = (b["issued_to_mill_kg"] + mv.quantity_kg).quantize(Decimal("0.01"))
                b["issued_to_mill_bags"] += mv.bags_count
                if mv.reference_type == "MILLING_BATCH" and mv.reference_id in batches:
                    mb = batches[mv.reference_id]
                    mid = mb.machine_id
                    if mid not in b["_machines"]:
                        b["_machines"][mid] = {
                            "machine_id": mid,
                            "machine_name": machines.get(mid, f"Machine #{mid}"),
                            "issued_kg": Decimal("0.00"),
                            "_batches": set(),
                        }
                    b["_machines"][mid]["issued_kg"] = (b["_machines"][mid]["issued_kg"] + mv.quantity_kg).quantize(Decimal("0.01"))
                    b["_machines"][mid]["_batches"].add(mb.id)

        result = []
        for _, row in sorted(buckets.items(), key=lambda x: (x[0][0], x[0][1]), reverse=True):
            by_machine = [
                {
                    "machine_id": m["machine_id"],
                    "machine_name": m["machine_name"],
                    "issued_kg": m["issued_kg"],
                    "batches_count": len(m["_batches"]),
                }
                for m in row["_machines"].values()
            ]
            result.append(
                {
                    "period_label": row["period_label"],
                    "godown_id": row["godown_id"],
                    "godown_name": row["godown_name"],
                    "received_kg": row["received_kg"],
                    "received_bags": row["received_bags"],
                    "issued_to_mill_kg": row["issued_to_mill_kg"],
                    "issued_to_mill_bags": row["issued_to_mill_bags"],
                    "by_machine": by_machine,
                }
            )
        return result

    def operational_snapshot(self, db: Session, day_start: datetime, day_end: datetime) -> dict:
        """Shared raw-paddy godown stock and unloading snapshot for operational dashboards."""
        from app.staff.gate_guard.models import GateInwardEntry

        godowns = (
            db.query(Godown)
            .filter(Godown.is_deleted.is_(False), Godown.is_active.is_(True), Godown.godown_type == "RAW_PADDY")
            .order_by(Godown.id.asc())
            .all()
        )
        stock_rows = []
        total_kg = Decimal("0.00")
        total_bags = 0
        for g in godowns:
            agg = (
                db.query(
                    func.coalesce(func.sum(PaddyLot.available_kg), 0),
                    func.coalesce(func.sum(PaddyLot.available_bags), 0),
                )
                .filter(
                    PaddyLot.godown_id == g.id,
                    PaddyLot.is_deleted.is_(False),
                    PaddyLot.available_kg > Decimal("0.00"),
                )
                .first()
            )
            g_kg = Decimal(str(agg[0] or 0)).quantize(Decimal("0.01"))
            g_bags = int(agg[1] or 0)
            total_kg += g_kg
            total_bags += g_bags
            stock_rows.append(
                {
                    "godown_id": g.id,
                    "godown_name": g.name,
                    "capacity_kg": Decimal(str(g.capacity_kg or 0)).quantize(Decimal("0.01")),
                    "available_kg": g_kg,
                    "available_bags": g_bags,
                }
            )

        unloaded_ids = [
            r[0]
            for r in db.query(InwardGodownUnloading.inward_id)
            .filter(InwardGodownUnloading.is_deleted.is_(False))
            .all()
        ]
        pending_q = db.query(func.count(GateInwardEntry.id)).filter(
            GateInwardEntry.is_deleted.is_(False),
            GateInwardEntry.status.notin_(["CANCELLED", "COMPLETED"]),
        )
        if unloaded_ids:
            pending_q = pending_q.filter(GateInwardEntry.id.notin_(unloaded_ids))
        pending_unloading = pending_q.scalar() or 0

        unloaded_today = (
            db.query(func.count(InwardGodownUnloading.id))
            .filter(
                InwardGodownUnloading.is_deleted.is_(False),
                InwardGodownUnloading.unloaded_at >= day_start,
                InwardGodownUnloading.unloaded_at < day_end,
            )
            .scalar()
            or 0
        )
        return {
            "pending_godown_unloading_count": int(pending_unloading),
            "godown_unloaded_today_count": int(unloaded_today),
            "total_raw_paddy_available_kg": total_kg.quantize(Decimal("0.01")),
            "total_raw_paddy_available_bags": total_bags,
            "godowns": stock_rows,
        }


godown_service = GodownService()
