from datetime import date
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.accounts.models import (
    BankTransaction,
    CounterSale,
    ExpenseVoucher,
    ReceiptVoucher,
)
from app.accounts.schemas import (
    AccountsDashboardOut,
    BankAccountCreate,
    BankAccountOut,
    BankTransactionCreate,
    BankTransactionOut,
    ChartOfAccountCreate,
    ChartOfAccountOut,
    CounterSaleCreate,
    CounterSaleOut,
    DayBookOut,
    ExpenseVoucherCreate,
    ExpenseVoucherOut,
    PartyAccountCreate,
    PartyAccountOut,
    PartyAccountUpdate,
    PartyLedgerOut,
    PaymentVoucherCreate,
    PaymentVoucherOut,
    PendingPayableOut,
    PettyCashCreate,
    PettyCashListOut,
    PettyCashOut,
    ProfitAndLossOut,
    PurchaseBillCreate,
    PurchaseBillOut,
    ReceiptVoucherCreate,
    ReceiptVoucherOut,
    ReconcileRequest,
    ReconciliationRecordOut,
    SalesInvoiceCreate,
    SalesInvoiceOut,
    SalesSettlementCreate,
    SalesSettlementOut,
    StockSummaryOut,
    TrialBalanceOut,
)
from app.accounts.service import accounts_finance_service
from app.auth.deps import require_roles
from app.auth.models import User
from app.core.database import get_db

router = APIRouter(prefix="/accounts", tags=["Accounts & Finance"])


def _handle_err(e: Exception) -> HTTPException:
    if isinstance(e, LookupError):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


def _bill_out(b) -> PurchaseBillOut:
    return PurchaseBillOut(
        id=b.id,
        bill_number=b.bill_number,
        bill_date=b.bill_date,
        due_date=b.due_date,
        bill_category=b.bill_category,
        party_id=b.party_id,
        party_name=b.party.name if b.party else None,
        inward_invoice_id=b.inward_invoice_id,
        quantity_kg=b.quantity_kg,
        rate_per_kg=b.rate_per_kg,
        gross_amount=b.gross_amount,
        tds_amount=b.tds_amount,
        total_amount=b.total_amount,
        paid_amount=b.paid_amount,
        pending_amount=(b.total_amount - b.paid_amount).quantize(Decimal("0.01")),
        status=b.status,
        notes=b.notes,
    )


def _payment_out(p) -> PaymentVoucherOut:
    return PaymentVoucherOut(
        id=p.id,
        voucher_number=p.voucher_number,
        payment_date=p.payment_date,
        payment_category=p.payment_category,
        party_id=p.party_id,
        party_name=p.party.name if p.party else None,
        purchase_bill_id=p.purchase_bill_id,
        payment_mode=p.payment_mode,
        bank_account_id=p.bank_account_id,
        amount=p.amount,
        utr_number=p.utr_number,
        beneficiary_account_no=p.beneficiary_account_no,
        beneficiary_ifsc=p.beneficiary_ifsc,
        transfer_date=p.transfer_date,
        bank_status=p.bank_status,
        is_reconciled=p.is_reconciled,
        reconciled_date=p.reconciled_date,
        bank_statement_ref=p.bank_statement_ref,
        status=p.status,
        notes=p.notes,
    )


def _sales_inv_out(inv) -> SalesInvoiceOut:
    today = date.today()
    pending = (inv.total_amount - inv.paid_amount).quantize(Decimal("0.01"))
    overdue = max(0, (today - inv.due_date).days) if pending > Decimal("0.00") and inv.status != "CANCELLED" else 0
    return SalesInvoiceOut(
        id=inv.id,
        invoice_number=inv.invoice_number,
        invoice_date=inv.invoice_date,
        due_date=inv.due_date,
        buyer_id=inv.buyer_id,
        buyer_name=inv.buyer.name if inv.buyer else None,
        item_name=inv.item_name,
        bags_count=inv.bags_count,
        weight_kg=inv.weight_kg,
        rate_per_kg=inv.rate_per_kg,
        subtotal_amount=inv.subtotal_amount,
        gst_amount=inv.gst_amount,
        total_amount=inv.total_amount,
        paid_amount=inv.paid_amount,
        pending_amount=pending,
        days_overdue=overdue,
        status=inv.status,
        notes=inv.notes,
    )


