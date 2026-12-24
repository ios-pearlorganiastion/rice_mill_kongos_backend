"""add fcm tokens and push notifications

Revision ID: c4e8a91b2d03
Revises: f966de28e717
Create Date: 2026-12-24 14:46:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "c4e8a91b2d03"
down_revision: Union[str, Sequence[str], None] = "f966de28e717"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "user_fcm_tokens",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("fcm_token", sa.String(length=512), nullable=False),
        sa.Column("device_type", sa.String(length=30), nullable=False, server_default="web"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("updated_by", sa.Integer(), nullable=True),
        sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("fcm_token"),
    )
    op.create_index("ix_user_fcm_tokens_user_id", "user_fcm_tokens", ["user_id"], unique=False)
    op.create_index("ix_user_fcm_tokens_fcm_token", "user_fcm_tokens", ["fcm_token"], unique=True)
    op.create_index("ix_user_fcm_tokens_is_active", "user_fcm_tokens", ["is_active"], unique=False)

    op.create_table(
        "push_notifications",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("recipient_user_id", sa.Integer(), nullable=False),
        sa.Column("target_role", sa.String(length=50), nullable=True),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("notification_type", sa.String(length=60), nullable=False, server_default="GENERAL"),
        sa.Column("data_json", sa.Text(), nullable=True),
        sa.Column("is_read", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("fcm_sent", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("updated_by", sa.Integer(), nullable=True),
        sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.ForeignKeyConstraint(["recipient_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_push_notifications_recipient_user_id", "push_notifications", ["recipient_user_id"], unique=False)
    op.create_index("ix_push_notifications_target_role", "push_notifications", ["target_role"], unique=False)
    op.create_index("ix_push_notifications_notification_type", "push_notifications", ["notification_type"], unique=False)
    op.create_index("ix_push_notifications_is_read", "push_notifications", ["is_read"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_push_notifications_is_read", table_name="push_notifications")
    op.drop_index("ix_push_notifications_notification_type", table_name="push_notifications")
    op.drop_index("ix_push_notifications_target_role", table_name="push_notifications")
    op.drop_index("ix_push_notifications_recipient_user_id", table_name="push_notifications")
    op.drop_table("push_notifications")

    op.drop_index("ix_user_fcm_tokens_is_active", table_name="user_fcm_tokens")
    op.drop_index("ix_user_fcm_tokens_fcm_token", table_name="user_fcm_tokens")
    op.drop_index("ix_user_fcm_tokens_user_id", table_name="user_fcm_tokens")
    op.drop_table("user_fcm_tokens")
