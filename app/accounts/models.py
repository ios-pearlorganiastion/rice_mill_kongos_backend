from datetime import date
from decimal import Decimal
from typing import Optional

from sqlalchemy import (
    Boolean,
    Date,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.base_model import AuditMixin
from app.core.database import Base


class ChartOfAccount(Base, AuditMixin):
    __tablename__ = "chart_of_accounts"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    account_type: Mapped[str] = mapped_column(String(20), nullable=False, index=True)  # ASSET, LIABILITY, EQUITY, INCOME, EXPENSE
    sub_type: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    opening_balance: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"), nullable=False)
    is_system: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class PartyAccount(Base, AuditMixin):
    __tablename__ = "party_accounts"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False, index=True)
    party_type: Mapped[str] = mapped_column(String(30), nullable=False, index=True)  # FARMER, VENDOR, TRANSPORTER, COMMISSION_AGENT, BUYER
    phone: Mapped[Optional[str]] = mapped_column(String(20), nullable=True, index=True)
    email: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    address: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    gstin: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    pan_number: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    bank_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    account_number: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    ifsc_code: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    credit_days: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    credit_limit: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"), nullable=False)
    opening_balance: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class BankAccount(Base, AuditMixin):
    __tablename__ = "bank_accounts"

    id: Mapped[int] = mapped_column(primary_key=True)
    account_name: Mapped[str] = mapped_column(String(120), nullable=False)
    bank_name: Mapped[str] = mapped_column(String(120), nullable=False)
    account_number: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    ifsc_code: Mapped[str] = mapped_column(String(20), nullable=False)
    branch_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    coa_account_id: Mapped[int] = mapped_column(ForeignKey("chart_of_accounts.id"), nullable=False, index=True)
    opening_balance: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    coa_account: Mapped["ChartOfAccount"] = relationship()


class JournalEntry(Base, AuditMixin):
    __tablename__ = "journal_entries"

    id: Mapped[int] = mapped_column(primary_key=True)
    entry_number: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    entry_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    financial_year: Mapped[str] = mapped_column(String(10), nullable=False, index=True)
    reference_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    reference_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    narration: Mapped[str] = mapped_column(Text, nullable=False)
    is_reversed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    reversed_entry_id: Mapped[Optional[int]] = mapped_column(ForeignKey("journal_entries.id"), nullable=True)

    lines: Mapped[list["JournalLine"]] = relationship(
        back_populates="journal_entry",
        cascade="all, delete-orphan",
    )


class JournalLine(Base):
    __tablename__ = "journal_lines"

    id: Mapped[int] = mapped_column(primary_key=True)
    journal_entry_id: Mapped[int] = mapped_column(
        ForeignKey("journal_entries.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    account_id: Mapped[int] = mapped_column(ForeignKey("chart_of_accounts.id"), nullable=False, index=True)
    party_id: Mapped[Optional[int]] = mapped_column(ForeignKey("party_accounts.id"), nullable=True, index=True)
    bank_account_id: Mapped[Optional[int]] = mapped_column(ForeignKey("bank_accounts.id"), nullable=True, index=True)
    debit: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"), nullable=False)
    credit: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    journal_entry: Mapped["JournalEntry"] = relationship(back_populates="lines")
    account: Mapped["ChartOfAccount"] = relationship()


class PurchaseBill(Base, AuditMixin):
    __tablename__ = "purchase_bills"

    id: Mapped[int] = mapped_column(primary_key=True)
    bill_number: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    bill_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    due_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True, index=True)
    bill_category: Mapped[str] = mapped_column(String(30), nullable=False, index=True)  # FARMER, TRANSPORT, COMMISSION, VENDOR
    party_id: Mapped[int] = mapped_column(ForeignKey("party_accounts.id"), nullable=False, index=True)
    inward_invoice_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("inward_invoices.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    quantity_kg: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    rate_per_kg: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    gross_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"), nullable=False)
    tds_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"), nullable=False)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    paid_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="UNPAID", nullable=False, index=True)  # UNPAID, PARTIAL, PAID, CANCELLED
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    journal_entry_id: Mapped[Optional[int]] = mapped_column(ForeignKey("journal_entries.id"), nullable=True)

    party: Mapped["PartyAccount"] = relationship()


