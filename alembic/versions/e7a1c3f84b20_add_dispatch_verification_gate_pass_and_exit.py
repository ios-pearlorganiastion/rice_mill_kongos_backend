"""add dispatch verification, payment snapshot, gate pass, and gate exit

Revision ID: e7a1c3f84b20
Revises: c4e8a91b2d03
Create Date: 2026-12-31 12:08:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "e7a1c3f84b20"
down_revision: Union[str, Sequence[str], None] = "c4e8a91b2d03"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("dispatch_records", sa.Column("source_godown_id", sa.Integer(), nullable=True))
    op.add_column("dispatch_records", sa.Column("payment_mode", sa.String(length=30), nullable=True))
    op.add_column(
        "dispatch_records",
        sa.Column("advance_paid_amount", sa.Numeric(precision=14, scale=2), nullable=False, server_default="0.00"),
    )
    op.add_column(
        "dispatch_records",
        sa.Column("pending_amount", sa.Numeric(precision=14, scale=2), nullable=False, server_default="0.00"),
    )
    op.add_column(
        "dispatch_records",
        sa.Column("payment_status", sa.String(length=25), nullable=False, server_default="UNPAID"),
    )

    op.add_column("dispatch_records", sa.Column("godown_verified_by", sa.Integer(), nullable=True))
    op.add_column("dispatch_records", sa.Column("godown_verified_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("dispatch_records", sa.Column("weighbridge_verified_by", sa.Integer(), nullable=True))
    op.add_column("dispatch_records", sa.Column("weighbridge_verified_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("dispatch_records", sa.Column("accounts_verified_by", sa.Integer(), nullable=True))
    op.add_column("dispatch_records", sa.Column("accounts_verified_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("dispatch_records", sa.Column("verification_notes", sa.Text(), nullable=True))

    op.add_column("dispatch_records", sa.Column("gate_pass_number", sa.String(length=50), nullable=True))
    op.add_column("dispatch_records", sa.Column("gate_pass_issued_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("dispatch_records", sa.Column("gate_exit_verified_by", sa.Integer(), nullable=True))
    op.add_column("dispatch_records", sa.Column("gate_exit_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("dispatch_records", sa.Column("gate_exit_remarks", sa.Text(), nullable=True))

    op.alter_column("dispatch_records", "status", existing_type=sa.String(length=20), type_=sa.String(length=25))

    op.create_index("ix_dispatch_records_source_godown_id", "dispatch_records", ["source_godown_id"], unique=False)
    op.create_index("ix_dispatch_records_payment_status", "dispatch_records", ["payment_status"], unique=False)
    op.create_index("ix_dispatch_records_gate_pass_number", "dispatch_records", ["gate_pass_number"], unique=True)

    op.create_foreign_key(
        "fk_dispatch_records_source_godown_id",
        "dispatch_records",
        "godowns",
        ["source_godown_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_dispatch_records_godown_verified_by",
        "dispatch_records",
        "users",
        ["godown_verified_by"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_dispatch_records_weighbridge_verified_by",
        "dispatch_records",
        "users",
        ["weighbridge_verified_by"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_dispatch_records_accounts_verified_by",
        "dispatch_records",
        "users",
        ["accounts_verified_by"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_dispatch_records_gate_exit_verified_by",
        "dispatch_records",
        "users",
        ["gate_exit_verified_by"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("fk_dispatch_records_gate_exit_verified_by", "dispatch_records", type_="foreignkey")
    op.drop_constraint("fk_dispatch_records_accounts_verified_by", "dispatch_records", type_="foreignkey")
    op.drop_constraint("fk_dispatch_records_weighbridge_verified_by", "dispatch_records", type_="foreignkey")
    op.drop_constraint("fk_dispatch_records_godown_verified_by", "dispatch_records", type_="foreignkey")
    op.drop_constraint("fk_dispatch_records_source_godown_id", "dispatch_records", type_="foreignkey")

    op.drop_index("ix_dispatch_records_gate_pass_number", table_name="dispatch_records")
    op.drop_index("ix_dispatch_records_payment_status", table_name="dispatch_records")
    op.drop_index("ix_dispatch_records_source_godown_id", table_name="dispatch_records")

    op.alter_column("dispatch_records", "status", existing_type=sa.String(length=25), type_=sa.String(length=20))

    op.drop_column("dispatch_records", "gate_exit_remarks")
    op.drop_column("dispatch_records", "gate_exit_at")
    op.drop_column("dispatch_records", "gate_exit_verified_by")
    op.drop_column("dispatch_records", "gate_pass_issued_at")
    op.drop_column("dispatch_records", "gate_pass_number")
    op.drop_column("dispatch_records", "verification_notes")
    op.drop_column("dispatch_records", "accounts_verified_at")
    op.drop_column("dispatch_records", "accounts_verified_by")
    op.drop_column("dispatch_records", "weighbridge_verified_at")
    op.drop_column("dispatch_records", "weighbridge_verified_by")
    op.drop_column("dispatch_records", "godown_verified_at")
    op.drop_column("dispatch_records", "godown_verified_by")
    op.drop_column("dispatch_records", "payment_status")
    op.drop_column("dispatch_records", "pending_amount")
    op.drop_column("dispatch_records", "advance_paid_amount")
    op.drop_column("dispatch_records", "payment_mode")
    op.drop_column("dispatch_records", "source_godown_id")
