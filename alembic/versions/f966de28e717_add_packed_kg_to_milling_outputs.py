"""add packed_kg to milling_outputs

Revision ID: f966de28e717
Revises: 9fb5ca048930
Create Date: 2026-12-22 12:41:30.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "f966de28e717"
down_revision: Union[str, Sequence[str], None] = "9fb5ca048930"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_column(table: str, column: str) -> bool:
    return column in [c["name"] for c in sa.inspect(op.get_bind()).get_columns(table)]


def upgrade() -> None:
    if not _has_column("milling_outputs", "packed_kg"):
        with op.batch_alter_table("milling_outputs") as batch_op:
            batch_op.add_column(
                sa.Column("packed_kg", sa.Numeric(14, 2), server_default="0.00", nullable=False)
            )


def downgrade() -> None:
    if _has_column("milling_outputs", "packed_kg"):
        with op.batch_alter_table("milling_outputs") as batch_op:
            batch_op.drop_column("packed_kg")
