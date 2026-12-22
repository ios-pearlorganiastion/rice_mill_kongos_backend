"""add vehicles godown bags and unloading godown_id

Revision ID: 9fb5ca048930
Revises: f47db3d69245
Create Date: 2026-12-22 12:10:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "9fb5ca048930"
down_revision: Union[str, Sequence[str], None] = "f47db3d69245"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_table(table: str) -> bool:
    return sa.inspect(op.get_bind()).has_table(table)


def _has_column(table: str, column: str) -> bool:
    return column in [c["name"] for c in sa.inspect(op.get_bind()).get_columns(table)]


def _audit_columns() -> list[sa.Column]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("updated_by", sa.Integer(), nullable=True),
        sa.Column("is_deleted", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    ]


def upgrade() -> None:
    if not _has_table("vehicles"):
        op.create_table(
            "vehicles",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("vehicle_number", sa.String(20), nullable=False),
            sa.Column("vehicle_type", sa.String(50), server_default="Truck", nullable=False),
            sa.Column("transporter_name", sa.String(150), nullable=True),
            sa.Column("default_driver_name", sa.String(100), nullable=True),
            sa.Column("default_driver_mobile", sa.String(15), nullable=True),
            sa.Column("capacity_kg", sa.Numeric(12, 2), nullable=True),
            sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
            *_audit_columns(),
        )
        op.create_index("ix_vehicles_vehicle_number", "vehicles", ["vehicle_number"], unique=True)

    if not _has_column("inward_godown_unloadings", "godown_id"):
        with op.batch_alter_table("inward_godown_unloadings") as batch_op:
            batch_op.add_column(sa.Column("godown_id", sa.Integer(), nullable=True))
            batch_op.create_index("ix_inward_godown_unloadings_godown_id", ["godown_id"])
            batch_op.create_foreign_key(
                "fk_inward_godown_unloadings_godown_id",
                "godowns",
                ["godown_id"],
                ["id"],
                ondelete="SET NULL",
            )

    if not _has_column("paddy_lots", "initial_bags"):
        with op.batch_alter_table("paddy_lots") as batch_op:
            batch_op.add_column(sa.Column("initial_bags", sa.Integer(), server_default="0", nullable=False))
            batch_op.add_column(sa.Column("available_bags", sa.Integer(), server_default="0", nullable=False))

    if not _has_column("godown_stock_movements", "bags_count"):
        with op.batch_alter_table("godown_stock_movements") as batch_op:
            batch_op.add_column(sa.Column("bags_count", sa.Integer(), server_default="0", nullable=False))


def downgrade() -> None:
    if _has_column("godown_stock_movements", "bags_count"):
        with op.batch_alter_table("godown_stock_movements") as batch_op:
            batch_op.drop_column("bags_count")

    if _has_column("paddy_lots", "initial_bags"):
        with op.batch_alter_table("paddy_lots") as batch_op:
            batch_op.drop_column("available_bags")
            batch_op.drop_column("initial_bags")

    if _has_column("inward_godown_unloadings", "godown_id"):
        with op.batch_alter_table("inward_godown_unloadings") as batch_op:
            batch_op.drop_constraint("fk_inward_godown_unloadings_godown_id", type_="foreignkey")
            batch_op.drop_index("ix_inward_godown_unloadings_godown_id")
            batch_op.drop_column("godown_id")

    if _has_table("vehicles"):
        op.drop_table("vehicles")
