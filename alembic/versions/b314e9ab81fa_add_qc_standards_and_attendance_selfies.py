"""add quality check standards and attendance selfie fields

Revision ID: b314e9ab81fa
Revises: 51a330a17c95
Create Date: 2026-12-05 05:40:57.924204

Until this revision, app/main.py created these tables and columns when the app started.
Databases where the app has already run have some or all of them, so each step runs only
when its table, column, index or key is missing.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b314e9ab81fa'
down_revision: Union[str, Sequence[str], None] = '51a330a17c95'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

QC_REVIEWER_FK = 'inward_quality_checks_admin_reviewed_by_id_fkey'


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


def _attendance_columns() -> list:
    return [
        sa.Column('punch_in_selfie', sa.Text(), nullable=True),
        sa.Column('punch_in_latitude', sa.Float(), nullable=True),
        sa.Column('punch_in_longitude', sa.Float(), nullable=True),
        sa.Column('punch_in_accuracy_m', sa.Float(), nullable=True),
        sa.Column('punch_in_address', sa.Text(), nullable=True),
        sa.Column('punch_out_selfie', sa.Text(), nullable=True),
        sa.Column('punch_out_latitude', sa.Float(), nullable=True),
        sa.Column('punch_out_longitude', sa.Float(), nullable=True),
        sa.Column('punch_out_accuracy_m', sa.Float(), nullable=True),
        sa.Column('punch_out_address', sa.Text(), nullable=True),
    ]


def _quality_check_columns() -> list:
    return [
        sa.Column('sample_photo_url', sa.Text(), nullable=True),
        sa.Column('decision', sa.String(length=30), nullable=False, server_default='APPROVED'),
        sa.Column('is_flagged', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('flag_reason', sa.Text(), nullable=True),
        sa.Column('admin_review_status', sa.String(length=30), nullable=True),
        sa.Column('admin_reviewed_by_id', sa.Integer(), nullable=True),
        sa.Column('admin_reviewed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('admin_review_notes', sa.Text(), nullable=True),
    ]


def upgrade() -> None:
    """Upgrade schema."""
    if not _has_table('inward_qc_standards'):
        op.create_table('inward_qc_standards',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('material_type', sa.String(length=100), nullable=False),
        sa.Column('max_moisture_percent', sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column('min_product_ratio_percent', sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column('max_bata_kg', sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False),
        sa.Column('updated_by_id', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.Integer(), nullable=True),
        sa.Column('is_deleted', sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(['updated_by_id'], ['users.id'], ),
        sa.PrimaryKeyConstraint('id')
        )
    _create_index(op.f('ix_inward_qc_standards_material_type'), 'inward_qc_standards', ['material_type'], unique=True)

    if not _has_table('inward_qc_audit_logs'):
        op.create_table('inward_qc_audit_logs',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('qc_id', sa.Integer(), nullable=False),
        sa.Column('inward_id', sa.Integer(), nullable=False),
        sa.Column('modified_by_id', sa.Integer(), nullable=False),
        sa.Column('action', sa.String(length=30), nullable=False),
        sa.Column('field_name', sa.String(length=100), nullable=False),
        sa.Column('old_value', sa.Text(), nullable=False),
        sa.Column('new_value', sa.Text(), nullable=False),
        sa.Column('reason', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['inward_id'], ['gate_inward_entries.id'], ),
        sa.ForeignKeyConstraint(['modified_by_id'], ['users.id'], ),
        sa.ForeignKeyConstraint(['qc_id'], ['inward_quality_checks.id'], ),
        sa.PrimaryKeyConstraint('id')
        )
    _create_index(op.f('ix_inward_qc_audit_logs_inward_id'), 'inward_qc_audit_logs', ['inward_id'])
    _create_index(op.f('ix_inward_qc_audit_logs_qc_id'), 'inward_qc_audit_logs', ['qc_id'])

    existing = _columns('attendance_records')
    for column in _attendance_columns():
        current = existing.get(column.name)
        if current is None:
            op.add_column('attendance_records', column)
        elif isinstance(column.type, sa.Text) and not isinstance(current['type'], sa.Text):
            op.alter_column('attendance_records', column.name, type_=sa.Text())

    existing = _columns('inward_quality_checks')
    for column in _quality_check_columns():
        if column.name not in existing:
            op.add_column('inward_quality_checks', column)
    _create_index(op.f('ix_inward_quality_checks_is_flagged'), 'inward_quality_checks', ['is_flagged'])
    if ('admin_reviewed_by_id',) not in _foreign_key_columns('inward_quality_checks'):
        op.create_foreign_key(QC_REVIEWER_FK, 'inward_quality_checks', 'users', ['admin_reviewed_by_id'], ['id'])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint(QC_REVIEWER_FK, 'inward_quality_checks', type_='foreignkey')
    op.drop_index(op.f('ix_inward_quality_checks_is_flagged'), table_name='inward_quality_checks')
    for column in reversed(_quality_check_columns()):
        op.drop_column('inward_quality_checks', column.name)
    for column in reversed(_attendance_columns()):
        op.drop_column('attendance_records', column.name)
    op.drop_index(op.f('ix_inward_qc_audit_logs_qc_id'), table_name='inward_qc_audit_logs')
    op.drop_index(op.f('ix_inward_qc_audit_logs_inward_id'), table_name='inward_qc_audit_logs')
    op.drop_table('inward_qc_audit_logs')
    op.drop_index(op.f('ix_inward_qc_standards_material_type'), table_name='inward_qc_standards')
    op.drop_table('inward_qc_standards')
