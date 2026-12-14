"""add godown milling packaging and dispatch modules

Revision ID: eeec877b8278
Revises: 3f0b0ef03c8d
Create Date: 2026-12-14 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "eeec877b8278"
down_revision: Union[str, Sequence[str], None] = "3f0b0ef03c8d"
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
    # --- Phase 1: Godown & FIFO ---
    op.create_table(
        "godowns",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("code", sa.String(30), nullable=False),
        sa.Column("godown_type", sa.String(30), server_default="RAW_PADDY", nullable=False),
        sa.Column("capacity_kg", sa.Numeric(14, 2), server_default="0.00", nullable=False),
        sa.Column("location", sa.String(200), nullable=True),
        sa.Column("incharge_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        *_audit_columns(),
    )
    op.create_index("ix_godowns_code", "godowns", ["code"], unique=True)
    op.create_index("ix_godowns_godown_type", "godowns", ["godown_type"])

    op.create_table(
        "paddy_lots",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("lot_number", sa.String(50), nullable=False),
        sa.Column("godown_id", sa.Integer(), sa.ForeignKey("godowns.id"), nullable=False),
        sa.Column("inward_id", sa.Integer(), sa.ForeignKey("gate_inward_entries.id", ondelete="SET NULL"), nullable=True),
        sa.Column("inward_invoice_id", sa.Integer(), sa.ForeignKey("inward_invoices.id", ondelete="SET NULL"), nullable=True),
        sa.Column("variety", sa.String(120), server_default="Standard Paddy", nullable=False),
        sa.Column("moisture_percent", sa.Numeric(5, 2), nullable=True),
        sa.Column("initial_kg", sa.Numeric(14, 2), nullable=False),
        sa.Column("available_kg", sa.Numeric(14, 2), nullable=False),
        sa.Column("received_date", sa.Date(), nullable=False),
        sa.Column("status", sa.String(20), server_default="AVAILABLE", nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        *_audit_columns(),
    )
    op.create_index("ix_paddy_lots_lot_number", "paddy_lots", ["lot_number"], unique=True)
    op.create_index("ix_paddy_lots_godown_id", "paddy_lots", ["godown_id"])
    op.create_index("ix_paddy_lots_inward_id", "paddy_lots", ["inward_id"])
    op.create_index("ix_paddy_lots_inward_invoice_id", "paddy_lots", ["inward_invoice_id"])
    op.create_index("ix_paddy_lots_received_date", "paddy_lots", ["received_date"])
    op.create_index("ix_paddy_lots_status", "paddy_lots", ["status"])

    op.create_table(
        "godown_stock_movements",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("movement_number", sa.String(50), nullable=False),
        sa.Column("movement_date", sa.Date(), nullable=False),
        sa.Column("movement_type", sa.String(30), nullable=False),
        sa.Column("direction", sa.String(10), nullable=False),
        sa.Column("godown_id", sa.Integer(), sa.ForeignKey("godowns.id"), nullable=False),
        sa.Column("paddy_lot_id", sa.Integer(), sa.ForeignKey("paddy_lots.id"), nullable=False),
        sa.Column("quantity_kg", sa.Numeric(14, 2), nullable=False),
        sa.Column("balance_after_kg", sa.Numeric(14, 2), nullable=False),
        sa.Column("reference_type", sa.String(40), nullable=True),
        sa.Column("reference_id", sa.Integer(), nullable=True),
        sa.Column("remarks", sa.Text(), nullable=True),
        *_audit_columns(),
    )
    op.create_index("ix_godown_stock_movements_movement_number", "godown_stock_movements", ["movement_number"], unique=True)
    op.create_index("ix_godown_stock_movements_movement_date", "godown_stock_movements", ["movement_date"])
    op.create_index("ix_godown_stock_movements_movement_type", "godown_stock_movements", ["movement_type"])
    op.create_index("ix_godown_stock_movements_godown_id", "godown_stock_movements", ["godown_id"])
    op.create_index("ix_godown_stock_movements_paddy_lot_id", "godown_stock_movements", ["paddy_lot_id"])

    # --- Phase 2: Milling Production ---
    op.create_table(
        "milling_machines",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("code", sa.String(30), nullable=False),
        sa.Column("capacity_tph", sa.Numeric(10, 2), server_default="0.00", nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        *_audit_columns(),
    )
    op.create_index("ix_milling_machines_code", "milling_machines", ["code"], unique=True)

    op.create_table(
        "milling_batches",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("batch_number", sa.String(50), nullable=False),
        sa.Column("batch_date", sa.Date(), nullable=False),
        sa.Column("machine_id", sa.Integer(), sa.ForeignKey("milling_machines.id"), nullable=False),
        sa.Column("shift_id", sa.Integer(), sa.ForeignKey("attendance_shifts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("supervisor_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("input_paddy_kg", sa.Numeric(14, 2), nullable=False),
        sa.Column("total_output_kg", sa.Numeric(14, 2), server_default="0.00", nullable=False),
        sa.Column("head_rice_recovery_percent", sa.Numeric(6, 2), server_default="0.00", nullable=False),
        sa.Column("status", sa.String(20), server_default="RUNNING", nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        *_audit_columns(),
    )
    op.create_index("ix_milling_batches_batch_number", "milling_batches", ["batch_number"], unique=True)
    op.create_index("ix_milling_batches_batch_date", "milling_batches", ["batch_date"])
    op.create_index("ix_milling_batches_machine_id", "milling_batches", ["machine_id"])
    op.create_index("ix_milling_batches_shift_id", "milling_batches", ["shift_id"])
    op.create_index("ix_milling_batches_status", "milling_batches", ["status"])

    op.create_table(
        "milling_batch_inputs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("batch_id", sa.Integer(), sa.ForeignKey("milling_batches.id", ondelete="CASCADE"), nullable=False),
        sa.Column("paddy_lot_id", sa.Integer(), sa.ForeignKey("paddy_lots.id"), nullable=False),
        sa.Column("issued_kg", sa.Numeric(14, 2), nullable=False),
        *_audit_columns(),
    )
    op.create_index("ix_milling_batch_inputs_batch_id", "milling_batch_inputs", ["batch_id"])
    op.create_index("ix_milling_batch_inputs_paddy_lot_id", "milling_batch_inputs", ["paddy_lot_id"])

    op.create_table(
        "milling_batch_manpower",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("batch_id", sa.Integer(), sa.ForeignKey("milling_batches.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("role_in_batch", sa.String(80), server_default="Operator", nullable=False),
        *_audit_columns(),
    )
    op.create_index("ix_milling_batch_manpower_batch_id", "milling_batch_manpower", ["batch_id"])
    op.create_index("ix_milling_batch_manpower_user_id", "milling_batch_manpower", ["user_id"])

    op.create_table(
        "milling_outputs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("batch_id", sa.Integer(), sa.ForeignKey("milling_batches.id", ondelete="CASCADE"), nullable=False),
        sa.Column("output_type", sa.String(30), nullable=False),
        sa.Column("grade", sa.String(60), nullable=True),
        sa.Column("quantity_kg", sa.Numeric(14, 2), nullable=False),
        sa.Column("yield_percent", sa.Numeric(6, 2), server_default="0.00", nullable=False),
        sa.Column("unit_price", sa.Numeric(10, 2), server_default="0.00", nullable=False),
        sa.Column("disposition_status", sa.String(30), server_default="STOCK", nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        *_audit_columns(),
    )
    op.create_index("ix_milling_outputs_batch_id", "milling_outputs", ["batch_id"])
    op.create_index("ix_milling_outputs_output_type", "milling_outputs", ["output_type"])

    # --- Phase 3: Finished Goods & Packaging ---
    op.create_table(
        "rice_brands",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("code", sa.String(30), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.UniqueConstraint("name", name="uq_rice_brands_name"),
        *_audit_columns(),
    )
    op.create_index("ix_rice_brands_code", "rice_brands", ["code"], unique=True)

    op.create_table(
        "rice_grades",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("code", sa.String(30), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.UniqueConstraint("name", name="uq_rice_grades_name"),
        *_audit_columns(),
    )
    op.create_index("ix_rice_grades_code", "rice_grades", ["code"], unique=True)

    op.create_table(
        "packaging_types",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("code", sa.String(30), nullable=False),
        sa.Column("bag_weight_kg", sa.Numeric(10, 2), server_default="0.00", nullable=False),
        sa.Column("is_loose", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.UniqueConstraint("name", name="uq_packaging_types_name"),
        *_audit_columns(),
    )
    op.create_index("ix_packaging_types_code", "packaging_types", ["code"], unique=True)

    op.create_table(
        "finished_goods_master",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("sku_code", sa.String(50), nullable=False),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("brand_id", sa.Integer(), sa.ForeignKey("rice_brands.id"), nullable=False),
        sa.Column("grade_id", sa.Integer(), sa.ForeignKey("rice_grades.id"), nullable=False),
        sa.Column("packaging_type_id", sa.Integer(), sa.ForeignKey("packaging_types.id"), nullable=False),
        sa.Column("default_rate_per_kg", sa.Numeric(10, 2), server_default="0.00", nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        *_audit_columns(),
    )
    op.create_index("ix_finished_goods_master_sku_code", "finished_goods_master", ["sku_code"], unique=True)
    op.create_index("ix_finished_goods_master_brand_id", "finished_goods_master", ["brand_id"])
    op.create_index("ix_finished_goods_master_grade_id", "finished_goods_master", ["grade_id"])
    op.create_index("ix_finished_goods_master_packaging_type_id", "finished_goods_master", ["packaging_type_id"])

    op.create_table(
        "finished_stock_batches",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("batch_number", sa.String(50), nullable=False),
        sa.Column("packed_date", sa.Date(), nullable=False),
        sa.Column("finished_goods_id", sa.Integer(), sa.ForeignKey("finished_goods_master.id"), nullable=False),
        sa.Column("godown_id", sa.Integer(), sa.ForeignKey("godowns.id"), nullable=False),
        sa.Column("milling_batch_id", sa.Integer(), sa.ForeignKey("milling_batches.id", ondelete="SET NULL"), nullable=True),
        sa.Column("total_bags", sa.Integer(), server_default="0", nullable=False),
        sa.Column("available_bags", sa.Integer(), server_default="0", nullable=False),
        sa.Column("reserved_bags", sa.Integer(), server_default="0", nullable=False),
        sa.Column("net_weight_kg", sa.Numeric(14, 2), nullable=False),
        sa.Column("available_weight_kg", sa.Numeric(14, 2), nullable=False),
        sa.Column("status", sa.String(20), server_default="AVAILABLE", nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        *_audit_columns(),
    )
    op.create_index("ix_finished_stock_batches_batch_number", "finished_stock_batches", ["batch_number"], unique=True)
    op.create_index("ix_finished_stock_batches_packed_date", "finished_stock_batches", ["packed_date"])
    op.create_index("ix_finished_stock_batches_finished_goods_id", "finished_stock_batches", ["finished_goods_id"])
    op.create_index("ix_finished_stock_batches_godown_id", "finished_stock_batches", ["godown_id"])
    op.create_index("ix_finished_stock_batches_milling_batch_id", "finished_stock_batches", ["milling_batch_id"])
    op.create_index("ix_finished_stock_batches_status", "finished_stock_batches", ["status"])

    op.create_table(
        "finished_stock_movements",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("movement_number", sa.String(50), nullable=False),
        sa.Column("movement_date", sa.Date(), nullable=False),
        sa.Column("movement_type", sa.String(30), nullable=False),
        sa.Column("direction", sa.String(10), nullable=False),
        sa.Column("batch_id", sa.Integer(), sa.ForeignKey("finished_stock_batches.id"), nullable=False),
        sa.Column("godown_id", sa.Integer(), sa.ForeignKey("godowns.id"), nullable=False),
        sa.Column("bags_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("weight_kg", sa.Numeric(14, 2), nullable=False),
        sa.Column("balance_after_kg", sa.Numeric(14, 2), nullable=False),
        sa.Column("reference_type", sa.String(40), nullable=True),
        sa.Column("reference_id", sa.Integer(), nullable=True),
        sa.Column("remarks", sa.Text(), nullable=True),
        *_audit_columns(),
    )
    op.create_index("ix_finished_stock_movements_movement_number", "finished_stock_movements", ["movement_number"], unique=True)
    op.create_index("ix_finished_stock_movements_movement_date", "finished_stock_movements", ["movement_date"])
    op.create_index("ix_finished_stock_movements_movement_type", "finished_stock_movements", ["movement_type"])
    op.create_index("ix_finished_stock_movements_batch_id", "finished_stock_movements", ["batch_id"])
    op.create_index("ix_finished_stock_movements_godown_id", "finished_stock_movements", ["godown_id"])

    # --- Phase 4: Sales Order & Dispatch ---
    op.create_table(
        "sales_orders",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("order_number", sa.String(50), nullable=False),
        sa.Column("order_date", sa.Date(), nullable=False),
        sa.Column("expected_dispatch_date", sa.Date(), nullable=True),
        sa.Column("buyer_id", sa.Integer(), sa.ForeignKey("party_accounts.id"), nullable=False),
        sa.Column("total_bags", sa.Integer(), server_default="0", nullable=False),
        sa.Column("total_weight_kg", sa.Numeric(14, 2), server_default="0.00", nullable=False),
        sa.Column("total_amount", sa.Numeric(14, 2), server_default="0.00", nullable=False),
        sa.Column("status", sa.String(20), server_default="ORDERED", nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        *_audit_columns(),
    )
    op.create_index("ix_sales_orders_order_number", "sales_orders", ["order_number"], unique=True)
    op.create_index("ix_sales_orders_order_date", "sales_orders", ["order_date"])
    op.create_index("ix_sales_orders_buyer_id", "sales_orders", ["buyer_id"])
    op.create_index("ix_sales_orders_status", "sales_orders", ["status"])

    op.create_table(
        "sales_order_items",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("sales_order_id", sa.Integer(), sa.ForeignKey("sales_orders.id", ondelete="CASCADE"), nullable=False),
        sa.Column("finished_goods_id", sa.Integer(), sa.ForeignKey("finished_goods_master.id"), nullable=False),
        sa.Column("ordered_bags", sa.Integer(), server_default="0", nullable=False),
        sa.Column("ordered_kg", sa.Numeric(14, 2), nullable=False),
        sa.Column("rate_per_kg", sa.Numeric(10, 2), nullable=False),
        sa.Column("gst_percent", sa.Numeric(5, 2), server_default="0.00", nullable=False),
        sa.Column("line_total", sa.Numeric(14, 2), nullable=False),
        *_audit_columns(),
    )
    op.create_index("ix_sales_order_items_sales_order_id", "sales_order_items", ["sales_order_id"])
    op.create_index("ix_sales_order_items_finished_goods_id", "sales_order_items", ["finished_goods_id"])

    op.create_table(
        "dispatch_records",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("dispatch_number", sa.String(50), nullable=False),
        sa.Column("loading_slip_number", sa.String(50), nullable=False),
        sa.Column("dispatch_date", sa.Date(), nullable=False),
        sa.Column("sales_order_id", sa.Integer(), sa.ForeignKey("sales_orders.id"), nullable=False),
        sa.Column("vehicle_number", sa.String(30), nullable=False),
        sa.Column("driver_name", sa.String(120), nullable=True),
        sa.Column("driver_phone", sa.String(20), nullable=True),
        sa.Column("transporter_name", sa.String(150), nullable=True),
        sa.Column("lr_number", sa.String(60), nullable=True),
        sa.Column("lr_date", sa.Date(), nullable=True),
        sa.Column("tare_weight_kg", sa.Numeric(12, 2), nullable=True),
        sa.Column("gross_weight_kg", sa.Numeric(12, 2), nullable=True),
        sa.Column("net_weight_kg", sa.Numeric(12, 2), nullable=True),
        sa.Column("sales_invoice_id", sa.Integer(), sa.ForeignKey("sales_invoices.id", ondelete="SET NULL"), nullable=True),
        sa.Column("status", sa.String(20), server_default="ALLOCATED", nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        *_audit_columns(),
    )
    op.create_index("ix_dispatch_records_dispatch_number", "dispatch_records", ["dispatch_number"], unique=True)
    op.create_index("ix_dispatch_records_loading_slip_number", "dispatch_records", ["loading_slip_number"], unique=True)
    op.create_index("ix_dispatch_records_dispatch_date", "dispatch_records", ["dispatch_date"])
    op.create_index("ix_dispatch_records_sales_order_id", "dispatch_records", ["sales_order_id"])
    op.create_index("ix_dispatch_records_lr_number", "dispatch_records", ["lr_number"])
    op.create_index("ix_dispatch_records_sales_invoice_id", "dispatch_records", ["sales_invoice_id"])
    op.create_index("ix_dispatch_records_status", "dispatch_records", ["status"])

    op.create_table(
        "dispatch_allocations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("dispatch_id", sa.Integer(), sa.ForeignKey("dispatch_records.id", ondelete="CASCADE"), nullable=False),
        sa.Column("finished_batch_id", sa.Integer(), sa.ForeignKey("finished_stock_batches.id"), nullable=False),
        sa.Column("allocated_bags", sa.Integer(), server_default="0", nullable=False),
        sa.Column("allocated_kg", sa.Numeric(14, 2), nullable=False),
        *_audit_columns(),
    )
    op.create_index("ix_dispatch_allocations_dispatch_id", "dispatch_allocations", ["dispatch_id"])
    op.create_index("ix_dispatch_allocations_finished_batch_id", "dispatch_allocations", ["finished_batch_id"])


def downgrade() -> None:
    op.drop_table("dispatch_allocations")
    op.drop_table("dispatch_records")
    op.drop_table("sales_order_items")
    op.drop_table("sales_orders")
    op.drop_table("finished_stock_movements")
    op.drop_table("finished_stock_batches")
    op.drop_table("finished_goods_master")
    op.drop_table("packaging_types")
    op.drop_table("rice_grades")
    op.drop_table("rice_brands")
    op.drop_table("milling_outputs")
    op.drop_table("milling_batch_manpower")
    op.drop_table("milling_batch_inputs")
    op.drop_table("milling_batches")
    op.drop_table("milling_machines")
    op.drop_table("godown_stock_movements")
    op.drop_table("paddy_lots")
    op.drop_table("godowns")
