from datetime import date, timedelta
from decimal import Decimal
from typing import Optional

from sqlalchemy.orm import Session

from app.accounts.models import PartyAccount
from app.accounts.service import accounts_finance_service
from app.notifications.service import notification_service
from app.dispatch.models import (
    DispatchAllocation,
    DispatchRecord,
    SalesOrder,
    SalesOrderItem,
)
from app.packaging.models import FinishedGoodsItem, FinishedStockBatch
from app.packaging.service import packaging_service


def _next_num(db: Session, model, col: str, prefix: str, ref_date: date) -> str:
    dp = ref_date.strftime("%Y%m%d")
    full = f"{prefix}-{dp}-"
    cnt = db.query(model).filter(getattr(model, col).like(f"{full}%")).count()
    return f"{full}{cnt + 1:04d}"


class DispatchService:
    def create_sales_order(self, db: Session, data: dict, user_id: int) -> SalesOrder:
        buyer = db.query(PartyAccount).filter(PartyAccount.id == data["buyer_id"], PartyAccount.is_deleted.is_(False)).first()
        if not buyer:
            raise LookupError("Buyer not found")

        o_date = data.get("order_date") or date.today()
        order = SalesOrder(
            order_number=_next_num(db, SalesOrder, "order_number", "SO", o_date),
            order_date=o_date,
            expected_dispatch_date=data.get("expected_dispatch_date"),
            buyer_id=buyer.id,
            status="ORDERED",
            notes=data.get("notes"),
            created_by=user_id,
            updated_by=user_id,
        )
        db.add(order)
        db.flush()

        total_bags = 0
        total_wt = Decimal("0.00")
        total_amt = Decimal("0.00")

        for item in data["items"]:
            fg = db.query(FinishedGoodsItem).filter(FinishedGoodsItem.id == item["finished_goods_id"], FinishedGoodsItem.is_deleted.is_(False)).first()
            if not fg:
                raise LookupError(f"FinishedGoodsItem {item['finished_goods_id']} not found")
            wt = Decimal(str(item["ordered_kg"])).quantize(Decimal("0.01"))
            rate = Decimal(str(item["rate_per_kg"])).quantize(Decimal("0.01"))
            gst_pct = Decimal(str(item.get("gst_percent", 0))).quantize(Decimal("0.01"))
            sub = (wt * rate).quantize(Decimal("0.01"))
            gst_amt = (sub * gst_pct / Decimal("100")).quantize(Decimal("0.01"))
            line_tot = (sub + gst_amt).quantize(Decimal("0.01"))

            bags = int(item.get("ordered_bags") or 0)
            total_bags += bags
            total_wt += wt
            total_amt += line_tot

            db.add(
                SalesOrderItem(
                    sales_order_id=order.id,
                    finished_goods_id=fg.id,
                    ordered_bags=bags,
                    ordered_kg=wt,
                    rate_per_kg=rate,
                    gst_percent=gst_pct,
                    line_total=line_tot,
                    created_by=user_id,
                    updated_by=user_id,
                )
            )

        order.total_bags = total_bags
        order.total_weight_kg = total_wt.quantize(Decimal("0.01"))
        order.total_amount = total_amt.quantize(Decimal("0.01"))
        db.commit()
        db.refresh(order)
        notification_service.notify_roles_safe(
            db,
            roles=["sales_dispatch_incharge", "packaging"],
            title="New Sales Order Created",
            body=f"Order {order.order_number} for {buyer.name}: {order.total_weight_kg} kg (Rs {order.total_amount}).",
            notification_type="SALES_ORDER_CREATED",
            data={"sales_order_id": order.id, "order_number": order.order_number},
        )
        return order

    def list_sales_orders(self, db: Session, buyer_id: Optional[int] = None, status: Optional[str] = None) -> list[SalesOrder]:
        q = db.query(SalesOrder).filter(SalesOrder.is_deleted.is_(False))
        if buyer_id:
            q = q.filter(SalesOrder.buyer_id == buyer_id)
        if status:
            q = q.filter(SalesOrder.status == status.upper())
        return q.order_by(SalesOrder.order_date.desc(), SalesOrder.id.desc()).all()

    def create_dispatch_and_allocate(self, db: Session, data: dict, user_id: int) -> DispatchRecord:
        order = db.query(SalesOrder).filter(SalesOrder.id == data["sales_order_id"], SalesOrder.is_deleted.is_(False)).first()
        if not order:
            raise LookupError("Sales order not found")
        if order.status not in {"ORDERED"}:
            raise ValueError(f"Sales order is already in status {order.status}")

        d_date = data.get("dispatch_date") or date.today()
        disp = DispatchRecord(
            dispatch_number=_next_num(db, DispatchRecord, "dispatch_number", "DSP", d_date),
            loading_slip_number=_next_num(db, DispatchRecord, "loading_slip_number", "LS", d_date),
            dispatch_date=d_date,
            sales_order_id=order.id,
            vehicle_number=data["vehicle_number"].strip().upper(),
            driver_name=data.get("driver_name"),
            driver_phone=data.get("driver_phone"),
            transporter_name=data.get("transporter_name"),
            status="ALLOCATED",
            notes=data.get("notes"),
            created_by=user_id,
            updated_by=user_id,
        )
        db.add(disp)
        db.flush()

        # Reserve finished stock batches FIFO per sales order item
        for item in order.items:
            needed_kg = item.ordered_kg
            batches = (
                db.query(FinishedStockBatch)
                .filter(
                    FinishedStockBatch.finished_goods_id == item.finished_goods_id,
                    FinishedStockBatch.is_deleted.is_(False),
                    FinishedStockBatch.available_weight_kg > Decimal("0.00"),
                )
                .order_by(FinishedStockBatch.packed_date.asc(), FinishedStockBatch.id.asc())
                .all()
            )
            avail_kg = sum((b.available_weight_kg for b in batches), Decimal("0.00"))
            if avail_kg < needed_kg:
                raise ValueError(f"Insufficient finished stock for SKU {item.finished_goods_id}: need {needed_kg} kg, have {avail_kg} kg")

            rem_kg = needed_kg
            rem_bags = item.ordered_bags
            for b in batches:
                if rem_kg <= Decimal("0.00"):
                    break
                take_kg = min(b.available_weight_kg, rem_kg).quantize(Decimal("0.01"))
                take_bags = min(b.available_bags, rem_bags) if rem_bags > 0 else 0
                b.reserved_bags += take_bags
                b.available_bags -= take_bags
                b.available_weight_kg = (b.available_weight_kg - take_kg).quantize(Decimal("0.01"))
                b.status = "EXHAUSTED" if b.available_weight_kg == Decimal("0.00") else "PARTIAL"
                b.updated_by = user_id

                rem_kg = (rem_kg - take_kg).quantize(Decimal("0.01"))
                rem_bags -= take_bags

                db.add(
                    DispatchAllocation(
                        dispatch_id=disp.id,
                        finished_batch_id=b.id,
                        allocated_bags=take_bags,
                        allocated_kg=take_kg,
                        created_by=user_id,
                        updated_by=user_id,
                    )
                )

        order.status = "ALLOCATED"
        order.updated_by = user_id
        db.commit()
        db.refresh(disp)
        return disp

    def record_weighment_and_lr(self, db: Session, dispatch_id: int, data: dict, user_id: int) -> DispatchRecord:
        disp = db.query(DispatchRecord).filter(DispatchRecord.id == dispatch_id, DispatchRecord.is_deleted.is_(False)).first()
        if not disp:
            raise LookupError("Dispatch record not found")
        tare = Decimal(str(data["tare_weight_kg"])).quantize(Decimal("0.01"))
        gross = Decimal(str(data["gross_weight_kg"])).quantize(Decimal("0.01"))
        if gross <= tare:
            raise ValueError("gross_weight_kg must be greater than tare_weight_kg")

        disp.tare_weight_kg = tare
        disp.gross_weight_kg = gross
        disp.net_weight_kg = (gross - tare).quantize(Decimal("0.01"))
        if data.get("lr_number"):
            disp.lr_number = data["lr_number"]
        disp.lr_date = data.get("lr_date") or disp.dispatch_date
        disp.status = "WEIGHED"
        disp.updated_by = user_id
        db.commit()
        db.refresh(disp)
        return disp

    def finalize_dispatch(self, db: Session, dispatch_id: int, user_id: int) -> DispatchRecord:
        disp = db.query(DispatchRecord).filter(DispatchRecord.id == dispatch_id, DispatchRecord.is_deleted.is_(False)).first()
        if not disp:
            raise LookupError("Dispatch record not found")
        if disp.status == "DISPATCHED":
            raise ValueError("Dispatch is already finalized")

        order = disp.sales_order
        for alloc in disp.allocations:
            batch = db.query(FinishedStockBatch).filter(FinishedStockBatch.id == alloc.finished_batch_id).first()
            if batch:
                batch.reserved_bags = max(0, batch.reserved_bags - alloc.allocated_bags)
                packaging_service._record_movement(
                    db,
                    movement_date=disp.dispatch_date,
                    movement_type="DISPATCH_OUT",
                    direction="OUT",
                    batch_id=batch.id,
                    godown_id=batch.godown_id,
                    bags_count=alloc.allocated_bags,
                    weight_kg=alloc.allocated_kg,
                    balance_after_kg=batch.available_weight_kg,
                    reference_type="DISPATCH",
                    reference_id=disp.id,
                    remarks=f"Dispatched {disp.dispatch_number} ({disp.vehicle_number})",
                    user_id=user_id,
                )

        # Auto-create SalesInvoice in Accounts module
        buyer = order.buyer
        due_days = buyer.credit_days if buyer else 0
        subtotal = sum((i.ordered_kg * i.rate_per_kg for i in order.items), Decimal("0.00")).quantize(Decimal("0.01"))
        gst_total = (order.total_amount - subtotal).quantize(Decimal("0.01"))
        avg_rate = (subtotal / order.total_weight_kg).quantize(Decimal("0.01")) if order.total_weight_kg > 0 else Decimal("0.00")

        si = accounts_finance_service.create_sales_invoice(
            db,
            {
                "invoice_date": disp.dispatch_date,
                "due_date": disp.dispatch_date + timedelta(days=due_days),
                "buyer_id": order.buyer_id,
                "item_name": f"Order {order.order_number} ({disp.dispatch_number})",
                "bags_count": order.total_bags,
                "weight_kg": order.total_weight_kg,
                "rate_per_kg": avg_rate,
                "gst_amount": max(Decimal("0.00"), gst_total),
                "notes": f"Auto-generated from dispatch {disp.dispatch_number}, LR: {disp.lr_number or 'N/A'}",
            },
            user_id,
        )

        disp.sales_invoice_id = si.id
        disp.status = "DISPATCHED"
        disp.updated_by = user_id
        order.status = "DISPATCHED"
        order.updated_by = user_id
        db.commit()
        db.refresh(disp)
        notification_service.notify_roles_safe(
            db,
            roles=["accounts", "owner"],
            title="Dispatch Finalized & Invoiced",
            body=f"Dispatch {disp.dispatch_number} ({disp.vehicle_number}) finalized. Sales Invoice #{disp.sales_invoice_id} created.",
            notification_type="DISPATCH_FINALIZED",
            data={"dispatch_id": disp.id, "dispatch_number": disp.dispatch_number, "sales_invoice_id": disp.sales_invoice_id},
        )
        return disp

    def list_dispatches(self, db: Session, status: Optional[str] = None) -> list[DispatchRecord]:
        q = db.query(DispatchRecord).filter(DispatchRecord.is_deleted.is_(False))
        if status:
            q = q.filter(DispatchRecord.status == status.upper())
        return q.order_by(DispatchRecord.dispatch_date.desc(), DispatchRecord.id.desc()).all()


dispatch_service = DispatchService()