def _receipt_out(rv) -> ReceiptVoucherOut:
    return ReceiptVoucherOut(
        id=rv.id,
        receipt_number=rv.receipt_number,
        receipt_date=rv.receipt_date,
        buyer_id=rv.buyer_id,
        buyer_name=rv.buyer.name if rv.buyer else None,
        payment_mode=rv.payment_mode,
        bank_account_id=rv.bank_account_id,
        amount=rv.amount,
        allocated_amount=rv.allocated_amount,
        unallocated_amount=(rv.amount - rv.allocated_amount).quantize(Decimal("0.01")),
        utr_number=rv.utr_number,
        is_reconciled=rv.is_reconciled,
        reconciled_date=rv.reconciled_date,
        bank_statement_ref=rv.bank_statement_ref,
        status=rv.status,
        notes=rv.notes,
    )


# ---------- Masters (COA, Parties, Bank Accounts) ----------
@router.get("/coa", response_model=list[ChartOfAccountOut])
def list_coa(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("accounts", "admin", "owner")),
):
    return accounts_finance_service.list_coa(db)


@router.post("/coa", response_model=ChartOfAccountOut, status_code=status.HTTP_201_CREATED)
def create_coa(
    payload: ChartOfAccountCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("accounts", "admin", "owner")),
):
    try:
        return accounts_finance_service.create_coa(db, payload.model_dump(), user.id)
    except (ValueError, LookupError) as e:
        raise _handle_err(e)


@router.get("/parties", response_model=list[PartyAccountOut])
def list_parties(
    party_type: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("accounts", "admin", "owner")),
):
    return accounts_finance_service.list_parties(db, party_type=party_type, search=search)


@router.post("/parties", response_model=PartyAccountOut, status_code=status.HTTP_201_CREATED)
def create_party(
    payload: PartyAccountCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("accounts", "admin", "owner")),
):
    try:
        return accounts_finance_service.create_party(db, payload.model_dump(), user.id)
    except (ValueError, LookupError) as e:
        raise _handle_err(e)


@router.patch("/parties/{party_id}", response_model=PartyAccountOut)
def update_party(
    party_id: int,
    payload: PartyAccountUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("accounts", "admin", "owner")),
):
    try:
        return accounts_finance_service.update_party(db, party_id, payload.model_dump(exclude_unset=True), user.id)
    except (ValueError, LookupError) as e:
        raise _handle_err(e)


@router.get("/banks", response_model=list[BankAccountOut])
def list_banks(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("accounts", "admin", "owner")),
):
    return accounts_finance_service.list_bank_accounts(db)


@router.post("/banks", response_model=BankAccountOut, status_code=status.HTTP_201_CREATED)
def create_bank(
    payload: BankAccountCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("accounts", "admin", "owner")),
):
    try:
        return accounts_finance_service.create_bank_account(db, payload.model_dump(), user.id)
    except (ValueError, LookupError) as e:
        raise _handle_err(e)


# ---------- Purchase-Side Accounts ----------
@router.post("/purchase/bills", response_model=PurchaseBillOut, status_code=status.HTTP_201_CREATED)
def create_purchase_bill(
    payload: PurchaseBillCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("accounts", "admin", "owner")),
):
    try:
        return _bill_out(accounts_finance_service.create_purchase_bill(db, payload.model_dump(), user.id))
    except (ValueError, LookupError) as e:
        raise _handle_err(e)


@router.get("/purchase/bills", response_model=list[PurchaseBillOut])
def list_purchase_bills(
    party_id: Optional[int] = Query(default=None),
    category: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("accounts", "admin", "owner")),
):
    return [_bill_out(b) for b in accounts_finance_service.list_purchase_bills(db, party_id=party_id, category=category)]


@router.post("/purchase/payments", response_model=PaymentVoucherOut, status_code=status.HTTP_201_CREATED)
def create_payment_voucher(
    payload: PaymentVoucherCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("accounts", "admin", "owner")),
):
    try:
        return _payment_out(accounts_finance_service.create_payment_voucher(db, payload.model_dump(), user.id))
    except (ValueError, LookupError) as e:
        raise _handle_err(e)


@router.get("/purchase/payments", response_model=list[PaymentVoucherOut])
def list_payment_vouchers(
    category: Optional[str] = Query(default=None),
    party_id: Optional[int] = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("accounts", "admin", "owner")),
):
    return [_payment_out(p) for p in accounts_finance_service.list_payment_vouchers(db, category=category, party_id=party_id)]


@router.get("/purchase/rtgs-neft", response_model=list[PaymentVoucherOut])
def list_rtgs_neft_records(
    party_id: Optional[int] = Query(default=None),
    bank_status: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("accounts", "admin", "owner")),
):
    return [_payment_out(p) for p in accounts_finance_service.list_rtgs_neft_records(db, party_id=party_id, bank_status=bank_status)]


