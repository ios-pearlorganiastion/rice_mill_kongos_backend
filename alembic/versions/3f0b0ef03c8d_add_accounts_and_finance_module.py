"""add accounts and finance module

Revision ID: 3f0b0ef03c8d
Revises: 275833c019cb
Create Date: 2026-12-10 14:45:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "3f0b0ef03c8d"
down_revision: Union[str, Sequence[str], None] = "275833c019cb"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _audit_columns() -> list[sa.Column]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("updated_by", sa.Integer(), nullable=True),
        sa.Column("is_deleted", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    ]


def upgrade() -> None:
    op.create_table(
        "chart_of_accounts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(20), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("account_type", sa.String(20), nullable=False),
        sa.Column("sub_type", sa.String(30), nullable=False),
        sa.Column("opening_balance", sa.Numeric(14, 2), server_default="0.00", nullable=False),
        sa.Column("is_system", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        *_audit_columns(),
    )
    op.create_index("ix_chart_of_accounts_code", "chart_of_accounts", ["code"], unique=True)
    op.create_index("ix_chart_of_accounts_account_type", "chart_of_accounts", ["account_type"])
    op.create_index("ix_chart_of_accounts_sub_type", "chart_of_accounts", ["sub_type"])

    op.create_table(
        "party_accounts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("party_type", sa.String(30), nullable=False),
        sa.Column("phone", sa.String(20), nullable=True),
        sa.Column("email", sa.String(150), nullable=True),
        sa.Column("address", sa.Text(), nullable=True),
        sa.Column("gstin", sa.String(20), nullable=True),
        sa.Column("pan_number", sa.String(20), nullable=True),
        sa.Column("bank_name", sa.String(120), nullable=True),
        sa.Column("account_number", sa.String(50), nullable=True),
        sa.Column("ifsc_code", sa.String(20), nullable=True),
        sa.Column("credit_days", sa.Integer(), server_default="0", nullable=False),
        sa.Column("credit_limit", sa.Numeric(14, 2), server_default="0.00", nullable=False),
        sa.Column("opening_balance", sa.Numeric(14, 2), server_default="0.00", nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        *_audit_columns(),
    )
    op.create_index("ix_party_accounts_name", "party_accounts", ["name"])
    op.create_index("ix_party_accounts_party_type", "party_accounts", ["party_type"])
    op.create_index("ix_party_accounts_phone", "party_accounts", ["phone"])

    op.create_table(
        "bank_accounts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("account_name", sa.String(120), nullable=False),
        sa.Column("bank_name", sa.String(120), nullable=False),
        sa.Column("account_number", sa.String(50), nullable=False),
        sa.Column("ifsc_code", sa.String(20), nullable=False),
        sa.Column("branch_name", sa.String(120), nullable=True),
        sa.Column("coa_account_id", sa.Integer(), sa.ForeignKey("chart_of_accounts.id"), nullable=False),
        sa.Column("opening_balance", sa.Numeric(14, 2), server_default="0.00", nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.UniqueConstraint("account_number", name="uq_bank_accounts_account_number"),
        *_audit_columns(),
    )
    op.create_index("ix_bank_accounts_coa_account_id", "bank_accounts", ["coa_account_id"])

    op.create_table(
        "journal_entries",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("entry_number", sa.String(40), nullable=False),
        sa.Column("entry_date", sa.Date(), nullable=False),
        sa.Column("financial_year", sa.String(10), nullable=False),
        sa.Column("reference_type", sa.String(40), nullable=False),
        sa.Column("reference_id", sa.Integer(), nullable=True),
        sa.Column("narration", sa.Text(), nullable=False),
        sa.Column("is_reversed", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("reversed_entry_id", sa.Integer(), sa.ForeignKey("journal_entries.id"), nullable=True),
        *_audit_columns(),
    )
    op.create_index("ix_journal_entries_entry_number", "journal_entries", ["entry_number"], unique=True)
    op.create_index("ix_journal_entries_entry_date", "journal_entries", ["entry_date"])
    op.create_index("ix_journal_entries_financial_year", "journal_entries", ["financial_year"])
    op.create_index("ix_journal_entries_reference_type", "journal_entries", ["reference_type"])
    op.create_index("ix_journal_entries_reference_id", "journal_entries", ["reference_id"])
give 
    op.create_table(
        "journal_lines",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("journal_entry_id", sa.Integer(), sa.ForeignKey("journal_entries.id", ondelete="CASCADE"), nullable=False),
        sa.Column("account_id", sa.Integer(), sa.ForeignKey("chart_of_accounts.id"), nullable=False),
        sa.Column("party_id", sa.Integer(), sa.ForeignKey("party_accounts.id"), nullable=True),
        sa.Column("bank_account_id", sa.Integer(), sa.ForeignKey("bank_accounts.id"), nullable=True),
        sa.Column("debit", sa.Numeric(14, 2), server_default="0.00", nullable=False),
        sa.Column("credit", sa.Numeric(14, 2), server_default="0.00", nullable=False),
        sa.Column("description", sa.String(255), nullable=True),
    )
    op.create_index("ix_journal_lines_journal_entry_id", "journal_lines", ["journal_entry_id"])
    op.create_index("ix_journal_lines_account_id", "journal_lines", ["account_id"])
    op.create_index("ix_journal_lines_party_id", "journal_lines", ["party_id"])
    op.create_index("ix_journal_lines_bank_account_id", "journal_lines", ["bank_account_id"])

    op.create_table(
        "purchase_bills",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("bill_number", sa.String(40), nullable=False),
        sa.Column("bill_date", sa.Date(), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("bill_category", sa.String(30), nullable=False),
        sa.Column("party_id", sa.Integer(), sa.ForeignKey("party_accounts.id"), nullable=False),
        sa.Column("inward_invoice_id", sa.Integer(), sa.ForeignKey("inward_invoices.id", ondelete="SET NULL"), nullable=True),
        sa.Column("quantity_kg", sa.Numeric(12, 2), server_default="0.00", nullable=False),
        sa.Column("rate_per_kg", sa.Numeric(10, 2), server_default="0.00", nullable=False),
        sa.Column("gross_amount", sa.Numeric(14, 2), server_default="0.00", nullable=False),
        sa.Column("tds_amount", sa.Numeric(14, 2), server_default="0.00", nullable=False),
        sa.Column("total_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("paid_amount", sa.Numeric(14, 2), server_default="0.00", nullable=False),
        sa.Column("status", sa.String(20), server_default="UNPAID", nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("journal_entry_id", sa.Integer(), sa.ForeignKey("journal_entries.id"), nullable=True),
        *_audit_columns(),
    )
    op.create_index("ix_purchase_bills_bill_number", "purchase_bills", ["bill_number"], unique=True)
    op.create_index("ix_purchase_bills_bill_date", "purchase_bills", ["bill_date"])
    op.create_index("ix_purchase_bills_due_date", "purchase_bills", ["due_date"])
    op.create_index("ix_purchase_bills_bill_category", "purchase_bills", ["bill_category"])
    op.create_index("ix_purchase_bills_party_id", "purchase_bills", ["party_id"])
    op.create_index("ix_purchase_bills_inward_invoice_id", "purchase_bills", ["inward_invoice_id"])
    op.create_index("ix_purchase_bills_status", "purchase_bills", ["status"])

    op.create_table(
        "payment_vouchers",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("voucher_number", sa.String(40), nullable=False),
        sa.Column("payment_date", sa.Date(), nullable=False),
        sa.Column("payment_category", sa.String(30), nullable=False),
        sa.Column("party_id", sa.Integer(), sa.ForeignKey("party_accounts.id"), nullable=False),
        sa.Column("purchase_bill_id", sa.Integer(), sa.ForeignKey("purchase_bills.id", ondelete="SET NULL"), nullable=True),
        sa.Column("payment_mode", sa.String(20), nullable=False),
        sa.Column("bank_account_id", sa.Integer(), sa.ForeignKey("bank_accounts.id"), nullable=True),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("utr_number", sa.String(80), nullable=True),
        sa.Column("beneficiary_account_no", sa.String(50), nullable=True),
        sa.Column("beneficiary_ifsc", sa.String(20), nullable=True),
        sa.Column("transfer_date", sa.Date(), nullable=True),
        sa.Column("bank_status", sa.String(20), server_default="NOT_APPLICABLE", nullable=False),
        sa.Column("is_reconciled", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("reconciled_date", sa.Date(), nullable=True),
        sa.Column("bank_statement_ref", sa.String(100), nullable=True),
        sa.Column("status", sa.String(20), server_default="POSTED", nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("journal_entry_id", sa.Integer(), sa.ForeignKey("journal_entries.id"), nullable=True),
        *_audit_columns(),
    )
    op.create_index("ix_payment_vouchers_voucher_number", "payment_vouchers", ["voucher_number"], unique=True)
    op.create_index("ix_payment_vouchers_payment_date", "payment_vouchers", ["payment_date"])
    op.create_index("ix_payment_vouchers_payment_category", "payment_vouchers", ["payment_category"])
    op.create_index("ix_payment_vouchers_party_id", "payment_vouchers", ["party_id"])
    op.create_index("ix_payment_vouchers_purchase_bill_id", "payment_vouchers", ["purchase_bill_id"])
    op.create_index("ix_payment_vouchers_payment_mode", "payment_vouchers", ["payment_mode"])
    op.create_index("ix_payment_vouchers_bank_account_id", "payment_vouchers", ["bank_account_id"])
    op.create_index("ix_payment_vouchers_utr_number", "payment_vouchers", ["utr_number"])
    op.create_index("ix_payment_vouchers_is_reconciled", "payment_vouchers", ["is_reconciled"])
    op.create_index("ix_payment_vouchers_status", "payment_vouchers", ["status"])

    op.create_table(
        "sales_invoices",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("invoice_number", sa.String(40), nullable=False),
        sa.Column("invoice_date", sa.Date(), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("buyer_id", sa.Integer(), sa.ForeignKey("party_accounts.id"), nullable=False),
        sa.Column("item_name", sa.String(150), nullable=False),
        sa.Column("bags_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("weight_kg", sa.Numeric(12, 2), nullable=False),
        sa.Column("rate_per_kg", sa.Numeric(10, 2), nullable=False),
        sa.Column("subtotal_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("gst_amount", sa.Numeric(14, 2), server_default="0.00", nullable=False),
        sa.Column("total_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("paid_amount", sa.Numeric(14, 2), server_default="0.00", nullable=False),
        sa.Column("status", sa.String(20), server_default="UNPAID", nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("journal_entry_id", sa.Integer(), sa.ForeignKey("journal_entries.id"), nullable=True),
        *_audit_columns(),
    )
    op.create_index("ix_sales_invoices_invoice_number", "sales_invoices", ["invoice_number"], unique=True)
    op.create_index("ix_sales_invoices_invoice_date", "sales_invoices", ["invoice_date"])
    op.create_index("ix_sales_invoices_due_date", "sales_invoices", ["due_date"])
    op.create_index("ix_sales_invoices_buyer_id", "sales_invoices", ["buyer_id"])
    op.create_index("ix_sales_invoices_status", "sales_invoices", ["status"])

    op.create_table(
        "receipt_vouchers",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("receipt_number", sa.String(40), nullable=False),
        sa.Column("receipt_date", sa.Date(), nullable=False),
        sa.Column("buyer_id", sa.Integer(), sa.ForeignKey("party_accounts.id"), nullable=False),
        sa.Column("payment_mode", sa.String(20), nullable=False),
        sa.Column("bank_account_id", sa.Integer(), sa.ForeignKey("bank_accounts.id"), nullable=True),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("allocated_amount", sa.Numeric(14, 2), server_default="0.00", nullable=False),
        sa.Column("utr_number", sa.String(80), nullable=True),
        sa.Column("is_reconciled", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("reconciled_date", sa.Date(), nullable=True),
        sa.Column("bank_statement_ref", sa.String(100), nullable=True),
        sa.Column("status", sa.String(20), server_default="POSTED", nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("journal_entry_id", sa.Integer(), sa.ForeignKey("journal_entries.id"), nullable=True),
        *_audit_columns(),
    )
    op.create_index("ix_receipt_vouchers_receipt_number", "receipt_vouchers", ["receipt_number"], unique=True)
    op.create_index("ix_receipt_vouchers_receipt_date", "receipt_vouchers", ["receipt_date"])
    op.create_index("ix_receipt_vouchers_buyer_id", "receipt_vouchers", ["buyer_id"])
    op.create_index("ix_receipt_vouchers_payment_mode", "receipt_vouchers", ["payment_mode"])
    op.create_index("ix_receipt_vouchers_bank_account_id", "receipt_vouchers", ["bank_account_id"])
    op.create_index("ix_receipt_vouchers_utr_number", "receipt_vouchers", ["utr_number"])
    op.create_index("ix_receipt_vouchers_is_reconciled", "receipt_vouchers", ["is_reconciled"])
    op.create_index("ix_receipt_vouchers_status", "receipt_vouchers", ["status"])

    op.create_table(
        "sales_settlements",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("receipt_voucher_id", sa.Integer(), sa.ForeignKey("receipt_vouchers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sales_invoice_id", sa.Integer(), sa.ForeignKey("sales_invoices.id", ondelete="CASCADE"), nullable=False),
        sa.Column("settled_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("settled_date", sa.Date(), nullable=False),
        *_audit_columns(),
    )
    op.create_index("ix_sales_settlements_receipt_voucher_id", "sales_settlements", ["receipt_voucher_id"])
    op.create_index("ix_sales_settlements_sales_invoice_id", "sales_settlements", ["sales_invoice_id"])
    op.create_index("ix_sales_settlements_settled_date", "sales_settlements", ["settled_date"])

    op.create_table(
        "petty_cash_entries",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("voucher_number", sa.String(40), nullable=False),
        sa.Column("entry_date", sa.Date(), nullable=False),
        sa.Column("entry_type", sa.String(20), nullable=False),
        sa.Column("source_mode", sa.String(20), server_default="CASH", nullable=False),
        sa.Column("bank_account_id", sa.Integer(), sa.ForeignKey("bank_accounts.id"), nullable=True),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("paid_to", sa.String(150), nullable=True),
        sa.Column("description", sa.String(255), nullable=False),
        sa.Column("status", sa.String(20), server_default="POSTED", nullable=False),
        sa.Column("journal_entry_id", sa.Integer(), sa.ForeignKey("journal_entries.id"), nullable=True),
        *_audit_columns(),
    )
    op.create_index("ix_petty_cash_entries_voucher_number", "petty_cash_entries", ["voucher_number"], unique=True)
    op.create_index("ix_petty_cash_entries_entry_date", "petty_cash_entries", ["entry_date"])
    op.create_index("ix_petty_cash_entries_entry_type", "petty_cash_entries", ["entry_type"])
    op.create_index("ix_petty_cash_entries_bank_account_id", "petty_cash_entries", ["bank_account_id"])
    op.create_index("ix_petty_cash_entries_status", "petty_cash_entries", ["status"])

    op.create_table(
        "counter_sales",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("receipt_number", sa.String(40), nullable=False),
        sa.Column("sale_date", sa.Date(), nullable=False),
        sa.Column("customer_name", sa.String(150), nullable=True),
        sa.Column("customer_phone", sa.String(20), nullable=True),
        sa.Column("item_name", sa.String(150), nullable=False),
        sa.Column("bags_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("weight_kg", sa.Numeric(12, 2), nullable=False),
        sa.Column("rate_per_kg", sa.Numeric(10, 2), nullable=False),
        sa.Column("total_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("payment_mode", sa.String(20), nullable=False),
        sa.Column("bank_account_id", sa.Integer(), sa.ForeignKey("bank_accounts.id"), nullable=True),
        sa.Column("status", sa.String(20), server_default="POSTED", nullable=False),
        sa.Column("journal_entry_id", sa.Integer(), sa.ForeignKey("journal_entries.id"), nullable=True),
        *_audit_columns(),
    )
    op.create_index("ix_counter_sales_receipt_number", "counter_sales", ["receipt_number"], unique=True)
    op.create_index("ix_counter_sales_sale_date", "counter_sales", ["sale_date"])
    op.create_index("ix_counter_sales_bank_account_id", "counter_sales", ["bank_account_id"])
    op.create_index("ix_counter_sales_status", "counter_sales", ["status"])

    op.create_table(
        "bank_transactions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("txn_number", sa.String(40), nullable=False),
        sa.Column("txn_date", sa.Date(), nullable=False),
        sa.Column("txn_type", sa.String(20), nullable=False),
        sa.Column("bank_account_id", sa.Integer(), sa.ForeignKey("bank_accounts.id"), nullable=False),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("reference_no", sa.String(80), nullable=True),
        sa.Column("description", sa.String(255), nullable=False),
        sa.Column("is_reconciled", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("reconciled_date", sa.Date(), nullable=True),
        sa.Column("bank_statement_ref", sa.String(100), nullable=True),
        sa.Column("status", sa.String(20), server_default="POSTED", nullable=False),
        sa.Column("journal_entry_id", sa.Integer(), sa.ForeignKey("journal_entries.id"), nullable=True),
        *_audit_columns(),
    )
    op.create_index("ix_bank_transactions_txn_number", "bank_transactions", ["txn_number"], unique=True)
    op.create_index("ix_bank_transactions_txn_date", "bank_transactions", ["txn_date"])
    op.create_index("ix_bank_transactions_txn_type", "bank_transactions", ["txn_type"])
    op.create_index("ix_bank_transactions_bank_account_id", "bank_transactions", ["bank_account_id"])
    op.create_index("ix_bank_transactions_is_reconciled", "bank_transactions", ["is_reconciled"])
    op.create_index("ix_bank_transactions_status", "bank_transactions", ["status"])

    op.create_table(
        "expense_vouchers",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("voucher_number", sa.String(40), nullable=False),
        sa.Column("expense_date", sa.Date(), nullable=False),
        sa.Column("category", sa.String(30), nullable=False),
        sa.Column("vendor_name", sa.String(150), nullable=False),
        sa.Column("bill_reference", sa.String(100), nullable=True),
        sa.Column("attendance_statement_id", sa.Integer(), sa.ForeignKey("monthly_attendance_statements.id", ondelete="SET NULL"), nullable=True),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("payment_mode", sa.String(20), nullable=False),
        sa.Column("bank_account_id", sa.Integer(), sa.ForeignKey("bank_accounts.id"), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("is_reconciled", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("reconciled_date", sa.Date(), nullable=True),
        sa.Column("bank_statement_ref", sa.String(100), nullable=True),
        sa.Column("status", sa.String(20), server_default="POSTED", nullable=False),
        sa.Column("journal_entry_id", sa.Integer(), sa.ForeignKey("journal_entries.id"), nullable=True),
        *_audit_columns(),
    )
    op.create_index("ix_expense_vouchers_voucher_number", "expense_vouchers", ["voucher_number"], unique=True)
    op.create_index("ix_expense_vouchers_expense_date", "expense_vouchers", ["expense_date"])
    op.create_index("ix_expense_vouchers_category", "expense_vouchers", ["category"])
    op.create_index("ix_expense_vouchers_attendance_statement_id", "expense_vouchers", ["attendance_statement_id"])
    op.create_index("ix_expense_vouchers_payment_mode", "expense_vouchers", ["payment_mode"])
    op.create_index("ix_expense_vouchers_bank_account_id", "expense_vouchers", ["bank_account_id"])
    op.create_index("ix_expense_vouchers_is_reconciled", "expense_vouchers", ["is_reconciled"])
    op.create_index("ix_expense_vouchers_status", "expense_vouchers", ["status"])


def downgrade() -> None:
    op.drop_table("expense_vouchers")
    op.drop_table("bank_transactions")
    op.drop_table("counter_sales")
    op.drop_table("petty_cash_entries")
    op.drop_table("sales_settlements")
    op.drop_table("receipt_vouchers")
    op.drop_table("sales_invoices")
    op.drop_table("payment_vouchers")
    op.drop_table("purchase_bills")
    op.drop_table("journal_lines")
    op.drop_table("journal_entries")
    op.drop_table("bank_accounts")
    op.drop_table("party_accounts")
    op.drop_table("chart_of_accounts")