class PaymentVoucher(Base, AuditMixin):
    __tablename__ = "payment_vouchers"

    id: Mapped[int] = mapped_column(primary_key=True)
    voucher_number: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    payment_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    payment_category: Mapped[str] = mapped_column(String(30), nullable=False, index=True)  # FARMER, TRANSPORT, COMMISSION, VENDOR
    party_id: Mapped[int] = mapped_column(ForeignKey("party_accounts.id"), nullable=False, index=True)
    purchase_bill_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("purchase_bills.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    payment_mode: Mapped[str] = mapped_column(String(20), nullable=False, index=True)  # CASH, RTGS, NEFT, IMPS, UPI, CHEQUE
    bank_account_id: Mapped[Optional[int]] = mapped_column(ForeignKey("bank_accounts.id"), nullable=True, index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    utr_number: Mapped[Optional[str]] = mapped_column(String(80), nullable=True, index=True)
    beneficiary_account_no: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    beneficiary_ifsc: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    transfer_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    bank_status: Mapped[str] = mapped_column(String(20), default="NOT_APPLICABLE", nullable=False)
    is_reconciled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    reconciled_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    bank_statement_ref: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="POSTED", nullable=False, index=True)  # POSTED, CANCELLED
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    journal_entry_id: Mapped[Optional[int]] = mapped_column(ForeignKey("journal_entries.id"), nullable=True)

    party: Mapped["PartyAccount"] = relationship()
    bank_account: Mapped[Optional["BankAccount"]] = relationship()


class SalesInvoice(Base, AuditMixin):
    __tablename__ = "sales_invoices"

    id: Mapped[int] = mapped_column(primary_key=True)
    invoice_number: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    invoice_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    due_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    buyer_id: Mapped[int] = mapped_column(ForeignKey("party_accounts.id"), nullable=False, index=True)
    item_name: Mapped[str] = mapped_column(String(150), nullable=False)
    bags_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    weight_kg: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    rate_per_kg: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    subtotal_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    gst_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"), nullable=False)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    paid_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="UNPAID", nullable=False, index=True)  # UNPAID, PARTIAL, PAID, CANCELLED
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    journal_entry_id: Mapped[Optional[int]] = mapped_column(ForeignKey("journal_entries.id"), nullable=True)

    buyer: Mapped["PartyAccount"] = relationship()


class ReceiptVoucher(Base, AuditMixin):
    __tablename__ = "receipt_vouchers"

    id: Mapped[int] = mapped_column(primary_key=True)
    receipt_number: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    receipt_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    buyer_id: Mapped[int] = mapped_column(ForeignKey("party_accounts.id"), nullable=False, index=True)
    payment_mode: Mapped[str] = mapped_column(String(20), nullable=False, index=True)  # CASH, RTGS, NEFT, IMPS, UPI, CHEQUE
    bank_account_id: Mapped[Optional[int]] = mapped_column(ForeignKey("bank_accounts.id"), nullable=True, index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    allocated_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"), nullable=False)
    utr_number: Mapped[Optional[str]] = mapped_column(String(80), nullable=True, index=True)
    is_reconciled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    reconciled_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    bank_statement_ref: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="POSTED", nullable=False, index=True)  # POSTED, CANCELLED
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    journal_entry_id: Mapped[Optional[int]] = mapped_column(ForeignKey("journal_entries.id"), nullable=True)

    buyer: Mapped["PartyAccount"] = relationship()
    bank_account: Mapped[Optional["BankAccount"]] = relationship()


class SalesSettlement(Base, AuditMixin):
    __tablename__ = "sales_settlements"

    id: Mapped[int] = mapped_column(primary_key=True)
    receipt_voucher_id: Mapped[int] = mapped_column(
        ForeignKey("receipt_vouchers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    sales_invoice_id: Mapped[int] = mapped_column(
        ForeignKey("sales_invoices.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    settled_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    settled_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)


class PettyCashEntry(Base, AuditMixin):
    __tablename__ = "petty_cash_entries"

    id: Mapped[int] = mapped_column(primary_key=True)
    voucher_number: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    entry_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    entry_type: Mapped[str] = mapped_column(String(20), nullable=False, index=True)  # TOP_UP, EXPENSE
    source_mode: Mapped[str] = mapped_column(String(20), default="CASH", nullable=False)  # CASH, BANK (for TOP_UP)
    bank_account_id: Mapped[Optional[int]] = mapped_column(ForeignKey("bank_accounts.id"), nullable=True, index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    paid_to: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    description: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="POSTED", nullable=False, index=True)
    journal_entry_id: Mapped[Optional[int]] = mapped_column(ForeignKey("journal_entries.id"), nullable=True)


class CounterSale(Base, AuditMixin):
    __tablename__ = "counter_sales"

    id: Mapped[int] = mapped_column(primary_key=True)
    receipt_number: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    sale_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    customer_name: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    customer_phone: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    item_name: Mapped[str] = mapped_column(String(150), nullable=False)
    bags_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    weight_kg: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    rate_per_kg: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    payment_mode: Mapped[str] = mapped_column(String(20), nullable=False)  # CASH, UPI, BANK
    bank_account_id: Mapped[Optional[int]] = mapped_column(ForeignKey("bank_accounts.id"), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(20), default="POSTED", nullable=False, index=True)
    journal_entry_id: Mapped[Optional[int]] = mapped_column(ForeignKey("journal_entries.id"), nullable=True)


class BankTransaction(Base, AuditMixin):
    __tablename__ = "bank_transactions"

    id: Mapped[int] = mapped_column(primary_key=True)
    txn_number: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    txn_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    txn_type: Mapped[str] = mapped_column(String(20), nullable=False, index=True)  # DEPOSIT, WITHDRAWAL
    bank_account_id: Mapped[int] = mapped_column(ForeignKey("bank_accounts.id"), nullable=False, index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    reference_no: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    description: Mapped[str] = mapped_column(String(255), nullable=False)
    is_reconciled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    reconciled_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    bank_statement_ref: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="POSTED", nullable=False, index=True)
    journal_entry_id: Mapped[Optional[int]] = mapped_column(ForeignKey("journal_entries.id"), nullable=True)

    bank_account: Mapped["BankAccount"] = relationship()


class ExpenseVoucher(Base, AuditMixin):
    __tablename__ = "expense_vouchers"

    id: Mapped[int] = mapped_column(primary_key=True)
    voucher_number: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    expense_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(30), nullable=False, index=True)  # ELECTRICITY, LABOUR, MAINTENANCE, OTHER
    vendor_name: Mapped[str] = mapped_column(String(150), nullable=False)
    bill_reference: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    attendance_statement_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("monthly_attendance_statements.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    payment_mode: Mapped[str] = mapped_column(String(20), nullable=False, index=True)  # CASH, PETTY_CASH, BANK, RTGS, NEFT, UPI, CHEQUE
    bank_account_id: Mapped[Optional[int]] = mapped_column(ForeignKey("bank_accounts.id"), nullable=True, index=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_reconciled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    reconciled_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    bank_statement_ref: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="POSTED", nullable=False, index=True)
    journal_entry_id: Mapped[Optional[int]] = mapped_column(ForeignKey("journal_entries.id"), nullable=True)

    bank_account: Mapped[Optional["BankAccount"]] = relationship()