@router.get("/purchase/pending-payables", response_model=list[PendingPayableOut])
def list_pending_payables(
    category: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("accounts", "admin", "owner")),
):
    return accounts_finance_service.list_pending_payables(db, category=category)


@router.get("/purchase/ledger/{party_id}", response_model=PartyLedgerOut)
def get_purchase_ledger(
    party_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("accounts", "admin", "owner")),
):
    try:
        return accounts_finance_service.get_purchase_party_ledger(db, party_id)
    except (ValueError, LookupError) as e:
        raise _handle_err(e)


# ---------- Sales-Side Accounts ----------
@router.post("/sales/invoices", response_model=SalesInvoiceOut, status_code=status.HTTP_201_CREATED)
def create_sales_invoice(
    payload: SalesInvoiceCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("accounts", "admin", "owner")),
):
    try:
        return _sales_inv_out(accounts_finance_service.create_sales_invoice(db, payload.model_dump(), user.id))
    except (ValueError, LookupError) as e:
        raise _handle_err(e)


@router.get("/sales/invoices", response_model=list[SalesInvoiceOut])
def list_sales_invoices(
    buyer_id: Optional[int] = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("accounts", "admin", "owner")),
):
    return [_sales_inv_out(inv) for inv in accounts_finance_service.list_sales_invoices(db, buyer_id=buyer_id)]


@router.post("/sales/receipts", response_model=ReceiptVoucherOut, status_code=status.HTTP_201_CREATED)
def create_receipt_voucher(
    payload: ReceiptVoucherCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("accounts", "admin", "owner")),
):
    try:
        return _receipt_out(accounts_finance_service.create_receipt_voucher(db, payload.model_dump(), user.id))
    except (ValueError, LookupError) as e:
        raise _handle_err(e)


@router.get("/sales/receipts", response_model=list[ReceiptVoucherOut])
def list_receipt_vouchers(
    buyer_id: Optional[int] = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("accounts", "admin", "owner")),
):
    q = db.query(ReceiptVoucher).filter(ReceiptVoucher.is_deleted.is_(False))
    if buyer_id:
        q = q.filter(ReceiptVoucher.buyer_id == buyer_id)
    return [_receipt_out(r) for r in q.order_by(ReceiptVoucher.receipt_date.desc(), ReceiptVoucher.id.desc()).all()]


@router.post("/sales/settle", response_model=SalesSettlementOut, status_code=status.HTTP_201_CREATED)
def settle_sales(
    payload: SalesSettlementCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("accounts", "admin", "owner")),
):
    try:
        return accounts_finance_service.settle_sales(db, payload.model_dump(), user.id)
    except (ValueError, LookupError) as e:
        raise _handle_err(e)


@router.get("/sales/receivables", response_model=list[SalesInvoiceOut])
def list_receivables(
    buyer_id: Optional[int] = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("accounts", "admin", "owner")),
):
    return [_sales_inv_out(inv) for inv in accounts_finance_service.list_sales_invoices(db, buyer_id=buyer_id, open_only=True)]


@router.get("/sales/overdue", response_model=list[SalesInvoiceOut])
def list_overdue_invoices(
    buyer_id: Optional[int] = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("accounts", "admin", "owner")),
):
    return [_sales_inv_out(inv) for inv in accounts_finance_service.list_sales_invoices(db, buyer_id=buyer_id, overdue_only=True)]


@router.get("/sales/ledger/{buyer_id}", response_model=PartyLedgerOut)
def get_buyer_ledger(
    buyer_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("accounts", "admin", "owner")),
):
    try:
        return accounts_finance_service.get_buyer_ledger(db, buyer_id)
    except (ValueError, LookupError) as e:
        raise _handle_err(e)


# ---------- General Accounts ----------
@router.post("/general/petty-cash", response_model=PettyCashOut, status_code=status.HTTP_201_CREATED)
def create_petty_cash(
    payload: PettyCashCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("accounts", "admin", "owner")),
):
    try:
        return accounts_finance_service.create_petty_cash(db, payload.model_dump(), user.id)
    except (ValueError, LookupError) as e:
        raise _handle_err(e)


@router.get("/general/petty-cash", response_model=PettyCashListOut)
def list_petty_cash(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("accounts", "admin", "owner")),
):
    return accounts_finance_service.list_petty_cash(db)


