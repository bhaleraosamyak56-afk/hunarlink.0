"""Widen admin_security_state.totp_secret to VARCHAR(255) for encrypted at-rest storage.

Revision ID: 0009_widen_totp_secret_for_encryption
Revises: 0008_add_preferences_and_admin_security
Create Date: 2026-11-29
"""
from __future__ import annotations

from alembic import context, op
import sqlalchemy as sa

revision = "0009_widen_totp_secret_for_encryption"
down_revision = "0008_add_preferences_and_admin_security"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    offline = context.is_offline_mode()
    insp = None if offline else sa.inspect(bind)

    if insp is None or insp.has_table("admin_security_state"):
        with op.batch_alter_table("admin_security_state") as batch_op:
            batch_op.alter_column(
                "totp_secret",
                existing_type=sa.String(length=64),
                type_=sa.String(length=255),
                existing_nullable=True,
                nullable=True,
            )


def downgrade() -> None:
    bind = op.get_bind()
    offline = context.is_offline_mode()
    insp = None if offline else sa.inspect(bind)

    if insp is None or insp.has_table("admin_security_state"):
        with op.batch_alter_table("admin_security_state") as batch_op:
            batch_op.alter_column(
                "totp_secret",
                existing_type=sa.String(length=255),
                type_=sa.String(length=64),
                existing_nullable=True,
                nullable=True,
            )
