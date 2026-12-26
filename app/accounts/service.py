from datetime import date
from decimal import Decimal
from typing import Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.notifications.service import notification_service
from app.accounts.models import (
    BankAccount,
    BankTransaction,
    ChartOfAccount,
    CounterSale,
    ExpenseVoucher,
    JournalEntry,
    JournalLine,
    PartyAccount,
    PaymentVoucher,
    PettyCashEntry,
    PurchaseBill,
    ReceiptVoucher,
    SalesInvoice,
    SalesSettlement,
)
from app.attendance.models import MonthlyAttendanceStatement
from app.staff.inward.models import InwardInvoice

DEFAULT_COA = [
    ("1001", "Cash-in-Hand", "ASSET", "CASH"),
    ("1002", "Petty Cash", "ASSET", "PETTY_CASH"),
    ("1003", "Bank Control Account", "ASSET", "BANK"),
    ("1101", "Trade Receivables - Buyers", "ASSET", "RECEIVABLE"),
    ("2001", "Farmer Payable", "LIABILITY", "PAYABLE"),
    ("2002", "Transport Payable", "LIABILITY", "PAYABLE"),
    ("2003", "Commission Payable", "LIABILITY", "PAYABLE"),
    ("2004", "Vendor Payable", "LIABILITY", "PAYABLE"),
    ("2101", "TDS Payable", "LIABILITY", "TAX_PAYABLE"),
    ("2102", "GST Output Payable", "LIABILITY", "TAX_PAYABLE"),
    ("4001", "Rice Sales", "INCOME", "REVENUE"),
    ("4002", "Counter Sales", "INCOME", "REVENUE"),
    ("5001", "Paddy Purchase", "EXPENSE", "COGS"),
    ("5002", "Transport Charges", "EXPENSE", "COGS"),
    ("5003", "Commission Expense", "EXPENSE", "COGS"),
    ("6001", "Electricity Expense", "EXPENSE", "OPEX"),
    ("6002", "Labour Expense", "EXPENSE", "OPEX"),
    ("6003", "Maintenance Expense", "EXPENSE", "OPEX"),
    ("6004", "General & Petty Expense", "EXPENSE", "OPEX"),
]

PURCHASE_CATEGORY_PAYABLE_CODE = {
    "FARMER": "2001",
    "TRANSPORT": "2002",
    "COMMISSION": "2003",
    "VENDOR": "2004",
}

PURCHASE_CATEGORY_EXPENSE_CODE = {
    "FARMER": "5001",
    "TRANSPORT": "5002",
    "COMMISSION": "5003",
    "VENDOR": "5001",
}

EXPENSE_CATEGORY_CODE = {
    "ELECTRICITY": "6001",
    "LABOUR": "6002",
    "MAINTENANCE": "6003",
    "OTHER": "6004",
}

BANK_MODES = {"RTGS", "NEFT", "IMPS", "UPI", "CHEQUE", "BANK"}


def _financial_year(d: date) -> str:
    if d.month >= 4:
        return f"{d.year}-{str(d.year + 1)[-2:]}"
    return f"{d.year - 1}-{str(d.year)[-2:]}"


def _next_number(db: Session, model, col_name: str, prefix: str, ref_date: date) -> str:
    date_part = ref_date.strftime("%Y%m%d")
    full_prefix = f"{prefix}-{date_part}-"
    count = db.query(model).filter(getattr(model, col_name).like(f"{full_prefix}%")).count()
    return f"{full_prefix}{count + 1:04d}"