@router.post("/general/counter-sales", response_model=CounterSaleOut, status_code=status.HTTP_201_CREATED)
def create_counter_sale(
    payload: CounterSaleCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("accounts", "admin", "owner")),
):
    try:
        return accounts_finance_service.create_counter_sale(db, payload.model_dump(), user.id)
    except (ValueError, LookupError) as e:
        raise _handle_err(e)


@router.get("/general/counter-sales", response_model=list[CounterSaleOut])
def list_counter_sales(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("accounts", "admin", "owner")),
):
    return db.query(CounterSale).filter(CounterSale.is_deleted.is_(False)).order_by(CounterSale.sale_date.desc(), CounterSale.id.desc()).all()


@router.post("/general/bank-transactions", response_model=BankTransactionOut, status_code=status.HTTP_201_CREATED)
def create_bank_transaction(
    payload: BankTransactionCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("accounts", "admin", "owner")),
):
    try:
        return accounts_finance_service.create_bank_transaction(db, payload.model_dump(), user.id)
    except (ValueError, LookupError) as e:
        raise _handle_err(e)


@router.get("/general/bank-transactions", response_model=list[BankTransactionOut])
def list_bank_transactions(
    bank_account_id: Optional[int] = Query(default=None),
    txn_type: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("accounts", "admin", "owner")),
):
    q = db.query(BankTransaction).filter(BankTransaction.is_deleted.is_(False))
    if bank_account_id:
        q = q.filter(BankTransaction.bank_account_id == bank_account_id)
    if txn_type:
        q = q.filter(BankTransaction.txn_type == txn_type.upper())
    return q.order_by(BankTransaction.txn_date.desc(), BankTransaction.id.desc()).all()


@router.get("/general/reconciliation", response_model=list[ReconciliationRecordOut])
def list_reconciliation(
    bank_account_id: Optional[int] = Query(default=None),
    reconciled_only: Optional[bool] = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("accounts", "admin", "owner")),
):
    return accounts_finance_service.list_reconciliation_records(db, bank_account_id=bank_account_id, reconciled_only=reconciled_only)


@router.post("/general/reconcile")
def reconcile_record(
    payload: ReconcileRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("accounts", "admin", "owner")),
):
    try:
        return accounts_finance_service.reconcile_record(db, payload.model_dump(), user.id)
    except (ValueError, LookupError) as e:
        raise _handle_err(e)


@router.post("/general/expenses", response_model=ExpenseVoucherOut, status_code=status.HTTP_201_CREATED)
def create_expense(
    payload: ExpenseVoucherCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("accounts", "admin", "owner")),
):
    try:
        return accounts_finance_service.create_expense_voucher(db, payload.model_dump(), user.id)
    except (ValueError, LookupError) as e:
        raise _handle_err(e)


@router.get("/general/expenses", response_model=list[ExpenseVoucherOut])
def list_expenses(
    category: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("accounts", "admin", "owner")),
):
    q = db.query(ExpenseVoucher).filter(ExpenseVoucher.is_deleted.is_(False))
    if category:
        q = q.filter(ExpenseVoucher.category == category.upper())
    return q.order_by(ExpenseVoucher.expense_date.desc(), ExpenseVoucher.id.desc()).all()


@router.get("/dashboard", response_model=AccountsDashboardOut)
def get_accounts_dashboard(
    target_date: Optional[date] = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("accounts", "admin", "owner")),
):
    return accounts_finance_service.get_dashboard_summary(db, target_date or date.today())


# ---------- Financial Reports ----------
@router.get("/reports/stock-summary", response_model=StockSummaryOut)
def get_stock_summary(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("accounts", "admin", "owner")),
):
    return accounts_finance_service.get_stock_summary(db)


@router.get("/reports/day-book", response_model=DayBookOut)
def get_day_book(
    from_date: Optional[date] = Query(default=None),
    to_date: Optional[date] = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("accounts", "admin", "owner")),
):
    today = date.today()
    return accounts_finance_service.get_day_book(db, from_date or today, to_date or today)


@router.get("/reports/trial-balance", response_model=TrialBalanceOut)
def get_trial_balance(
    as_of_date: Optional[date] = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("accounts", "admin", "owner")),
):
    return accounts_finance_service.get_trial_balance(db, as_of_date or date.today())


@router.get("/reports/profit-and-loss", response_model=ProfitAndLossOut)
def get_profit_and_loss(
    from_date: Optional[date] = Query(default=None),
    to_date: Optional[date] = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("accounts", "admin", "owner")),
):
    today = date.today()
    start = from_date or date(today.year if today.month >= 4 else today.year - 1, 4, 1)
    return accounts_finance_service.get_profit_and_loss(db, start, to_date or today)
