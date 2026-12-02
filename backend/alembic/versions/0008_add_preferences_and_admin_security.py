"""Add user_preferences and admin_security_state tables for Option A security & DB persistence.

Revision ID: 0008_add_preferences_and_admin_security
Revises: 0007_add_dpdp_consents_review_privacy_and_qr_serials
Create Date: 2026-11-28
"""
from __future__ import annotations

from alembic import context, op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

from app.models.base import UTCDateTime, UUIDChar

revision = "0008_add_preferences_and_admin_security"
down_revision = "0007_add_dpdp_consents_review_privacy_and_qr_serials"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    offline = context.is_offline_mode()
    insp = None if offline else sa.inspect(bind)

    if insp is None or not insp.has_table("user_preferences"):
        op.create_table(
            "user_preferences",
            sa.Column("id", UUIDChar(), nullable=False),
            sa.Column("user_id", UUIDChar(), nullable=False),
            sa.Column("gender", sa.String(length=32), nullable=True),
            sa.Column("dob", sa.String(length=16), nullable=True),
            sa.Column("preferred_payment", sa.String(length=64), nullable=True),
            sa.Column("preferred_upi_masked", sa.String(length=120), nullable=True),
            sa.Column("avatar_color", sa.String(length=16), nullable=True),
            sa.Column(
                "avatar_photo_data",
                sa.Text().with_variant(mysql.LONGTEXT(), "mysql"),
                nullable=True,
            ),
            sa.Column("created_at", UTCDateTime(), nullable=False),
            sa.Column("updated_at", UTCDateTime(), nullable=False),
            sa.PrimaryKeyConstraint("id"),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.UniqueConstraint("user_id", name="uq_user_preferences_user_id"),
            mysql_engine="InnoDB",
            mysql_charset="utf8mb4",
            mysql_collate="utf8mb4_0900_ai_ci",
        )

    if insp is None or not insp.has_table("admin_security_state"):
        op.create_table(
            "admin_security_state",
            sa.Column("id", UUIDChar(), nullable=False),
            sa.Column("user_id", UUIDChar(), nullable=False),
            sa.Column("totp_secret", sa.String(length=64), nullable=True),
            sa.Column("totp_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("token_version", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("mfa_enabled_at", UTCDateTime(), nullable=True),
            sa.Column("updated_at", UTCDateTime(), nullable=False),
            sa.PrimaryKeyConstraint("id"),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.UniqueConstraint("user_id", name="uq_admin_security_state_user_id"),
            mysql_engine="InnoDB",
            mysql_charset="utf8mb4",
            mysql_collate="utf8mb4_0900_ai_ci",
        )


def downgrade() -> None:
    bind = op.get_bind()
    offline = context.is_offline_mode()
    insp = None if offline else sa.inspect(bind)
    if insp is None or insp.has_table("admin_security_state"):
        op.drop_table("admin_security_state")
    if insp is None or insp.has_table("user_preferences"):
        op.drop_table("user_preferences")
