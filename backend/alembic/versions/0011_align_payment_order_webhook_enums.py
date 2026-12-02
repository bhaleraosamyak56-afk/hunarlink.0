"""Align MySQL order payment_status and webhook processing_status ENUMs with application lifecycle.

Revision ID: 0011_align_payment_order_webhook_enums
Revises: 0010_add_craft_unboxing_verifications
Create Date: 2026-11-27
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0011_align_payment_order_webhook_enums"
down_revision = "0010_add_craft_unboxing_verifications"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "mysql":
        return

    op.execute(
        sa.text(
            "ALTER TABLE `retail_orders` MODIFY COLUMN `payment_status` "
            "ENUM('PENDING', 'ORDER_CREATED', 'AUTHORIZED', 'CAPTURED', 'PAID', "
            "'FAILED', 'PARTIALLY_REFUNDED', 'REFUNDED', 'COD_PENDING', 'COD_COLLECTED') "
            "NOT NULL DEFAULT 'PENDING'"
        )
    )
    op.execute(
        sa.text(
            "ALTER TABLE `wholesale_orders` MODIFY COLUMN `payment_status` "
            "ENUM('PENDING', 'ORDER_CREATED', 'AUTHORIZED', 'CAPTURED', 'PAID', "
            "'FAILED', 'PARTIALLY_REFUNDED', 'REFUNDED', 'COD_PENDING', 'COD_COLLECTED') "
            "NOT NULL DEFAULT 'PENDING'"
        )
    )
    op.execute(
        sa.text(
            "ALTER TABLE `payment_webhook_events` MODIFY COLUMN `processing_status` "
            "ENUM('RECEIVED', 'PROCESSED', 'DUPLICATE_IGNORED', 'IGNORED_OUT_OF_ORDER', "
            "'IGNORED_UNMATCHED', 'IGNORED_UNHANDLED_EVENT', "
            "'FAILED_AMOUNT_OR_CURRENCY_MISMATCH', 'FAILED') "
            "NOT NULL DEFAULT 'RECEIVED'"
        )
    )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "mysql":
        return

    op.execute(
        sa.text(
            "ALTER TABLE `payment_webhook_events` MODIFY COLUMN `processing_status` "
            "ENUM('RECEIVED', 'PROCESSED', 'DUPLICATE_IGNORED', 'IGNORED_OUT_OF_ORDER', 'FAILED') "
            "NOT NULL DEFAULT 'RECEIVED'"
        )
    )
    op.execute(
        sa.text(
            "ALTER TABLE `wholesale_orders` MODIFY COLUMN `payment_status` "
            "ENUM('PENDING', 'AUTHORIZED', 'PAID', 'FAILED', "
            "'PARTIALLY_REFUNDED', 'REFUNDED', 'COD_PENDING', 'COD_COLLECTED') "
            "NOT NULL DEFAULT 'PENDING'"
        )
    )
    op.execute(
        sa.text(
            "ALTER TABLE `retail_orders` MODIFY COLUMN `payment_status` "
            "ENUM('PENDING', 'AUTHORIZED', 'PAID', 'FAILED', "
            "'PARTIALLY_REFUNDED', 'REFUNDED', 'COD_PENDING', 'COD_COLLECTED') "
            "NOT NULL DEFAULT 'PENDING'"
        )
    )
