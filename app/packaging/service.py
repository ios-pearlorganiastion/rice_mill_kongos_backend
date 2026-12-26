from datetime import date
from decimal import Decimal
from typing import Optional

from sqlalchemy.orm import Session

from app.godown.models import Godown
from app.milling.models import MillingBatch, MillingOutput
from app.notifications.service import notification_service
from app.packaging.models import (
    FinishedGoodsItem,
    FinishedStockBatch,
    FinishedStockMovement,
    PackagingType,
    RiceBrand,
    RiceGrade,
)

DEFAULT_PACKAGING_TYPES = [
    ("PP_BAG", "PP Bag", Decimal("50.00"), False),
    ("JUTE_BAG", "Jute Bag", Decimal("50.00"), False),
    ("GOVT_BAG", "Government Bag", Decimal("50.00"), False),
    ("LOOSE", "Loose", Decimal("0.00"), True),
    ("PACK_20KG", "20 kg", Decimal("20.00"), False),
    ("CHAR_50KG", "50 kg Char", Decimal("50.00"), False),
    ("PACK_50KG", "50 kg packing", Decimal("50.00"), False),
]


def _next_num(db: Session, model, col: str, prefix: str, ref_date: date) -> str:
    dp = ref_date.strftime("%Y%m%d")
    full = f"{prefix}-{dp}-"
    cnt = db.query(model).filter(getattr(model, col).like(f"{full}%")).count()
    return f"{full}{cnt + 1:04d}"


