from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class ChartOfAccountCreate(BaseModel):
    code: str = Field(min_length=2, max_length=20)
    name: str = Field(min_length=2, max_length=120)
    account_type: str  # ASSET, LIABILITY, EQUITY, INCOME, EXPENSE
    sub_type: str
    opening_balance: Decimal = Decimal("0.00")


class ChartOfAccountOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    account_type: str
    sub_type: str
    opening_balance: Decimal
    is_system: bool
    is_active: bool


class PartyAccountCreate(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    party_type: str  # FARMER, VENDOR, TRANSPORTER, COMMISSION_AGENT, BUYER
    phone: Optional[str] = None
    email: Optional[str] = None
    address: Optional[str] = None
    gstin: Optional[str] = None
    pan_number: Optional[str] = None
    bank_name: Optional[str] = None
    account_number: Optional[str] = None
    ifsc_code: Optional[str] = None
    credit_days: int = 0
    credit_limit: Decimal = Decimal("0.00")
    opening_balance: Decimal = Decimal("0.00")


class PartyAccountUpdate(BaseModel):
    name: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    address: Optional[str] = None
    gstin: Optional[str] = None
    pan_number: Optional[str] = None
    bank_name: Optional[str] = None
    account_number: Optional[str] = None
    ifsc_code: Optional[str] = None
    credit_days: Optional[int] = None
    credit_limit: Optional[Decimal] = None
    is_active: Optional[bool] = None


class PartyAccountOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    party_type: str
    phone: Optional[str] = None
    email: Optional[str] = None
    address: Optional[str] = None
    gstin: Optional[str] = None
    pan_number: Optional[str] = None
    bank_name: Optional[str] = None
    account_number: Optional[str] = None
    ifsc_code: Optional[str] = None
    credit_days: int
    credit_limit: Decimal
    opening_balance: Decimal
    is_active: bool


class BankAccountCreate(BaseModel):
    account_name: str = Field(min_length=2, max_length=120)
    bank_name: str = Field(min_length=2, max_length=120)
    account_number: str = Field(min_length=4, max_length=50)
    ifsc_code: str = Field(min_length=4, max_length=20)
    branch_name: Optional[str] = None
    opening_balance: Decimal = Decimal("0.00")


class BankAccountOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    account_name: str
    bank_name: str
    account_number: str
    ifsc_code: str
    branch_name: Optional[str] = None
    coa_account_id: int
    opening_balance: Decimal
    is_active: bool


class JournalLineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    account_id: int
    account_code: Optional[str] = None
    account_name: Optional[str] = None
    party_id: Optional[int] = None
    bank_account_id: Optional[int] = None
    debit: Decimal
    credit: Decimal
    description: Optional[str] = None


class JournalEntryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    entry_number: str
    entry_date: date
    financial_year: str
    reference_type: str
    reference_id: Optional[int] = None
    narration: str
    is_reversed: bool
    lines: list[JournalLineOut] = []


# ---------- Purchase-Side ----------
class PurchaseBillCreate(BaseModel):
    bill_date: Optional[date] = None
    due_date: Optional[date] = None
    bill_category: str  # FARMER, TRANSPORT, COMMISSION, VENDOR
    party_id: int
    inward_invoice_id: Optional[int] = None
    quantity_kg: Decimal = Decimal("0.00")
    rate_per_kg: Decimal = Decimal("0.00")
    gross_amount: Optional[Decimal] = None
    tds_amount: Decimal = Decimal("0.00")
    notes: Optional[str] = None


class PurchaseBillOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    bill_number: str
    bill_date: date
    due_date: Optional[date] = None
    bill_category: str
    party_id: int
    party_name: Optional[str] = None
    inward_invoice_id: Optional[int] = None
    quantity_kg: Decimal
    rate_per_kg: Decimal
    gross_amount: Decimal
    tds_amount: Decimal
    total_amount: Decimal
    paid_amount: Decimal
    pending_amount: Decimal = Decimal("0.00")
    status: str
    notes: Optional[str] = None


class PaymentVoucherCreate(BaseModel):
    payment_date: Optional[date] = None
    payment_category: str  # FARMER, TRANSPORT, COMMISSION, VENDOR
    party_id: int
    purchase_bill_id: Optional[int] = None
    payment_mode: str  # CASH, RTGS, NEFT, IMPS, UPI, CHEQUE
    bank_account_id: Optional[int] = None
    amount: Decimal = Field(gt=0)
    utr_number: Optional[str] = None
    beneficiary_account_no: Optional[str] = None
    beneficiary_ifsc: Optional[str] = None
    transfer_date: Optional[date] = None
    bank_status: Optional[str] = None
    notes: Optional[str] = None


class PaymentVoucherOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    voucher_number: str
    payment_date: date
    payment_category: str
    party_id: int
    party_name: Optional[str] = None
    purchase_bill_id: Optional[int] = None
    payment_mode: str
    bank_account_id: Optional[int] = None
    amount: Decimal
    utr_number: Optional[str] = None
    beneficiary_account_no: Optional[str] = None
    beneficiary_ifsc: Optional[str] = None
    transfer_date: Optional[date] = None
    bank_status: str
    is_reconciled: bool
    reconciled_date: Optional[date] = None
    bank_statement_ref: Optional[str] = None
    status: str
    notes: Optional[str] = None


class LedgerRow(BaseModel):
    txn_date: date
    voucher_number: str
    txn_type: str
    particulars: str
    debit: Decimal
    credit: Decimal
    running_balance: Decimal


class PartyLedgerOut(BaseModel):
    party_id: int
    party_name: str
    party_type: str
    opening_balance: Decimal
    total_billed: Decimal
    total_settled: Decimal
    closing_balance: Decimal
    entries: list[LedgerRow]


class PendingPayableOut(BaseModel):
    bill_id: int
    bill_number: str
    bill_date: date
    due_date: Optional[date] = None
    bill_category: str
    party_id: int
    party_name: str
    total_amount: Decimal
    paid_amount: Decimal
    pending_amount: Decimal
    age_days: int
    status: str


# ---------- Sales-Side ----------
class SalesInvoiceCreate(BaseModel):
    invoice_date: Optional[date] = None
    due_date: Optional[date] = None
    buyer_id: int
    item_name: str = Field(min_length=2, max_length=150)
    bags_count: int = Field(ge=0, default=0)
    weight_kg: Decimal = Field(gt=0)
    rate_per_kg: Decimal = Field(gt=0)
    gst_amount: Decimal = Decimal("0.00")
    notes: Optional[str] = None


class SalesInvoiceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    invoice_number: str
    invoice_date: date
    due_date: date
    buyer_id: int
    buyer_name: Optional[str] = None
    item_name: str
    bags_count: int
    weight_kg: Decimal
    rate_per_kg: Decimal
    subtotal_amount: Decimal
    gst_amount: Decimal
    total_amount: Decimal
    paid_amount: Decimal
    pending_amount: Decimal = Decimal("0.00")
    days_overdue: int = 0
    status: str
    notes: Optional[str] = None


class ReceiptVoucherCreate(BaseModel):
    receipt_date: Optional[date] = None
    buyer_id: int
    payment_mode: str  # CASH, RTGS, NEFT, IMPS, UPI, CHEQUE
    bank_account_id: Optional[int] = None
    amount: Decimal = Field(gt=0)
    utr_number: Optional[str] = None
    sales_invoice_id: Optional[int] = None
    notes: Optional[str] = None


class ReceiptVoucherOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    receipt_number: str
    receipt_date: date
    buyer_id: int
    buyer_name: Optional[str] = None
    payment_mode: str
    bank_account_id: Optional[int] = None
    amount: Decimal
    allocated_amount: Decimal
    unallocated_amount: Decimal = Decimal("0.00")
    utr_number: Optional[str] = None
    is_reconciled: bool
    reconciled_date: Optional[date] = None
    bank_statement_ref: Optional[str] = None
    status: str
    notes: Optional[str] = None


class SalesSettlementCreate(BaseModel):
    receipt_voucher_id: int
    sales_invoice_id: int
    settled_amount: Decimal = Field(gt=0)
    settled_date: Optional[date] = None


class SalesSettlementOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    receipt_voucher_id: int
    sales_invoice_id: int
    settled_amount: Decimal
    settled_date: date


# ---------- General Accounts ----------
class PettyCashCreate(BaseModel):
    entry_date: Optional[date] = None
    entry_type: str  # TOP_UP, EXPENSE
    source_mode: str = "CASH"  # CASH, BANK (used for TOP_UP)
    bank_account_id: Optional[int] = None
    amount: Decimal = Field(gt=0)
    paid_to: Optional[str] = None
    description: str = Field(min_length=2, max_length=255)


class PettyCashOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    voucher_number: str
    entry_date: date
    entry_type: str
    source_mode: str
    bank_account_id: Optional[int] = None
    amount: Decimal
    paid_to: Optional[str] = None
    description: str
    status: str


class PettyCashListOut(BaseModel):
    current_balance: Decimal
    entries: list[PettyCashOut]


class CounterSaleCreate(BaseModel):
    sale_date: Optional[date] = None
    customer_name: Optional[str] = None
    customer_phone: Optional[str] = None
    item_name: str = Field(min_length=2, max_length=150)
    bags_count: int = Field(ge=0, default=0)
    weight_kg: Decimal = Field(gt=0)
    rate_per_kg: Decimal = Field(gt=0)
    payment_mode: str  # CASH, UPI, BANK
    bank_account_id: Optional[int] = None


class CounterSaleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    receipt_number: str
    sale_date: date
    customer_name: Optional[str] = None
    customer_phone: Optional[str] = None
    item_name: str
    bags_count: int
    weight_kg: Decimal
    rate_per_kg: Decimal
    total_amount: Decimal
    payment_mode: str
    bank_account_id: Optional[int] = None
    status: str


class BankTransactionCreate(BaseModel):
    txn_date: Optional[date] = None
    txn_type: str  # DEPOSIT, WITHDRAWAL
    bank_account_id: int
    amount: Decimal = Field(gt=0)
    reference_no: Optional[str] = None
    description: str = Field(min_length=2, max_length=255)


class BankTransactionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    txn_number: str
    txn_date: date
    txn_type: str
    bank_account_id: int
    amount: Decimal
    reference_no: Optional[str] = None
    description: str
    is_reconciled: bool
    reconciled_date: Optional[date] = None
    bank_statement_ref: Optional[str] = None
    status: str


class ReconcileRequest(BaseModel):
    record_type: str  # PAYMENT_VOUCHER, RECEIPT_VOUCHER, BANK_TRANSACTION, EXPENSE_VOUCHER
    record_id: int
    reconciled_date: Optional[date] = None
    bank_statement_ref: str = Field(min_length=2, max_length=100)


class ReconciliationRecordOut(BaseModel):
    record_type: str
    record_id: int
    voucher_number: str
    txn_date: date
    bank_account_id: Optional[int] = None
    direction: str  # INFLOW, OUTFLOW
    amount: Decimal
    utr_or_ref: Optional[str] = None
    is_reconciled: bool
    reconciled_date: Optional[date] = None
    bank_statement_ref: Optional[str] = None


class ExpenseVoucherCreate(BaseModel):
    expense_date: Optional[date] = None
    category: str  # ELECTRICITY, LABOUR, MAINTENANCE, OTHER
    vendor_name: str = Field(min_length=2, max_length=150)
    bill_reference: Optional[str] = None
    attendance_statement_id: Optional[int] = None
    amount: Decimal = Field(gt=0)
    payment_mode: str  # CASH, PETTY_CASH, BANK, RTGS, NEFT, UPI, CHEQUE
    bank_account_id: Optional[int] = None
    description: Optional[str] = None


class ExpenseVoucherOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    voucher_number: str
    expense_date: date
    category: str
    vendor_name: str
    bill_reference: Optional[str] = None
    attendance_statement_id: Optional[int] = None
    amount: Decimal
    payment_mode: str
    bank_account_id: Optional[int] = None
    description: Optional[str] = None
    is_reconciled: bool
    status: str


# ---------- Financial Reports ----------
class StockSummaryOut(BaseModel):
    as_of_date: date
    inward_paddy_kg: Decimal
    inward_paddy_value: Decimal
    credit_sales_kg: Decimal
    credit_sales_value: Decimal
    counter_sales_kg: Decimal
    counter_sales_value: Decimal
    net_stock_kg: Decimal


class DayBookRow(BaseModel):
    entry_number: str
    entry_date: date
    reference_type: str
    reference_id: Optional[int] = None
    narration: str
    total_debit: Decimal
    total_credit: Decimal


class DayBookOut(BaseModel):
    from_date: date
    to_date: date
    total_debit: Decimal
    total_credit: Decimal
    entries: list[DayBookRow]


class TrialBalanceRow(BaseModel):
    account_id: int
    code: str
    name: str
    account_type: str
    debit_total: Decimal
    credit_total: Decimal
    net_balance: Decimal


class TrialBalanceOut(BaseModel):
    as_of_date: date
    total_debit: Decimal
    total_credit: Decimal
    is_balanced: bool
    accounts: list[TrialBalanceRow]


class ProfitAndLossLine(BaseModel):
    code: str
    name: str
    amount: Decimal


class ProfitAndLossOut(BaseModel):
    from_date: date
    to_date: date
    total_income: Decimal
    total_direct_cost: Decimal
    gross_profit: Decimal
    total_operating_expense: Decimal
    net_profit: Decimal
    income_breakdown: list[ProfitAndLossLine]
    direct_cost_breakdown: list[ProfitAndLossLine]
    operating_expense_breakdown: list[ProfitAndLossLine]


class AccountsBankQuickItem(BaseModel):
    id: int
    account_name: str
    bank_name: str
    current_balance: Decimal


class AccountsDashboardOut(BaseModel):
    target_date: date
    total_pending_payables_amount: Decimal
    pending_payables_bills_count: int
    today_payouts_amount: Decimal
    total_receivables_amount: Decimal
    overdue_receivables_amount: Decimal
    overdue_invoices_count: int
    today_receipts_amount: Decimal
    total_bank_balance: Decimal
    petty_cash_balance: Decimal
    unreconciled_transactions_count: int
    today_expenses_amount: Decimal
    today_counter_sales_amount: Decimal
    pending_rate_entry_inward_count: int
    bank_accounts: list[AccountsBankQuickItem] = []
