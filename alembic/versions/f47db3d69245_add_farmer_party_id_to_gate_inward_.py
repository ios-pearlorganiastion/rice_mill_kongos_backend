"""add farmer_party_id to gate_inward_entries

Revision ID: f47db3d69245
Revises: eeec877b8278
Create Date: 2026-12-22 11:52:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "f47db3d69245"
down_revision: Union[str, Sequence[str], None] = "eeec877b8278"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_column(table: str, column: str) -> bool:
    cols = [c["name"] for c in sa.inspect(op.get_bind()).get_columns(table)]
    return column in cols


def upgrade() -> None:
    if not _has_column("gate_inward_entries", "farmer_party_id"):
        with op.batch_alter_table("gate_inward_entries") as batch_op:
            batch_op.add_column(sa.Column("farmer_party_id", sa.Integer(), nullable=True))
            batch_op.create_index("ix_gate_inward_entries_farmer_party_id", ["farmer_party_id"])
            batch_op.create_foreign_key(
                "fk_gate_inward_entries_farmer_party_id",
                "party_accounts",
                ["farmer_party_id"],
                ["id"],
                ondelete="SET NULL",
            )


def downgrade() -> None:
    if _has_column("gate_inward_entries", "farmer_party_id"):
        with op.batch_alter_table("gate_inward_entries") as batch_op:
            batch_op.drop_constraint("fk_gate_inward_entries_farmer_party_id", type_="foreignkey")
            batch_op.drop_index("ix_gate_inward_entries_farmer_party_id")
            batch_op.drop_column("farmer_party_id")
