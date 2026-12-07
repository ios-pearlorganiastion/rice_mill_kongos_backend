"""add departments, designations and staff profile documents

Revision ID: 275833c019cb
Revises: b314e9ab81fa
Create Date: 2026-12-07 17:05:12.481930

Until this revision, app/main.py created these tables and columns when the app started.
Databases where the app has already run have some or all of them, so each step runs only
when its table, column, index or key is missing.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '275833c019cb'
down_revision: Union[str, Sequence[str], None] = 'b314e9ab81fa'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

PROFILE_TABLES = (
    'accounts_profiles',
    'checker_profiles',
    'gate_guard_profiles',
    'godown_incharge_profiles',
    'hr_profiles',
    'packaging_profiles',
    'sales_dispatch_incharge_profiles',
    'supervisor_profiles',
    'weighbridge_profiles',
)
PROFILE_LINKS = (('department_id', 'departments'), ('designation_id', 'designations'))


def _has_table(table: str) -> bool:
    return sa.inspect(op.get_bind()).has_table(table)


def _columns(table: str) -> dict:
    return {c['name']: c for c in sa.inspect(op.get_bind()).get_columns(table)}


def _indexes(table: str) -> set:
    return {i['name'] for i in sa.inspect(op.get_bind()).get_indexes(table)}


def _foreign_key_columns(table: str) -> set:
    return {tuple(fk['constrained_columns']) for fk in sa.inspect(op.get_bind()).get_foreign_keys(table)}


def _create_index(name: str, table: str, columns: list, unique: bool = False) -> None:
    if name not in _indexes(table):
        op.create_index(name, table, columns, unique=unique)


def _profile_columns() -> list:
    return [
        sa.Column('aadhar_image', sa.Text(), nullable=True),
        sa.Column('pan_card_image', sa.Text(), nullable=True),
        sa.Column('bank_name', sa.String(length=150), nullable=True),
        sa.Column('account_number', sa.String(length=50), nullable=True),
        sa.Column('ifsc_code', sa.String(length=20), nullable=True),
        sa.Column('department_id', sa.Integer(), nullable=True),
        sa.Column('designation_id', sa.Integer(), nullable=True),
    ]


def _lookup_table(name: str, *extra) -> None:
    if not _has_table(name):
        op.create_table(name,
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=100), nullable=False),
        sa.Column('code', sa.String(length=40), nullable=False),
        *extra,
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.Integer(), nullable=True),
        sa.Column('updated_by', sa.Integer(), nullable=True),
        sa.Column('is_deleted', sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint('id')
        )
    _create_index(op.f(f'ix_{name}_code'), name, ['code'], unique=True)
    _create_index(op.f(f'ix_{name}_name'), name, ['name'], unique=True)


def upgrade() -> None:
    """Upgrade schema."""
    _lookup_table('departments')
    _lookup_table('designations',
        sa.Column('department_id', sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(['department_id'], ['departments.id'], name='designations_department_id_fkey'),
    )
    _create_index(op.f('ix_designations_department_id'), 'designations', ['department_id'])

    for table in PROFILE_TABLES:
        existing = _columns(table)
        for column in _profile_columns():
            if column.name not in existing:
                op.add_column(table, column)
        if not isinstance(existing['profile_pic']['type'], sa.Text):
            op.alter_column(table, 'profile_pic', existing_type=existing['profile_pic']['type'],
                            type_=sa.Text(), existing_nullable=True)
        linked = _foreign_key_columns(table)
        for column, target in PROFILE_LINKS:
            _create_index(op.f(f'ix_{table}_{column}'), table, [column])
            if (column,) not in linked:
                op.create_foreign_key(f'{table}_{column}_fkey', table, target, [column], ['id'])


def downgrade() -> None:
    """Downgrade schema."""
    for table in reversed(PROFILE_TABLES):
        for column, _target in reversed(PROFILE_LINKS):
            op.drop_constraint(f'{table}_{column}_fkey', table, type_='foreignkey')
            op.drop_index(op.f(f'ix_{table}_{column}'), table_name=table)
        op.alter_column(table, 'profile_pic', existing_type=sa.Text(),
                        type_=sa.String(length=255), existing_nullable=True)
        for column in reversed(_profile_columns()):
            op.drop_column(table, column.name)
    for name in ('designations', 'departments'):
        op.drop_table(name)
