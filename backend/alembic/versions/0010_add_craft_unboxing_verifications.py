"""Add craft_unboxing_verifications table for physical CraftProof unboxing verification.

Revision ID: 0010_add_craft_unboxing_verifications
Revises: 0009_widen_totp_secret_for_encryption
Create Date: 2026-11-29
"""
from __future__ import annotations

from alembic import context, op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

revision = "0010_add_craft_unboxing_verifications"
down_revision = "0009_widen_totp_secret_for_encryption"
branch_labels = None
depends_on = None


def _uuid_col() -> sa.types.TypeEngine:
    return sa.String(length=36).with_variant(
        mysql.CHAR(36, charset="ascii", collation="ascii_bin"), "mysql"
    )


def upgrade() -> None:
    bind = op.get_bind()
    offline = context.is_offline_mode()
    insp = None if offline else sa.inspect(bind)

    if insp is None or not insp.has_table("craft_unboxing_verifications"):
        op.create_table(
            "craft_unboxing_verifications",
            sa.Column("id", _uuid_col(), nullable=False),
            sa.Column("passport_id", _uuid_col(), nullable=False),
            sa.Column("retail_order_id", _uuid_col(), nullable=True),
            sa.Column("verifier_user_id", _uuid_col(), nullable=True),
            sa.Column("entered_serial", sa.String(length=64), nullable=False),
            sa.Column("qr_signature_valid", sa.Boolean(), nullable=True),
            sa.Column("seal_intact", sa.Boolean(), nullable=False, server_default=sa.text("1")),
            sa.Column(
                "unboxing_status",
                sa.String(length=32),
                nullable=False,
                server_default=sa.text("'VERIFIED_AUTHENTIC'"),
            ),
            sa.Column("photo_scan_id", _uuid_col(), nullable=True),
            sa.Column("buyer_notes", sa.String(length=1000), nullable=True),
            sa.Column(
                "verified_at",
                sa.DateTime(),
                nullable=False,
                server_default=sa.text("CURRENT_TIMESTAMP"),
            ),
            sa.Column(
                "created_at",
                sa.DateTime(),
                nullable=False,
                server_default=sa.text("CURRENT_TIMESTAMP"),
            ),
            sa.ForeignKeyConstraint(
                ["passport_id"],
                ["craft_passports.id"],
                name="fk_cuv_passport",
                ondelete="CASCADE",
            ),
            sa.ForeignKeyConstraint(
                ["retail_order_id"],
                ["retail_orders.id"],
                name="fk_cuv_order",
                ondelete="SET NULL",
            ),
            sa.ForeignKeyConstraint(
                ["verifier_user_id"],
                ["users.id"],
                name="fk_cuv_user",
                ondelete="SET NULL",
            ),
            sa.PrimaryKeyConstraint("id"),
            mysql_engine="InnoDB",
            mysql_charset="utf8mb4",
            mysql_collate="utf8mb4_0900_ai_ci",
        )
        op.create_index("idx_cuv_passport", "craft_unboxing_verifications", ["passport_id"])
        op.create_index("idx_cuv_order", "craft_unboxing_verifications", ["retail_order_id"])
        op.create_index("idx_cuv_user", "craft_unboxing_verifications", ["verifier_user_id"])
        op.create_index("idx_cuv_status", "craft_unboxing_verifications", ["unboxing_status"])


def downgrade() -> None:
    bind = op.get_bind()
    offline = context.is_offline_mode()
    insp = None if offline else sa.inspect(bind)

    if insp is None or insp.has_table("craft_unboxing_verifications"):
        op.drop_table("craft_unboxing_verifications")
