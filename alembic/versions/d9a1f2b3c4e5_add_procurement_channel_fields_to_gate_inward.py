"""add procurement channel and mandi fields to gate_inward_entries

Revision ID: d9a1f2b3c4e5
Revises: c7624a1344b6
Create Date: 2026-11-13 14:45:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd9a1f2b3c4e5'
down_revision: Union[str, Sequence[str], None] = 'c7624a1344b6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'gate_inward_entries',
        sa.Column('procurement_channel', sa.String(length=50), server_default='Government Tender', nullable=False)
    )
    op.add_column(
        'gate_inward_entries',
        sa.Column('mandi_name', sa.String(length=150), nullable=True)
    )
    op.add_column(
        'gate_inward_entries',
        sa.Column('tender_number', sa.String(length=100), nullable=True)
    )
    op.add_column(
        'gate_inward_entries',
        sa.Column('unit_price', sa.Numeric(precision=10, scale=2), nullable=True)
    )


def downgrade() -> None:
    op.drop_column('gate_inward_entries', 'unit_price')
    op.drop_column('gate_inward_entries', 'tender_number')
    op.drop_column('gate_inward_entries', 'mandi_name')
    op.drop_column('gate_inward_entries', 'procurement_channel')