class PackagingService:
    def ensure_default_packaging_types(self, db: Session) -> None:
        existing = {row[0] for row in db.query(PackagingType.code).all()}
        added = False
        for code, name, wt, is_loose in DEFAULT_PACKAGING_TYPES:
            if code not in existing:
                db.add(PackagingType(code=code, name=name, bag_weight_kg=wt, is_loose=is_loose, is_active=True))
                added = True
        if added:
            db.flush()

    def create_brand(self, db: Session, data: dict, user_id: int) -> RiceBrand:
        code = data["code"].strip().upper()
        if db.query(RiceBrand).filter(RiceBrand.code == code).first():
            raise ValueError(f"Brand code '{code}' already exists")
        b = RiceBrand(name=data["name"].strip(), code=code, created_by=user_id, updated_by=user_id)
        db.add(b)
        db.commit()
        db.refresh(b)
        return b

    def list_brands(self, db: Session) -> list[RiceBrand]:
        return db.query(RiceBrand).filter(RiceBrand.is_deleted.is_(False)).order_by(RiceBrand.name.asc()).all()

    def create_grade(self, db: Session, data: dict, user_id: int) -> RiceGrade:
        code = data["code"].strip().upper()
        if db.query(RiceGrade).filter(RiceGrade.code == code).first():
            raise ValueError(f"Grade code '{code}' already exists")
        g = RiceGrade(name=data["name"].strip(), code=code, created_by=user_id, updated_by=user_id)
        db.add(g)
        db.commit()
        db.refresh(g)
        return g

    def list_grades(self, db: Session) -> list[RiceGrade]:
        return db.query(RiceGrade).filter(RiceGrade.is_deleted.is_(False)).order_by(RiceGrade.name.asc()).all()

    def list_packaging_types(self, db: Session) -> list[PackagingType]:
        self.ensure_default_packaging_types(db)
        db.commit()
        return db.query(PackagingType).filter(PackagingType.is_deleted.is_(False)).order_by(PackagingType.id.asc()).all()

    def create_packaging_type(self, db: Session, data: dict, user_id: int) -> PackagingType:
        self.ensure_default_packaging_types(db)
        code = data["code"].strip().upper()
        if db.query(PackagingType).filter(PackagingType.code == code).first():
            raise ValueError(f"Packaging code '{code}' already exists")
        pt = PackagingType(
            name=data["name"].strip(),
            code=code,
            bag_weight_kg=Decimal(str(data.get("bag_weight_kg", 0))).quantize(Decimal("0.01")),
            is_loose=bool(data.get("is_loose", False)),
            created_by=user_id,
            updated_by=user_id,
        )
        db.add(pt)
        db.commit()
        db.refresh(pt)
        return pt

    def create_finished_goods(self, db: Session, data: dict, user_id: int) -> FinishedGoodsItem:
        self.ensure_default_packaging_types(db)
        sku = data["sku_code"].strip().upper()
        if db.query(FinishedGoodsItem).filter(FinishedGoodsItem.sku_code == sku).first():
            raise ValueError(f"SKU '{sku}' already exists")
        if not db.query(RiceBrand).filter(RiceBrand.id == data["brand_id"]).first():
            raise LookupError("Brand not found")
        if not db.query(RiceGrade).filter(RiceGrade.id == data["grade_id"]).first():
            raise LookupError("Grade not found")
        if not db.query(PackagingType).filter(PackagingType.id == data["packaging_type_id"]).first():
            raise LookupError("Packaging type not found")

        item = FinishedGoodsItem(
            sku_code=sku,
            name=data["name"].strip(),
            brand_id=data["brand_id"],
            grade_id=data["grade_id"],
            packaging_type_id=data["packaging_type_id"],
            default_rate_per_kg=Decimal(str(data.get("default_rate_per_kg", 0))).quantize(Decimal("0.01")),
            created_by=user_id,
            updated_by=user_id,
        )
        db.add(item)
        db.commit()
        db.refresh(item)
        return item

    def list_finished_goods(self, db: Session) -> list[FinishedGoodsItem]:
        return db.query(FinishedGoodsItem).filter(FinishedGoodsItem.is_deleted.is_(False)).order_by(FinishedGoodsItem.id.asc()).all()

    def _record_movement(
        self,
        db: Session,
        *,
        movement_date: date,
        movement_type: str,
        direction: str,
        batch_id: int,
        godown_id: int,
        bags_count: int,
        weight_kg: Decimal,
        balance_after_kg: Decimal,
        reference_type: Optional[str],
        reference_id: Optional[int],
        remarks: Optional[str],
        user_id: int,
    ) -> FinishedStockMovement:
        mv = FinishedStockMovement(
            movement_number=_next_num(db, FinishedStockMovement, "movement_number", "FSM", movement_date),
            movement_date=movement_date,
            movement_type=movement_type,
            direction=direction,
            batch_id=batch_id,
            godown_id=godown_id,
            bags_count=bags_count,
            weight_kg=weight_kg.quantize(Decimal("0.01")),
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

    def create_batch(self, db: Session, data: dict, user_id: int) -> FinishedStockBatch:
        fg = db.query(FinishedGoodsItem).filter(FinishedGoodsItem.id == data["finished_goods_id"], FinishedGoodsItem.is_deleted.is_(False)).first()
        if not fg:
            raise LookupError("Finished goods item not found")
        godown = db.query(Godown).filter(Godown.id == data["godown_id"], Godown.is_deleted.is_(False)).first()
        if not godown:
            raise LookupError("Godown not found")
        if data.get("milling_batch_id"):
            if not db.query(MillingBatch).filter(MillingBatch.id == data["milling_batch_id"]).first():
                raise LookupError("Milling batch not found")

        bags = int(data.get("total_bags") or 0)
        net_wt = data.get("net_weight_kg")
        if net_wt is None:
            pt = fg.packaging_type
            if pt and not pt.is_loose and pt.bag_weight_kg > 0 and bags > 0:
                net_wt = (Decimal(bags) * pt.bag_weight_kg).quantize(Decimal("0.01"))
        if net_wt is None or Decimal(str(net_wt)) <= Decimal("0.00"):
            raise ValueError("net_weight_kg must be greater than zero")

        wt_dec = Decimal(str(net_wt)).quantize(Decimal("0.01"))
        if data.get("milling_batch_id"):
            rice_outputs = (
                db.query(MillingOutput)
                .filter(
                    MillingOutput.batch_id == data["milling_batch_id"],
                    MillingOutput.output_type.in_(["HEAD_RICE", "BROKEN_RICE"]),
                )
                .order_by(MillingOutput.id.asc())
                .with_for_update()
                .all()
            )
            unpacked_avail = sum(
                (o.quantity_kg - (o.packed_kg or Decimal("0.00")) for o in rice_outputs),
                Decimal("0.00"),
            )
            if wt_dec > unpacked_avail:
                raise ValueError(
                    f"Cannot pack {wt_dec} kg: only {unpacked_avail} kg unpacked rice remains in milling batch {data['milling_batch_id']}"
                )
            rem_to_pack = wt_dec
            for o in rice_outputs:
                if rem_to_pack <= Decimal("0.00"):
                    break
                cur_packed = o.packed_kg or Decimal("0.00")
                room = (o.quantity_kg - cur_packed).quantize(Decimal("0.01"))
                take = min(room, rem_to_pack).quantize(Decimal("0.01"))
                o.packed_kg = (cur_packed + take).quantize(Decimal("0.01"))
                rem_to_pack = (rem_to_pack - take).quantize(Decimal("0.01"))

        p_date = data.get("packed_date") or date.today()
        batch = FinishedStockBatch(
            batch_number=_next_num(db, FinishedStockBatch, "batch_number", "FGB", p_date),
            packed_date=p_date,
            finished_goods_id=fg.id,
            godown_id=godown.id,
            milling_batch_id=data.get("milling_batch_id"),
            total_bags=bags,
            available_bags=bags,
            reserved_bags=0,
            net_weight_kg=wt_dec,
            available_weight_kg=wt_dec,
            status="AVAILABLE",
            notes=data.get("notes"),
            created_by=user_id,
            updated_by=user_id,
        )
        db.add(batch)
        db.flush()

        self._record_movement(
            db,
            movement_date=p_date,
            movement_type="PACKING_IN",
            direction="IN",
            batch_id=batch.id,
            godown_id=godown.id,
            bags_count=bags,
            weight_kg=wt_dec,
            balance_after_kg=wt_dec,
            reference_type="MILLING_BATCH" if data.get("milling_batch_id") else "FINISHED_BATCH",
            reference_id=data.get("milling_batch_id") or batch.id,
            remarks=data.get("notes") or f"Packed {fg.name}",
            user_id=user_id,
        )
        db.commit()
        db.refresh(batch)
        notification_service.notify_roles_safe(
            db,
            roles=["sales_dispatch_incharge"],
            title="New Finished Stock Packed",
            body=f"Batch {batch.batch_number} ({fg.name}): {batch.total_bags} bags / {batch.net_weight_kg} kg ready for sales.",
            notification_type="FINISHED_PACKED",
            data={"batch_id": batch.id, "batch_number": batch.batch_number},
        )
        return batch

    def list_batches(self, db: Session, finished_goods_id: Optional[int] = None, available_only: bool = False) -> list[FinishedStockBatch]:
        q = db.query(FinishedStockBatch).filter(FinishedStockBatch.is_deleted.is_(False))
        if finished_goods_id:
            q = q.filter(FinishedStockBatch.finished_goods_id == finished_goods_id)
        if available_only:
            q = q.filter(FinishedStockBatch.available_weight_kg > Decimal("0.00"), FinishedStockBatch.status.in_(["AVAILABLE", "PARTIAL"]))
        return q.order_by(FinishedStockBatch.packed_date.asc(), FinishedStockBatch.id.asc()).all()

    def transfer_stock(self, db: Session, data: dict, user_id: int) -> FinishedStockBatch:
        batch = db.query(FinishedStockBatch).filter(FinishedStockBatch.id == data["batch_id"], FinishedStockBatch.is_deleted.is_(False)).first()
        if not batch:
            raise LookupError("Finished stock batch not found")
        target = db.query(Godown).filter(Godown.id == data["target_godown_id"], Godown.is_deleted.is_(False)).first()
        if not target:
            raise LookupError("Target godown not found")
        if target.id == batch.godown_id:
            raise ValueError("Target godown must differ from source godown")

        wt = Decimal(str(data["weight_kg"])).quantize(Decimal("0.01"))
        bags = int(data.get("bags_count") or 0)
        if wt > batch.available_weight_kg or bags > batch.available_bags:
            raise ValueError("Transfer quantity exceeds available finished stock")

        t_date = data.get("transfer_date") or date.today()
        batch.available_weight_kg = (batch.available_weight_kg - wt).quantize(Decimal("0.01"))
        batch.available_bags -= bags
        batch.status = "EXHAUSTED" if batch.available_weight_kg == Decimal("0.00") else "PARTIAL"
        batch.updated_by = user_id

        self._record_movement(
            db,
            movement_date=t_date,
            movement_type="TRANSFER_OUT",
            direction="OUT",
            batch_id=batch.id,
            godown_id=batch.godown_id,
            bags_count=bags,
            weight_kg=wt,
            balance_after_kg=batch.available_weight_kg,
            reference_type="FINISHED_TRANSFER",
            reference_id=target.id,
            remarks=data.get("remarks") or f"Transferred to {target.name}",
            user_id=user_id,
        )

        new_batch = FinishedStockBatch(
            batch_number=_next_num(db, FinishedStockBatch, "batch_number", "FGB", t_date),
            packed_date=batch.packed_date,
            finished_goods_id=batch.finished_goods_id,
            godown_id=target.id,
            milling_batch_id=batch.milling_batch_id,
            total_bags=bags,
            available_bags=bags,
            reserved_bags=0,
            net_weight_kg=wt,
            available_weight_kg=wt,
            status="AVAILABLE",
            notes=f"Transferred from {batch.batch_number}",
            created_by=user_id,
            updated_by=user_id,
        )
        db.add(new_batch)
        db.flush()

        self._record_movement(
            db,
            movement_date=t_date,
            movement_type="TRANSFER_IN",
            direction="IN",
            batch_id=new_batch.id,
            godown_id=target.id,
            bags_count=bags,
            weight_kg=wt,
            balance_after_kg=wt,
            reference_type="FINISHED_TRANSFER",
            reference_id=batch.id,
            remarks=data.get("remarks") or f"Received from {batch.batch_number}",
            user_id=user_id,
        )
        db.commit()
        db.refresh(new_batch)
        return new_batch

    def adjust_stock(self, db: Session, data: dict, user_id: int) -> FinishedStockBatch:
        batch = db.query(FinishedStockBatch).filter(FinishedStockBatch.id == data["batch_id"], FinishedStockBatch.is_deleted.is_(False)).first()
        if not batch:
            raise LookupError("Finished stock batch not found")
        adj_wt = Decimal(str(data["adjustment_kg"])).quantize(Decimal("0.01"))
        adj_bags = int(data.get("adjustment_bags") or 0)
        new_wt = (batch.available_weight_kg + adj_wt).quantize(Decimal("0.01"))
        new_bags = batch.available_bags + adj_bags
        if new_wt < Decimal("0.00") or new_bags < 0:
            raise ValueError("Adjustment would make finished stock negative")

        batch.available_weight_kg = new_wt
        batch.available_bags = new_bags
        batch.status = "EXHAUSTED" if new_wt == Decimal("0.00") else "PARTIAL"
        batch.updated_by = user_id

        self._record_movement(
            db,
            movement_date=data.get("adjustment_date") or date.today(),
            movement_type="ADJUSTMENT",
            direction="IN" if adj_wt >= 0 else "OUT",
            batch_id=batch.id,
            godown_id=batch.godown_id,
            bags_count=abs(adj_bags),
            weight_kg=abs(adj_wt),
            balance_after_kg=new_wt,
            reference_type="FINISHED_ADJUSTMENT",
            reference_id=batch.id,
            remarks=data["remarks"],
            user_id=user_id,
        )
        db.commit()
        db.refresh(batch)
        return batch

    def list_movements(self, db: Session, batch_id: Optional[int] = None) -> list[FinishedStockMovement]:
        q = db.query(FinishedStockMovement).filter(FinishedStockMovement.is_deleted.is_(False))
        if batch_id:
            q = q.filter(FinishedStockMovement.batch_id == batch_id)
        return q.order_by(FinishedStockMovement.movement_date.desc(), FinishedStockMovement.id.desc()).all()


packaging_service = PackagingService()