class AccountsFinanceService:
    def ensure_default_coa(self, db: Session) -> None:
        existing_codes = {row[0] for row in db.query(ChartOfAccount.code).all()}
        created = False
        for code, name, account_type, sub_type in DEFAULT_COA:
            if code not in existing_codes:
                db.add(
                    ChartOfAccount(
                        code=code,
                        name=name,
                        account_type=account_type,
                        sub_type=sub_type,
                        is_system=True,
                        is_active=True,
                    )
                )
                created = True
        if created:
            db.flush()

    def _get_coa_by_code(self, db: Session, code: str) -> ChartOfAccount:
        self.ensure_default_coa(db)
        coa = db.query(ChartOfAccount).filter(ChartOfAccount.code == code).first()
        if not coa:
            raise LookupError(f"Chart of account code {code} not found")
        return coa

    def _resolve_settlement_account(
        self,
        db: Session,
        payment_mode: str,
        bank_account_id: Optional[int],
    ) -> tuple[ChartOfAccount, Optional[BankAccount]]:
        mode = payment_mode.upper()
        if mode == "CASH":
            return self._get_coa_by_code(db, "1001"), None
        if mode == "PETTY_CASH":
            return self._get_coa_by_code(db, "1002"), None
        if mode in BANK_MODES:
            if not bank_account_id:
                raise ValueError(f"bank_account_id is required for payment mode {mode}")
            bank = (
                db.query(BankAccount)
                .filter(BankAccount.id == bank_account_id, BankAccount.is_deleted.is_(False))
                .first()
            )
            if not bank:
                raise LookupError(f"Bank account {bank_account_id} not found")
            coa = db.query(ChartOfAccount).filter(ChartOfAccount.id == bank.coa_account_id).first()
            if not coa:
                coa = self._get_coa_by_code(db, "1003")
            return coa, bank
        raise ValueError(f"Unsupported payment mode: {payment_mode}")

    def _post_journal(
        self,
        db: Session,
        *,
        entry_date: date,
        reference_type: str,
        reference_id: Optional[int],
        narration: str,
        lines: list[dict],
        user_id: int,
    ) -> JournalEntry:
        total_debit = sum((Decimal(str(line.get("debit", 0))) for line in lines), Decimal("0.00"))
        total_credit = sum((Decimal(str(line.get("credit", 0))) for line in lines), Decimal("0.00"))
        if total_debit <= Decimal("0.00") or total_debit != total_credit:
            raise ValueError(f"Unbalanced journal entry: debit={total_debit}, credit={total_credit}")

        entry = JournalEntry(
            entry_number=_next_number(db, JournalEntry, "entry_number", "JE", entry_date),
            entry_date=entry_date,
            financial_year=_financial_year(entry_date),
            reference_type=reference_type,
            reference_id=reference_id,
            narration=narration,
            created_by=user_id,
            updated_by=user_id,
        )
        db.add(entry)
        db.flush()

        for line in lines:
            db.add(
                JournalLine(
                    journal_entry_id=entry.id,
                    account_id=line["account_id"],
                    party_id=line.get("party_id"),
                    bank_account_id=line.get("bank_account_id"),
                    debit=Decimal(str(line.get("debit", 0))),
                    credit=Decimal(str(line.get("credit", 0))),
                    description=line.get("description"),
                )
            )
        db.flush()
        return entry

    # ---------- Chart of Accounts, Parties, Banks ----------
    def list_coa(self, db: Session) -> list[ChartOfAccount]:
        self.ensure_default_coa(db)
        db.commit()
        return (
            db.query(ChartOfAccount)
            .filter(ChartOfAccount.is_deleted.is_(False))
            .order_by(ChartOfAccount.code.asc())
            .all()
        )

    def create_coa(self, db: Session, data: dict, user_id: int) -> ChartOfAccount:
        self.ensure_default_coa(db)
        if db.query(ChartOfAccount).filter(ChartOfAccount.code == data["code"]).first():
            raise ValueError(f"Account code {data['code']} already exists")
        payload = dict(data)
        payload["account_type"] = payload["account_type"].upper()
        payload["sub_type"] = payload["sub_type"].upper()
        coa = ChartOfAccount(
            **payload,
            created_by=user_id,
            updated_by=user_id,
        )
        db.add(coa)
        db.commit()
        db.refresh(coa)
        return coa

    def create_party(self, db: Session, data: dict, user_id: int) -> PartyAccount:
        payload = dict(data)
        payload["party_type"] = payload["party_type"].upper()
        party = PartyAccount(
            **payload,
            created_by=user_id,
            updated_by=user_id,
        )
        db.add(party)
        db.commit()
        db.refresh(party)
        return party

    def list_parties(self, db: Session, party_type: Optional[str] = None, search: Optional[str] = None) -> list[PartyAccount]:
        q = db.query(PartyAccount).filter(PartyAccount.is_deleted.is_(False))
        if party_type:
            q = q.filter(PartyAccount.party_type == party_type.upper())
        if search:
            like = f"%{search.strip()}%"
            q = q.filter(PartyAccount.name.ilike(like) | PartyAccount.phone.ilike(like))
        return q.order_by(PartyAccount.name.asc()).all()

    def update_party(self, db: Session, party_id: int, data: dict, user_id: int) -> PartyAccount:
        party = db.query(PartyAccount).filter(PartyAccount.id == party_id, PartyAccount.is_deleted.is_(False)).first()
        if not party:
            raise LookupError("Party not found")
        for key, value in data.items():
            if value is not None:
                setattr(party, key, value)
        party.updated_by = user_id
        db.commit()
        db.refresh(party)
        return party

    def create_bank_account(self, db: Session, data: dict, user_id: int) -> BankAccount:
        self.ensure_default_coa(db)
        if db.query(BankAccount).filter(BankAccount.account_number == data["account_number"]).first():
            raise ValueError("Bank account number already exists")
        bank_coa = self._get_coa_by_code(db, "1003")
        bank = BankAccount(
            **data,
            coa_account_id=bank_coa.id,
            created_by=user_id,
            updated_by=user_id,
        )
        db.add(bank)
        db.commit()
        db.refresh(bank)
        return bank

    def list_bank_accounts(self, db: Session) -> list[BankAccount]:
        return db.query(BankAccount).filter(BankAccount.is_deleted.is_(False)).order_by(BankAccount.id.asc()).all()

    # ---------- Purchase-Side Accounts ----------
    def create_purchase_bill(self, db: Session, data: dict, user_id: int) -> PurchaseBill:
        category = data["bill_category"].upper()
        if category not in PURCHASE_CATEGORY_PAYABLE_CODE:
            raise ValueError("bill_category must be FARMER, TRANSPORT, COMMISSION, or VENDOR")
        party = db.query(PartyAccount).filter(PartyAccount.id == data["party_id"], PartyAccount.is_deleted.is_(False)).first()
        if not party:
            raise LookupError("Party not found")

        qty = Decimal(str(data.get("quantity_kg") or 0))
        rate = Decimal(str(data.get("rate_per_kg") or 0))
        gross = data.get("gross_amount")
        inward_invoice_id = data.get("inward_invoice_id")
        if inward_invoice_id:
            inv = db.query(InwardInvoice).filter(InwardInvoice.id == inward_invoice_id).first()
            if not inv:
                raise LookupError(f"InwardInvoice {inward_invoice_id} not found")
            if qty == Decimal("0.00") and inv.net_weight_kg:
                qty = Decimal(str(inv.net_weight_kg))
            if rate == Decimal("0.00") and inv.rate_per_kg:
                rate = Decimal(str(inv.rate_per_kg))
            if gross is None:
                gross = Decimal(str(inv.total_amount))

        if gross is None:
            gross = (qty * rate).quantize(Decimal("0.01"))
        else:
            gross = Decimal(str(gross)).quantize(Decimal("0.01"))
        if gross <= Decimal("0.00"):
            raise ValueError("Purchase bill amount must be greater than zero")

        tds = Decimal(str(data.get("tds_amount") or 0)).quantize(Decimal("0.01"))
        net_payable = (gross - tds).quantize(Decimal("0.01"))
        if net_payable <= Decimal("0.00"):
            raise ValueError("Net payable amount after TDS must be positive")

        bill_date = data.get("bill_date") or date.today()
        bill = PurchaseBill(
            bill_number=_next_number(db, PurchaseBill, "bill_number", "PB", bill_date),
            bill_date=bill_date,
            due_date=data.get("due_date"),
            bill_category=category,
            party_id=party.id,
            inward_invoice_id=inward_invoice_id,
            quantity_kg=qty,
            rate_per_kg=rate,
            gross_amount=gross,
            tds_amount=tds,
            total_amount=net_payable,
            paid_amount=Decimal("0.00"),
            status="UNPAID",
            notes=data.get("notes"),
            created_by=user_id,
            updated_by=user_id,
        )
        db.add(bill)
        db.flush()

        exp_coa = self._get_coa_by_code(db, PURCHASE_CATEGORY_EXPENSE_CODE[category])
        pay_coa = self._get_coa_by_code(db, PURCHASE_CATEGORY_PAYABLE_CODE[category])
        lines = [
            {"account_id": exp_coa.id, "party_id": party.id, "debit": gross, "credit": Decimal("0.00"), "description": f"{category} bill {bill.bill_number}"},
            {"account_id": pay_coa.id, "party_id": party.id, "debit": Decimal("0.00"), "credit": net_payable, "description": f"Payable to {party.name}"},
        ]
        if tds > Decimal("0.00"):
            tds_coa = self._get_coa_by_code(db, "2101")
            lines.append({"account_id": tds_coa.id, "party_id": party.id, "debit": Decimal("0.00"), "credit": tds, "description": f"TDS on {bill.bill_number}"})

        je = self._post_journal(
            db,
            entry_date=bill_date,
            reference_type="PURCHASE_BILL",
            reference_id=bill.id,
            narration=f"Purchase bill {bill.bill_number} - {party.name} ({category})",
            lines=lines,
            user_id=user_id,
        )
        bill.journal_entry_id = je.id
        db.commit()
        db.refresh(bill)
        return bill

    def list_purchase_bills(self, db: Session, party_id: Optional[int] = None, category: Optional[str] = None) -> list[PurchaseBill]:
        q = db.query(PurchaseBill).filter(PurchaseBill.is_deleted.is_(False))
        if party_id:
            q = q.filter(PurchaseBill.party_id == party_id)
        if category:
            q = q.filter(PurchaseBill.bill_category == category.upper())
        return q.order_by(PurchaseBill.bill_date.desc(), PurchaseBill.id.desc()).all()

    def create_payment_voucher(self, db: Session, data: dict, user_id: int) -> PaymentVoucher:
        category = data["payment_category"].upper()
        if category not in PURCHASE_CATEGORY_PAYABLE_CODE:
            raise ValueError("payment_category must be FARMER, TRANSPORT, COMMISSION, or VENDOR")
        party = db.query(PartyAccount).filter(PartyAccount.id == data["party_id"], PartyAccount.is_deleted.is_(False)).first()
        if not party:
            raise LookupError("Party not found")

        mode = data["payment_mode"].upper()
        settle_coa, bank = self._resolve_settlement_account(db, mode, data.get("bank_account_id"))
        amount = Decimal(str(data["amount"])).quantize(Decimal("0.01"))
        pay_date = data.get("payment_date") or date.today()

        bill: Optional[PurchaseBill] = None
        if data.get("purchase_bill_id"):
            bill = db.query(PurchaseBill).filter(PurchaseBill.id == data["purchase_bill_id"], PurchaseBill.is_deleted.is_(False)).first()
            if not bill:
                raise LookupError("Purchase bill not found")
            if bill.party_id != party.id:
                raise ValueError("Purchase bill belongs to a different party")
            pending = (bill.total_amount - bill.paid_amount).quantize(Decimal("0.01"))
            if amount > pending:
                raise ValueError(f"Payment amount {amount} exceeds pending bill balance {pending}")
            bill.paid_amount = (bill.paid_amount + amount).quantize(Decimal("0.01"))
            bill.status = "PAID" if bill.paid_amount >= bill.total_amount else "PARTIAL"
            bill.updated_by = user_id

        bank_status = data.get("bank_status")
        if not bank_status:
            bank_status = "INITIATED" if mode in {"RTGS", "NEFT", "IMPS", "CHEQUE"} else ("CLEARED" if mode == "UPI" else "NOT_APPLICABLE")

        voucher = PaymentVoucher(
            voucher_number=_next_number(db, PaymentVoucher, "voucher_number", "PV", pay_date),
            payment_date=pay_date,
            payment_category=category,
            party_id=party.id,
            purchase_bill_id=bill.id if bill else None,
            payment_mode=mode,
            bank_account_id=bank.id if bank else None,
            amount=amount,
            utr_number=data.get("utr_number"),
            beneficiary_account_no=data.get("beneficiary_account_no") or party.account_number,
            beneficiary_ifsc=data.get("beneficiary_ifsc") or party.ifsc_code,
            transfer_date=data.get("transfer_date") or (pay_date if mode in {"RTGS", "NEFT", "IMPS"} else None),
            bank_status=bank_status.upper(),
            notes=data.get("notes"),
            created_by=user_id,
            updated_by=user_id,
        )
        db.add(voucher)
        db.flush()

        pay_coa = self._get_coa_by_code(db, PURCHASE_CATEGORY_PAYABLE_CODE[category])
        je = self._post_journal(
            db,
            entry_date=pay_date,
            reference_type="PAYMENT_VOUCHER",
            reference_id=voucher.id,
            narration=f"Payment {voucher.voucher_number} to {party.name} via {mode}",
            lines=[
                {"account_id": pay_coa.id, "party_id": party.id, "debit": amount, "credit": Decimal("0.00"), "description": f"Payment to {party.name}"},
                {"account_id": settle_coa.id, "bank_account_id": bank.id if bank else None, "debit": Decimal("0.00"), "credit": amount, "description": f"{mode} settlement {voucher.voucher_number}"},
            ],
            user_id=user_id,
        )
        voucher.journal_entry_id = je.id
        db.commit()
        db.refresh(voucher)
        notification_service.notify_roles_safe(
            db,
            roles=["owner"],
            title="Vendor / Farmer Payment Recorded",
            body=f"Payment {voucher.voucher_number} of Rs {voucher.amount} to {party.name} via {mode}.",
            notification_type="PAYMENT_POSTED",
            data={"voucher_id": voucher.id, "voucher_number": voucher.voucher_number, "party_id": party.id},
        )
        return voucher

    def list_payment_vouchers(self, db: Session, category: Optional[str] = None, party_id: Optional[int] = None) -> list[PaymentVoucher]:
        q = db.query(PaymentVoucher).filter(PaymentVoucher.is_deleted.is_(False))
        if category:
            q = q.filter(PaymentVoucher.payment_category == category.upper())
        if party_id:
            q = q.filter(PaymentVoucher.party_id == party_id)
        return q.order_by(PaymentVoucher.payment_date.desc(), PaymentVoucher.id.desc()).all()

    def list_rtgs_neft_records(self, db: Session, party_id: Optional[int] = None, bank_status: Optional[str] = None) -> list[PaymentVoucher]:
        q = db.query(PaymentVoucher).filter(
            PaymentVoucher.is_deleted.is_(False),
            PaymentVoucher.payment_mode.in_(["RTGS", "NEFT", "IMPS"]),
        )
        if party_id:
            q = q.filter(PaymentVoucher.party_id == party_id)
        if bank_status:
            q = q.filter(PaymentVoucher.bank_status == bank_status.upper())
        return q.order_by(PaymentVoucher.payment_date.desc(), PaymentVoucher.id.desc()).all()

    def list_pending_payables(self, db: Session, category: Optional[str] = None) -> list[dict]:
        today = date.today()
        q = db.query(PurchaseBill).filter(
            PurchaseBill.is_deleted.is_(False),
            PurchaseBill.status.in_(["UNPAID", "PARTIAL"]),
        )
        if category:
            q = q.filter(PurchaseBill.bill_category == category.upper())
        bills = q.order_by(PurchaseBill.bill_date.asc()).all()
        result = []
        for b in bills:
            pending = (b.total_amount - b.paid_amount).quantize(Decimal("0.01"))
            result.append(
                {
                    "bill_id": b.id,
                    "bill_number": b.bill_number,
                    "bill_date": b.bill_date,
                    "due_date": b.due_date,
                    "bill_category": b.bill_category,
                    "party_id": b.party_id,
                    "party_name": b.party.name if b.party else "",
                    "total_amount": b.total_amount,
                    "paid_amount": b.paid_amount,
                    "pending_amount": pending,
                    "age_days": max(0, (today - b.bill_date).days),
                    "status": b.status,
                }
            )
        return result

    def get_purchase_party_ledger(self, db: Session, party_id: int) -> dict:
        party = db.query(PartyAccount).filter(PartyAccount.id == party_id, PartyAccount.is_deleted.is_(False)).first()
        if not party:
            raise LookupError("Party not found")

        bills = db.query(PurchaseBill).filter(PurchaseBill.party_id == party_id, PurchaseBill.status != "CANCELLED", PurchaseBill.is_deleted.is_(False)).all()
        payments = db.query(PaymentVoucher).filter(PaymentVoucher.party_id == party_id, PaymentVoucher.status == "POSTED", PaymentVoucher.is_deleted.is_(False)).all()

        events = []
        for b in bills:
            events.append((b.bill_date, b.id, "BILL", b.bill_number, f"{b.bill_category} Purchase Bill", Decimal("0.00"), b.total_amount))
        for p in payments:
            events.append((p.payment_date, p.id, "PAYMENT", p.voucher_number, f"{p.payment_mode} Payment" + (f" ({p.utr_number})" if p.utr_number else ""), p.amount, Decimal("0.00")))

        events.sort(key=lambda x: (x[0], 0 if x[2] == "BILL" else 1, x[1]))
        running = Decimal(str(party.opening_balance))
        total_billed = Decimal("0.00")
        total_settled = Decimal("0.00")
        entries = []
        for txn_date, _, txn_type, voucher_no, particulars, debit, credit in events:
            running = (running + credit - debit).quantize(Decimal("0.01"))
            total_billed += credit
            total_settled += debit
            entries.append(
                {
                    "txn_date": txn_date,
                    "voucher_number": voucher_no,
                    "txn_type": txn_type,
                    "particulars": particulars,
                    "debit": debit,
                    "credit": credit,
                    "running_balance": running,
                }
            )

        return {
            "party_id": party.id,
            "party_name": party.name,
            "party_type": party.party_type,
            "opening_balance": party.opening_balance,
            "total_billed": total_billed.quantize(Decimal("0.01")),
            "total_settled": total_settled.quantize(Decimal("0.01")),
            "closing_balance": running,
            "entries": entries,
        }

    # ---------- Sales-Side Accounts ----------
    def create_sales_invoice(self, db: Session, data: dict, user_id: int) -> SalesInvoice:
        buyer = db.query(PartyAccount).filter(PartyAccount.id == data["buyer_id"], PartyAccount.is_deleted.is_(False)).first()
        if not buyer:
            raise LookupError("Buyer party not found")
        inv_date = data.get("invoice_date") or date.today()
        due_date = data.get("due_date") or inv_date
        weight_kg = Decimal(str(data["weight_kg"]))
        rate_per_kg = Decimal(str(data["rate_per_kg"]))
        subtotal = (weight_kg * rate_per_kg).quantize(Decimal("0.01"))
        gst = Decimal(str(data.get("gst_amount") or 0)).quantize(Decimal("0.01"))
        total = (subtotal + gst).quantize(Decimal("0.01"))

        inv = SalesInvoice(
            invoice_number=_next_number(db, SalesInvoice, "invoice_number", "SI", inv_date),
            invoice_date=inv_date,
            due_date=due_date,
            buyer_id=buyer.id,
            item_name=data["item_name"],
            bags_count=data.get("bags_count", 0),
            weight_kg=weight_kg,
            rate_per_kg=rate_per_kg,
            subtotal_amount=subtotal,
            gst_amount=gst,
            total_amount=total,
            paid_amount=Decimal("0.00"),
            status="UNPAID",
            notes=data.get("notes"),
            created_by=user_id,
            updated_by=user_id,
        )
        db.add(inv)
        db.flush()

        rec_coa = self._get_coa_by_code(db, "1101")
        sales_coa = self._get_coa_by_code(db, "4001")
        lines = [
            {"account_id": rec_coa.id, "party_id": buyer.id, "debit": total, "credit": Decimal("0.00"), "description": f"Receivable {inv.invoice_number}"},
            {"account_id": sales_coa.id, "party_id": buyer.id, "debit": Decimal("0.00"), "credit": subtotal, "description": f"Rice sale {inv.item_name}"},
        ]
        if gst > Decimal("0.00"):
            gst_coa = self._get_coa_by_code(db, "2102")
            lines.append({"account_id": gst_coa.id, "party_id": buyer.id, "debit": Decimal("0.00"), "credit": gst, "description": f"GST on {inv.invoice_number}"})

        je = self._post_journal(
            db,
            entry_date=inv_date,
            reference_type="SALES_INVOICE",
            reference_id=inv.id,
            narration=f"Sales invoice {inv.invoice_number} to {buyer.name}",
            lines=lines,
            user_id=user_id,
        )
        inv.journal_entry_id = je.id
        db.commit()
        db.refresh(inv)
        return inv

    def create_receipt_voucher(self, db: Session, data: dict, user_id: int) -> ReceiptVoucher:
        buyer = db.query(PartyAccount).filter(PartyAccount.id == data["buyer_id"], PartyAccount.is_deleted.is_(False)).first()
        if not buyer:
            raise LookupError("Buyer party not found")
        mode = data["payment_mode"].upper()
        settle_coa, bank = self._resolve_settlement_account(db, mode, data.get("bank_account_id"))
        amount = Decimal(str(data["amount"])).quantize(Decimal("0.01"))
        rec_date = data.get("receipt_date") or date.today()

        rv = ReceiptVoucher(
            receipt_number=_next_number(db, ReceiptVoucher, "receipt_number", "RV", rec_date),
            receipt_date=rec_date,
            buyer_id=buyer.id,
            payment_mode=mode,
            bank_account_id=bank.id if bank else None,
            amount=amount,
            allocated_amount=Decimal("0.00"),
            utr_number=data.get("utr_number"),
            notes=data.get("notes"),
            created_by=user_id,
            updated_by=user_id,
        )
        db.add(rv)
        db.flush()

        rec_coa = self._get_coa_by_code(db, "1101")
        je = self._post_journal(
            db,
            entry_date=rec_date,
            reference_type="RECEIPT_VOUCHER",
            reference_id=rv.id,
            narration=f"Receipt {rv.receipt_number} from {buyer.name} via {mode}",
            lines=[
                {"account_id": settle_coa.id, "bank_account_id": bank.id if bank else None, "debit": amount, "credit": Decimal("0.00"), "description": f"{mode} receipt {rv.receipt_number}"},
                {"account_id": rec_coa.id, "party_id": buyer.id, "debit": Decimal("0.00"), "credit": amount, "description": f"Received from {buyer.name}"},
            ],
            user_id=user_id,
        )
        rv.journal_entry_id = je.id

        if data.get("sales_invoice_id"):
            self._apply_settlement(db, rv, data["sales_invoice_id"], amount, rec_date, user_id)

        db.commit()
        db.refresh(rv)
        notification_service.notify_roles_safe(
            db,
            roles=["owner", "sales_dispatch_incharge"],
            title="Buyer Payment Received",
            body=f"Receipt {rv.receipt_number} of Rs {rv.amount} received via {rv.payment_mode}.",
            notification_type="RECEIPT_POSTED",
            data={"receipt_id": rv.id, "receipt_number": rv.receipt_number, "buyer_id": rv.buyer_id},
        )
        return rv

    def _apply_settlement(
        self,
        db: Session,
        rv: ReceiptVoucher,
        sales_invoice_id: int,
        settled_amount: Decimal,
        settled_date: date,
        user_id: int,
    ) -> SalesSettlement:
        inv = db.query(SalesInvoice).filter(SalesInvoice.id == sales_invoice_id, SalesInvoice.is_deleted.is_(False)).first()
        if not inv:
            raise LookupError("Sales invoice not found")
        if inv.buyer_id != rv.buyer_id:
            raise ValueError("Receipt and sales invoice belong to different buyers")
        unallocated = (rv.amount - rv.allocated_amount).quantize(Decimal("0.01"))
        if settled_amount > unallocated:
            raise ValueError(f"Settlement {settled_amount} exceeds unallocated receipt balance {unallocated}")
        pending_inv = (inv.total_amount - inv.paid_amount).quantize(Decimal("0.01"))
        if settled_amount > pending_inv:
            raise ValueError(f"Settlement {settled_amount} exceeds pending invoice balance {pending_inv}")

        rv.allocated_amount = (rv.allocated_amount + settled_amount).quantize(Decimal("0.01"))
        inv.paid_amount = (inv.paid_amount + settled_amount).quantize(Decimal("0.01"))
        inv.status = "PAID" if inv.paid_amount >= inv.total_amount else "PARTIAL"
        inv.updated_by = user_id

        settlement = SalesSettlement(
            receipt_voucher_id=rv.id,
            sales_invoice_id=inv.id,
            settled_amount=settled_amount,
            settled_date=settled_date,
            created_by=user_id,
            updated_by=user_id,
        )
        db.add(settlement)
        db.flush()
        return settlement

    def settle_sales(self, db: Session, data: dict, user_id: int) -> SalesSettlement:
        rv = db.query(ReceiptVoucher).filter(ReceiptVoucher.id == data["receipt_voucher_id"], ReceiptVoucher.is_deleted.is_(False)).first()
        if not rv:
            raise LookupError("Receipt voucher not found")
        settlement = self._apply_settlement(
            db,
            rv,
            data["sales_invoice_id"],
            Decimal(str(data["settled_amount"])).quantize(Decimal("0.01")),
            data.get("settled_date") or date.today(),
            user_id,
        )
        db.commit()
        db.refresh(settlement)
        return settlement

    def list_sales_invoices(self, db: Session, buyer_id: Optional[int] = None, overdue_only: bool = False, open_only: bool = False) -> list[SalesInvoice]:
        today = date.today()
        q = db.query(SalesInvoice).filter(SalesInvoice.is_deleted.is_(False))
        if buyer_id:
            q = q.filter(SalesInvoice.buyer_id == buyer_id)
        if open_only or overdue_only:
            q = q.filter(SalesInvoice.status.in_(["UNPAID", "PARTIAL"]))
        if overdue_only:
            q = q.filter(SalesInvoice.due_date < today)
        return q.order_by(SalesInvoice.due_date.asc(), SalesInvoice.id.desc()).all()

    def get_buyer_ledger(self, db: Session, buyer_id: int) -> dict:
        buyer = db.query(PartyAccount).filter(PartyAccount.id == buyer_id, PartyAccount.is_deleted.is_(False)).first()
        if not buyer:
            raise LookupError("Buyer not found")

        invoices = db.query(SalesInvoice).filter(SalesInvoice.buyer_id == buyer_id, SalesInvoice.status != "CANCELLED", SalesInvoice.is_deleted.is_(False)).all()
        receipts = db.query(ReceiptVoucher).filter(ReceiptVoucher.buyer_id == buyer_id, ReceiptVoucher.status == "POSTED", ReceiptVoucher.is_deleted.is_(False)).all()

        events = []
        for inv in invoices:
            events.append((inv.invoice_date, inv.id, "INVOICE", inv.invoice_number, f"Sales Invoice - {inv.item_name}", inv.total_amount, Decimal("0.00")))
        for rv in receipts:
            events.append((rv.receipt_date, rv.id, "RECEIPT", rv.receipt_number, f"{rv.payment_mode} Receipt" + (f" ({rv.utr_number})" if rv.utr_number else ""), Decimal("0.00"), rv.amount))

        events.sort(key=lambda x: (x[0], 0 if x[2] == "INVOICE" else 1, x[1]))
        running = Decimal(str(buyer.opening_balance))
        total_billed = Decimal("0.00")
        total_settled = Decimal("0.00")
        entries = []
        for txn_date, _, txn_type, voucher_no, particulars, debit, credit in events:
            running = (running + debit - credit).quantize(Decimal("0.01"))
            total_billed += debit
            total_settled += credit
            entries.append(
                {
                    "txn_date": txn_date,
                    "voucher_number": voucher_no,
                    "txn_type": txn_type,
                    "particulars": particulars,
                    "debit": debit,
                    "credit": credit,
                    "running_balance": running,
                }
            )

        return {
            "party_id": buyer.id,
            "party_name": buyer.name,
            "party_type": buyer.party_type,
            "opening_balance": buyer.opening_balance,
            "total_billed": total_billed.quantize(Decimal("0.01")),
            "total_settled": total_settled.quantize(Decimal("0.01")),
            "closing_balance": running,
            "entries": entries,
        }

    # ---------- General Accounts ----------
    def create_petty_cash(self, db: Session, data: dict, user_id: int) -> PettyCashEntry:
        entry_type = data["entry_type"].upper()
        if entry_type not in {"TOP_UP", "EXPENSE"}:
            raise ValueError("entry_type must be TOP_UP or EXPENSE")
        entry_date = data.get("entry_date") or date.today()
        amount = Decimal(str(data["amount"])).quantize(Decimal("0.01"))
        petty_coa = self._get_coa_by_code(db, "1002")

        source_mode = (data.get("source_mode") or "CASH").upper()
        bank_id = None
        if entry_type == "TOP_UP":
            source_coa, bank = self._resolve_settlement_account(db, source_mode, data.get("bank_account_id"))
            bank_id = bank.id if bank else None
            lines = [
                {"account_id": petty_coa.id, "debit": amount, "credit": Decimal("0.00"), "description": data["description"]},
                {"account_id": source_coa.id, "bank_account_id": bank_id, "debit": Decimal("0.00"), "credit": amount, "description": f"Petty cash top-up via {source_mode}"},
            ]
        else:
            exp_coa = self._get_coa_by_code(db, "6004")
            lines = [
                {"account_id": exp_coa.id, "debit": amount, "credit": Decimal("0.00"), "description": data["description"]},
                {"account_id": petty_coa.id, "debit": Decimal("0.00"), "credit": amount, "description": data["description"]},
            ]

        entry = PettyCashEntry(
            voucher_number=_next_number(db, PettyCashEntry, "voucher_number", "PC", entry_date),
            entry_date=entry_date,
            entry_type=entry_type,
            source_mode=source_mode,
            bank_account_id=bank_id,
            amount=amount,
            paid_to=data.get("paid_to"),
            description=data["description"],
            created_by=user_id,
            updated_by=user_id,
        )
        db.add(entry)
        db.flush()

        je = self._post_journal(
            db,
            entry_date=entry_date,
            reference_type="PETTY_CASH",
            reference_id=entry.id,
            narration=f"Petty cash {entry_type} - {entry.description}",
            lines=lines,
            user_id=user_id,
        )
        entry.journal_entry_id = je.id
        db.commit()
        db.refresh(entry)
        return entry

    def list_petty_cash(self, db: Session) -> dict:
        entries = db.query(PettyCashEntry).filter(PettyCashEntry.is_deleted.is_(False), PettyCashEntry.status == "POSTED").order_by(PettyCashEntry.entry_date.desc(), PettyCashEntry.id.desc()).all()
        balance = Decimal("0.00")
        for e in entries:
            if e.entry_type == "TOP_UP":
                balance += e.amount
            else:
                balance -= e.amount
        return {"current_balance": balance.quantize(Decimal("0.01")), "entries": entries}

    def create_counter_sale(self, db: Session, data: dict, user_id: int) -> CounterSale:
        sale_date = data.get("sale_date") or date.today()
        weight_kg = Decimal(str(data["weight_kg"]))
        rate_per_kg = Decimal(str(data["rate_per_kg"]))
        total = (weight_kg * rate_per_kg).quantize(Decimal("0.01"))
        mode = data["payment_mode"].upper()
        settle_coa, bank = self._resolve_settlement_account(db, mode, data.get("bank_account_id"))
        counter_coa = self._get_coa_by_code(db, "4002")

        sale = CounterSale(
            receipt_number=_next_number(db, CounterSale, "receipt_number", "CS", sale_date),
            sale_date=sale_date,
            customer_name=data.get("customer_name"),
            customer_phone=data.get("customer_phone"),
            item_name=data["item_name"],
            bags_count=data.get("bags_count", 0),
            weight_kg=weight_kg,
            rate_per_kg=rate_per_kg,
            total_amount=total,
            payment_mode=mode,
            bank_account_id=bank.id if bank else None,
            created_by=user_id,
            updated_by=user_id,
        )
        db.add(sale)
        db.flush()

        je = self._post_journal(
            db,
            entry_date=sale_date,
            reference_type="COUNTER_SALE",
            reference_id=sale.id,
            narration=f"Counter sale {sale.receipt_number} - {sale.item_name}",
            lines=[
                {"account_id": settle_coa.id, "bank_account_id": bank.id if bank else None, "debit": total, "credit": Decimal("0.00"), "description": f"Counter sale {mode}"},
                {"account_id": counter_coa.id, "debit": Decimal("0.00"), "credit": total, "description": sale.item_name},
            ],
            user_id=user_id,
        )
        sale.journal_entry_id = je.id
        db.commit()
        db.refresh(sale)
        return sale

    def create_bank_transaction(self, db: Session, data: dict, user_id: int) -> BankTransaction:
        txn_type = data["txn_type"].upper()
        if txn_type not in {"DEPOSIT", "WITHDRAWAL"}:
            raise ValueError("txn_type must be DEPOSIT or WITHDRAWAL")
        bank = db.query(BankAccount).filter(BankAccount.id == data["bank_account_id"], BankAccount.is_deleted.is_(False)).first()
        if not bank:
            raise LookupError("Bank account not found")
        txn_date = data.get("txn_date") or date.today()
        amount = Decimal(str(data["amount"])).quantize(Decimal("0.01"))
        cash_coa = self._get_coa_by_code(db, "1001")
        bank_coa = db.query(ChartOfAccount).filter(ChartOfAccount.id == bank.coa_account_id).first() or self._get_coa_by_code(db, "1003")

        txn = BankTransaction(
            txn_number=_next_number(db, BankTransaction, "txn_number", "BT", txn_date),
            txn_date=txn_date,
            txn_type=txn_type,
            bank_account_id=bank.id,
            amount=amount,
            reference_no=data.get("reference_no"),
            description=data["description"],
            created_by=user_id,
            updated_by=user_id,
        )
        db.add(txn)
        db.flush()

        if txn_type == "DEPOSIT":
            lines = [
                {"account_id": bank_coa.id, "bank_account_id": bank.id, "debit": amount, "credit": Decimal("0.00"), "description": data["description"]},
                {"account_id": cash_coa.id, "debit": Decimal("0.00"), "credit": amount, "description": f"Cash deposited to {bank.bank_name}"},
            ]
        else:
            lines = [
                {"account_id": cash_coa.id, "debit": amount, "credit": Decimal("0.00"), "description": f"Cash withdrawn from {bank.bank_name}"},
                {"account_id": bank_coa.id, "bank_account_id": bank.id, "debit": Decimal("0.00"), "credit": amount, "description": data["description"]},
            ]

        je = self._post_journal(
            db,
            entry_date=txn_date,
            reference_type="BANK_TXN",
            reference_id=txn.id,
            narration=f"Bank {txn_type} {txn.txn_number} - {bank.bank_name}",
            lines=lines,
            user_id=user_id,
        )
        txn.journal_entry_id = je.id
        db.commit()
        db.refresh(txn)
        return txn

    def list_reconciliation_records(self, db: Session, bank_account_id: Optional[int] = None, reconciled_only: Optional[bool] = None) -> list[dict]:
        rows: list[dict] = []

        def _match(rec) -> bool:
            if bank_account_id and rec.bank_account_id != bank_account_id:
                return False
            if reconciled_only is not None and rec.is_reconciled != reconciled_only:
                return False
            return True

        for pv in db.query(PaymentVoucher).filter(PaymentVoucher.bank_account_id.isnot(None), PaymentVoucher.status == "POSTED").all():
            if _match(pv):
                rows.append({"record_type": "PAYMENT_VOUCHER", "record_id": pv.id, "voucher_number": pv.voucher_number, "txn_date": pv.payment_date, "bank_account_id": pv.bank_account_id, "direction": "OUTFLOW", "amount": pv.amount, "utr_or_ref": pv.utr_number, "is_reconciled": pv.is_reconciled, "reconciled_date": pv.reconciled_date, "bank_statement_ref": pv.bank_statement_ref})

        for rv in db.query(ReceiptVoucher).filter(ReceiptVoucher.bank_account_id.isnot(None), ReceiptVoucher.status == "POSTED").all():
            if _match(rv):
                rows.append({"record_type": "RECEIPT_VOUCHER", "record_id": rv.id, "voucher_number": rv.receipt_number, "txn_date": rv.receipt_date, "bank_account_id": rv.bank_account_id, "direction": "INFLOW", "amount": rv.amount, "utr_or_ref": rv.utr_number, "is_reconciled": rv.is_reconciled, "reconciled_date": rv.reconciled_date, "bank_statement_ref": rv.bank_statement_ref})

        for bt in db.query(BankTransaction).filter(BankTransaction.status == "POSTED").all():
            if _match(bt):
                rows.append({"record_type": "BANK_TRANSACTION", "record_id": bt.id, "voucher_number": bt.txn_number, "txn_date": bt.txn_date, "bank_account_id": bt.bank_account_id, "direction": "INFLOW" if bt.txn_type == "DEPOSIT" else "OUTFLOW", "amount": bt.amount, "utr_or_ref": bt.reference_no, "is_reconciled": bt.is_reconciled, "reconciled_date": bt.reconciled_date, "bank_statement_ref": bt.bank_statement_ref})

        for ev in db.query(ExpenseVoucher).filter(ExpenseVoucher.bank_account_id.isnot(None), ExpenseVoucher.status == "POSTED").all():
            if _match(ev):
                rows.append({"record_type": "EXPENSE_VOUCHER", "record_id": ev.id, "voucher_number": ev.voucher_number, "txn_date": ev.expense_date, "bank_account_id": ev.bank_account_id, "direction": "OUTFLOW", "amount": ev.amount, "utr_or_ref": ev.bill_reference, "is_reconciled": ev.is_reconciled, "reconciled_date": ev.reconciled_date, "bank_statement_ref": ev.bank_statement_ref})

        rows.sort(key=lambda r: r["txn_date"], reverse=True)
        return rows

    def reconcile_record(self, db: Session, data: dict, user_id: int) -> dict:
        model_map = {
            "PAYMENT_VOUCHER": PaymentVoucher,
            "RECEIPT_VOUCHER": ReceiptVoucher,
            "BANK_TRANSACTION": BankTransaction,
            "EXPENSE_VOUCHER": ExpenseVoucher,
        }
        rtype = data["record_type"].upper()
        if rtype not in model_map:
            raise ValueError("Invalid record_type for bank reconciliation")
        rec = db.query(model_map[rtype]).filter(model_map[rtype].id == data["record_id"]).first()
        if not rec:
            raise LookupError(f"{rtype} {data['record_id']} not found")
        if not rec.bank_account_id:
            raise ValueError("Cash record cannot be bank reconciled")

        rec.is_reconciled = True
        rec.reconciled_date = data.get("reconciled_date") or date.today()
        rec.bank_statement_ref = data["bank_statement_ref"]
        rec.updated_by = user_id
        db.commit()
        return {"status": "reconciled", "record_type": rtype, "record_id": rec.id, "reconciled_date": rec.reconciled_date, "bank_statement_ref": rec.bank_statement_ref}

    def create_expense_voucher(self, db: Session, data: dict, user_id: int) -> ExpenseVoucher:
        category = data["category"].upper()
        if category not in EXPENSE_CATEGORY_CODE:
            raise ValueError("category must be ELECTRICITY, LABOUR, MAINTENANCE, or OTHER")
        if data.get("attendance_statement_id"):
            stmt = db.query(MonthlyAttendanceStatement).filter(MonthlyAttendanceStatement.id == data["attendance_statement_id"]).first()
            if not stmt:
                raise LookupError("MonthlyAttendanceStatement not found")

        exp_date = data.get("expense_date") or date.today()
        mode = data["payment_mode"].upper()
        settle_coa, bank = self._resolve_settlement_account(db, mode, data.get("bank_account_id"))
        exp_coa = self._get_coa_by_code(db, EXPENSE_CATEGORY_CODE[category])
        amount = Decimal(str(data["amount"])).quantize(Decimal("0.01"))

        ev = ExpenseVoucher(
            voucher_number=_next_number(db, ExpenseVoucher, "voucher_number", "EV", exp_date),
            expense_date=exp_date,
            category=category,
            vendor_name=data["vendor_name"],
            bill_reference=data.get("bill_reference"),
            attendance_statement_id=data.get("attendance_statement_id"),
            amount=amount,
            payment_mode=mode,
            bank_account_id=bank.id if bank else None,
            description=data.get("description"),
            created_by=user_id,
            updated_by=user_id,
        )
        db.add(ev)
        db.flush()

        je = self._post_journal(
            db,
            entry_date=exp_date,
            reference_type="EXPENSE_VOUCHER",
            reference_id=ev.id,
            narration=f"{category} expense {ev.voucher_number} - {ev.vendor_name}",
            lines=[
                {"account_id": exp_coa.id, "debit": amount, "credit": Decimal("0.00"), "description": ev.description or ev.vendor_name},
                {"account_id": settle_coa.id, "bank_account_id": bank.id if bank else None, "debit": Decimal("0.00"), "credit": amount, "description": f"{mode} expense {ev.voucher_number}"},
            ],
            user_id=user_id,
        )
        ev.journal_entry_id = je.id
        db.commit()
        db.refresh(ev)
        return ev

    # ---------- Reports ----------
    def get_stock_summary(self, db: Session) -> dict:
        inward_kg, inward_val = db.query(
            func.coalesce(func.sum(InwardInvoice.net_weight_kg), 0),
            func.coalesce(func.sum(InwardInvoice.total_amount), 0),
        ).one()
        sales_kg, sales_val = db.query(
            func.coalesce(func.sum(SalesInvoice.weight_kg), 0),
            func.coalesce(func.sum(SalesInvoice.total_amount), 0),
        ).filter(SalesInvoice.status != "CANCELLED").one()
        counter_kg, counter_val = db.query(
            func.coalesce(func.sum(CounterSale.weight_kg), 0),
            func.coalesce(func.sum(CounterSale.total_amount), 0),
        ).filter(CounterSale.status == "POSTED").one()

        inward_kg = Decimal(str(inward_kg)).quantize(Decimal("0.01"))
        sales_kg = Decimal(str(sales_kg)).quantize(Decimal("0.01"))
        counter_kg = Decimal(str(counter_kg)).quantize(Decimal("0.01"))
        return {
            "as_of_date": date.today(),
            "inward_paddy_kg": inward_kg,
            "inward_paddy_value": Decimal(str(inward_val)).quantize(Decimal("0.01")),
            "credit_sales_kg": sales_kg,
            "credit_sales_value": Decimal(str(sales_val)).quantize(Decimal("0.01")),
            "counter_sales_kg": counter_kg,
            "counter_sales_value": Decimal(str(counter_val)).quantize(Decimal("0.01")),
            "net_stock_kg": (inward_kg - sales_kg - counter_kg).quantize(Decimal("0.01")),
        }

    def get_day_book(self, db: Session, from_date: date, to_date: date) -> dict:
        entries = (
            db.query(JournalEntry)
            .filter(JournalEntry.entry_date >= from_date, JournalEntry.entry_date <= to_date, JournalEntry.is_deleted.is_(False))
            .order_by(JournalEntry.entry_date.asc(), JournalEntry.id.asc())
            .all()
        )
        rows = []
        grand_debit = Decimal("0.00")
        grand_credit = Decimal("0.00")
        for je in entries:
            d_sum = sum((l.debit for l in je.lines), Decimal("0.00"))
            c_sum = sum((l.credit for l in je.lines), Decimal("0.00"))
            grand_debit += d_sum
            grand_credit += c_sum
            rows.append(
                {
                    "entry_number": je.entry_number,
                    "entry_date": je.entry_date,
                    "reference_type": je.reference_type,
                    "reference_id": je.reference_id,
                    "narration": je.narration,
                    "total_debit": d_sum.quantize(Decimal("0.01")),
                    "total_credit": c_sum.quantize(Decimal("0.01")),
                }
            )
        return {
            "from_date": from_date,
            "to_date": to_date,
            "total_debit": grand_debit.quantize(Decimal("0.01")),
            "total_credit": grand_credit.quantize(Decimal("0.01")),
            "entries": rows,
        }

    def get_trial_balance(self, db: Session, as_of_date: date) -> dict:
        self.ensure_default_coa(db)
        rows = (
            db.query(
                ChartOfAccount.id,
                ChartOfAccount.code,
                ChartOfAccount.name,
                ChartOfAccount.account_type,
                func.coalesce(func.sum(JournalLine.debit), 0),
                func.coalesce(func.sum(JournalLine.credit), 0),
            )
            .outerjoin(JournalLine, JournalLine.account_id == ChartOfAccount.id)
            .outerjoin(JournalEntry, (JournalEntry.id == JournalLine.journal_entry_id) & (JournalEntry.entry_date <= as_of_date))
            .group_by(ChartOfAccount.id)
            .order_by(ChartOfAccount.code.asc())
            .all()
        )
        accounts = []
        total_debit = Decimal("0.00")
        total_credit = Decimal("0.00")
        for acc_id, code, name, acc_type, d_sum, c_sum in rows:
            d = Decimal(str(d_sum)).quantize(Decimal("0.01"))
            c = Decimal(str(c_sum)).quantize(Decimal("0.01"))
            if d == Decimal("0.00") and c == Decimal("0.00"):
                continue
            total_debit += d
            total_credit += c
            accounts.append(
                {
                    "account_id": acc_id,
                    "code": code,
                    "name": name,
                    "account_type": acc_type,
                    "debit_total": d,
                    "credit_total": c,
                    "net_balance": (d - c).quantize(Decimal("0.01")),
                }
            )
        return {
            "as_of_date": as_of_date,
            "total_debit": total_debit.quantize(Decimal("0.01")),
            "total_credit": total_credit.quantize(Decimal("0.01")),
            "is_balanced": total_debit == total_credit,
            "accounts": accounts,
        }

    def get_profit_and_loss(self, db: Session, from_date: date, to_date: date) -> dict:
        rows = (
            db.query(
                ChartOfAccount.code,
                ChartOfAccount.name,
                ChartOfAccount.account_type,
                ChartOfAccount.sub_type,
                func.coalesce(func.sum(JournalLine.debit), 0),
                func.coalesce(func.sum(JournalLine.credit), 0),
            )
            .join(JournalLine, JournalLine.account_id == ChartOfAccount.id)
            .join(JournalEntry, JournalEntry.id == JournalLine.journal_entry_id)
            .filter(
                ChartOfAccount.account_type.in_(["INCOME", "EXPENSE"]),
                JournalEntry.entry_date >= from_date,
                JournalEntry.entry_date <= to_date,
            )
            .group_by(ChartOfAccount.id)
            .order_by(ChartOfAccount.code.asc())
            .all()
        )
        income_items = []
        cogs_items = []
        opex_items = []
        total_income = Decimal("0.00")
        total_cogs = Decimal("0.00")
        total_opex = Decimal("0.00")

        for code, name, acc_type, sub_type, d_sum, c_sum in rows:
            d = Decimal(str(d_sum))
            c = Decimal(str(c_sum))
            if acc_type == "INCOME":
                amt = (c - d).quantize(Decimal("0.01"))
                total_income += amt
                income_items.append({"code": code, "name": name, "amount": amt})
            else:
                amt = (d - c).quantize(Decimal("0.01"))
                if sub_type == "COGS":
                    total_cogs += amt
                    cogs_items.append({"code": code, "name": name, "amount": amt})
                else:
                    total_opex += amt
                    opex_items.append({"code": code, "name": name, "amount": amt})

        gross_profit = (total_income - total_cogs).quantize(Decimal("0.01"))
        net_profit = (gross_profit - total_opex).quantize(Decimal("0.01"))
        return {
            "from_date": from_date,
            "to_date": to_date,
            "total_income": total_income.quantize(Decimal("0.01")),
            "total_direct_cost": total_cogs.quantize(Decimal("0.01")),
            "gross_profit": gross_profit,
            "total_operating_expense": total_opex.quantize(Decimal("0.01")),
            "net_profit": net_profit,
            "income_breakdown": income_items,
            "direct_cost_breakdown": cogs_items,
            "operating_expense_breakdown": opex_items,
        }

    def get_dashboard_summary(self, db: Session, target_date: date) -> dict:
        """Aggregated Accounts & Finance dashboard across payables, receivables, cash/bank, and expenses."""
        from app.staff.gate_guard.models import GateInwardEntry
        from app.staff.inward.models import InwardInvoice

        pending_bills = (
            db.query(PurchaseBill)
            .filter(PurchaseBill.is_deleted.is_(False), PurchaseBill.status.in_(["UNPAID", "PARTIAL"]))
            .all()
        )
        total_payables = sum(((b.total_amount - b.paid_amount) for b in pending_bills), Decimal("0.00"))
        today_payouts = (
            db.query(func.coalesce(func.sum(PaymentVoucher.amount), 0))
            .filter(
                PaymentVoucher.is_deleted.is_(False),
                PaymentVoucher.status == "POSTED",
                PaymentVoucher.payment_date == target_date,
            )
            .scalar()
            or 0
        )

        open_sales = (
            db.query(SalesInvoice)
            .filter(SalesInvoice.is_deleted.is_(False), SalesInvoice.status.in_(["UNPAID", "PARTIAL"]))
            .all()
        )
        total_receivables = sum(((s.total_amount - s.paid_amount) for s in open_sales), Decimal("0.00"))
        overdue_sales = [s for s in open_sales if s.due_date and s.due_date < target_date]
        overdue_amt = sum(((s.total_amount - s.paid_amount) for s in overdue_sales), Decimal("0.00"))

        today_receipts = (
            db.query(func.coalesce(func.sum(ReceiptVoucher.amount), 0))
            .filter(
                ReceiptVoucher.is_deleted.is_(False),
                ReceiptVoucher.status == "POSTED",
                ReceiptVoucher.receipt_date == target_date,
            )
            .scalar()
            or 0
        )

        banks = (
            db.query(BankAccount)
            .filter(BankAccount.is_deleted.is_(False), BankAccount.is_active.is_(True))
            .order_by(BankAccount.id.asc())
            .all()
        )
        total_bank_bal = sum((b.current_balance for b in banks), Decimal("0.00"))
        petty_bal = self.list_petty_cash(db)["current_balance"]

        unreconciled_pay = db.query(func.count(PaymentVoucher.id)).filter(
            PaymentVoucher.is_deleted.is_(False), PaymentVoucher.payment_mode != "CASH", PaymentVoucher.is_reconciled.is_(False)
        ).scalar() or 0
        unreconciled_rec = db.query(func.count(ReceiptVoucher.id)).filter(
            ReceiptVoucher.is_deleted.is_(False), ReceiptVoucher.payment_mode != "CASH", ReceiptVoucher.is_reconciled.is_(False)
        ).scalar() or 0
        unreconciled_bank = db.query(func.count(BankTransaction.id)).filter(
            BankTransaction.is_deleted.is_(False), BankTransaction.is_reconciled.is_(False)
        ).scalar() or 0

        today_expenses = (
            db.query(func.coalesce(func.sum(ExpenseVoucher.amount), 0))
            .filter(
                ExpenseVoucher.is_deleted.is_(False),
                ExpenseVoucher.status == "POSTED",
                ExpenseVoucher.expense_date == target_date,
            )
            .scalar()
            or 0
        )
        today_counter_sales = (
            db.query(func.coalesce(func.sum(CounterSale.total_amount), 0))
            .filter(
                CounterSale.is_deleted.is_(False),
                CounterSale.status == "POSTED",
                CounterSale.sale_date == target_date,
            )
            .scalar()
            or 0
        )
        pending_rate_inward = (
            db.query(func.count(InwardInvoice.id))
            .join(GateInwardEntry, InwardInvoice.inward_id == GateInwardEntry.id)
            .filter(
                GateInwardEntry.is_deleted.is_(False),
                GateInwardEntry.procurement_channel != "Government Tender",
                InwardInvoice.invoice_type.in_(["MATERIAL", "MATERIAL_COST", "VENDOR_PAYABLE"]),
                InwardInvoice.status != "FINALIZED",
                func.coalesce(InwardInvoice.rate_per_kg, 0) <= Decimal("0.00"),
            )
            .scalar()
            or 0
        )

        return {
            "target_date": target_date,
            "total_pending_payables_amount": total_payables.quantize(Decimal("0.01")),
            "pending_payables_bills_count": len(pending_bills),
            "today_payouts_amount": Decimal(str(today_payouts)).quantize(Decimal("0.01")),
            "total_receivables_amount": total_receivables.quantize(Decimal("0.01")),
            "overdue_receivables_amount": overdue_amt.quantize(Decimal("0.01")),
            "overdue_invoices_count": len(overdue_sales),
            "today_receipts_amount": Decimal(str(today_receipts)).quantize(Decimal("0.01")),
            "total_bank_balance": total_bank_bal.quantize(Decimal("0.01")),
            "petty_cash_balance": petty_bal,
            "unreconciled_transactions_count": int(unreconciled_pay + unreconciled_rec + unreconciled_bank),
            "today_expenses_amount": Decimal(str(today_expenses)).quantize(Decimal("0.01")),
            "today_counter_sales_amount": Decimal(str(today_counter_sales)).quantize(Decimal("0.01")),
            "pending_rate_entry_inward_count": int(pending_rate_inward),
            "bank_accounts": [
                {
                    "id": b.id,
                    "account_name": b.account_name,
                    "bank_name": b.bank_name,
                    "current_balance": b.current_balance,
                }
                for b in banks
            ],
        }


accounts_finance_service = AccountsFinanceService()
