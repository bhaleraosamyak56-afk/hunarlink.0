"""DPDP Storage Limitation & Retention Purge Job for HunarLink.

Purges expired operational records according to the documented retention policy:
  - `user_login_logs` older than `login_log_days` (default 90)
  - Orphaned `file_security_scans` older than `orphan_scan_days` (default 30)
    that are NOT referenced by `seller_documents`, `craft_claim_evidence`, or
    `seller_verification_applications`
  - Terminal `payment_webhook_events` older than `webhook_days` (default 90)

Usage:
  python -m scripts.retention_purge --dry-run
  python -m scripts.retention_purge --execute --login-log-days 90
"""
from __future__ import annotations

import argparse
from datetime import timedelta
from pathlib import Path
import sys
import uuid

from sqlalchemy import inspect as sa_inspect, select
from sqlalchemy.orm import Session

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.core.audit import record_audit_log
from app.core.config import get_settings
from app.core.database import get_session_factory
from app.models.base import utcnow
from app.models.core_models import (
    PaymentWebhookEvent,
    RetailOrder,
    SellerDocument,
    SellerVerificationApplication,
    StockReservation,
    UserLoginLog,
    WholesaleOrder,
)
from app.models.craftproof_models import CraftClaimEvidence, CraftUnboxingVerification
from app.models.guardrail_models import FileSecurityScan
from app.modules.guardrails.rules.inventory import release_expired_stock_reservations


def run_retention_purge(
    db: Session,
    *,
    execute: bool = False,
    login_log_days: int = 90,
    orphan_scan_days: int = 30,
    webhook_days: int = 90,
    private_storage_dir: str | None = None,
) -> dict:
    now = utcnow()
    insp = sa_inspect(db.connection())

    login_cutoff = now - timedelta(days=max(1, int(login_log_days)))
    scan_cutoff = now - timedelta(days=max(1, int(orphan_scan_days)))
    webhook_cutoff = now - timedelta(days=max(1, int(webhook_days)))

    summary = {
        "executed": bool(execute),
        "login_logs_purged": 0,
        "orphan_scans_purged": 0,
        "orphan_files_removed": 0,
        "webhook_events_purged": 0,
        "expired_reservations_released": 0,
    }

    if insp.has_table("stock_reservations") and insp.has_table("warehouse_stock"):
        if execute:
            summary["expired_reservations_released"] = release_expired_stock_reservations(db)
        else:
            candidates = list(
                db.scalars(
                    select(StockReservation).where(
                        StockReservation.reservation_status == "ACTIVE",
                        StockReservation.expires_at <= now,
                    )
                ).all()
            )
            releasable = 0
            for row in candidates:
                if row.retail_order_id:
                    ro = db.scalar(select(RetailOrder).where(RetailOrder.id == row.retail_order_id))
                    if ro is not None and (
                        ro.payment_status in {"CAPTURED", "AUTHORIZED"}
                        or ro.fulfilment_status not in {"PENDING_PAYMENT", "CANCELLED"}
                    ):
                        continue
                if row.wholesale_order_id:
                    wo = db.scalar(
                        select(WholesaleOrder).where(WholesaleOrder.id == row.wholesale_order_id)
                    )
                    if wo is not None and (
                        wo.payment_status in {"CAPTURED", "AUTHORIZED"}
                        or wo.fulfilment_status not in {"PENDING_PAYMENT", "CANCELLED"}
                    ):
                        continue
                releasable += 1
            summary["expired_reservations_released"] = releasable

    if insp.has_table("user_login_logs"):
        old_logs = list(
            db.scalars(select(UserLoginLog).where(UserLoginLog.created_at < login_cutoff)).all()
        )
        summary["login_logs_purged"] = len(old_logs)
        if execute:
            for row in old_logs:
                db.delete(row)

    if insp.has_table("file_security_scans"):
        referenced_ids: set[str] = set()
        referenced_keys: set[str] = set()
        if insp.has_table("seller_documents"):
            referenced_keys.update(
                x for x in db.scalars(select(SellerDocument.storage_key)).all() if x
            )
        if insp.has_table("craft_claim_evidence"):
            referenced_ids.update(
                x for x in db.scalars(select(CraftClaimEvidence.file_scan_id)).all() if x
            )
            referenced_keys.update(
                x for x in db.scalars(select(CraftClaimEvidence.storage_key)).all() if x
            )
        if insp.has_table("craft_unboxing_verifications"):
            referenced_ids.update(
                x for x in db.scalars(select(CraftUnboxingVerification.photo_scan_id)).all() if x
            )
        if insp.has_table("seller_verification_applications"):
            for meta in db.scalars(select(SellerVerificationApplication.submitted_metadata)).all():
                if isinstance(meta, dict):
                    scan_id = meta.get("artisan_card_scan_id")
                    if scan_id:
                        referenced_ids.add(str(scan_id))

        candidate_scans = list(
            db.scalars(
                select(FileSecurityScan).where(FileSecurityScan.created_at < scan_cutoff)
            ).all()
        )
        orphan_scans = [
            s
            for s in candidate_scans
            if s.id not in referenced_ids and (s.storage_key or "") not in referenced_keys
        ]
        summary["orphan_scans_purged"] = len(orphan_scans)

        if execute:
            storage_root = (
                Path(private_storage_dir).resolve()
                if private_storage_dir
                else Path(get_settings().private_storage_dir).resolve()
            )
            for scan in orphan_scans:
                if scan.storage_key:
                    target_path = (storage_root / scan.storage_key).resolve()
                    try:
                        target_path.relative_to(storage_root)
                        if target_path.is_file():
                            target_path.unlink(missing_ok=True)
                            summary["orphan_files_removed"] += 1
                    except Exception:
                        pass
                db.delete(scan)

    if insp.has_table("payment_webhook_events"):
        old_hooks = list(
            db.scalars(
                select(PaymentWebhookEvent).where(
                    PaymentWebhookEvent.received_at < webhook_cutoff,
                    PaymentWebhookEvent.processing_status != "RECEIVED",
                )
            ).all()
        )
        summary["webhook_events_purged"] = len(old_hooks)
        if execute:
            for hook in old_hooks:
                db.delete(hook)

    if execute:
        record_audit_log(
            db,
            actor_user_id=None,
            actor_role="SYSTEM",
            action="RETENTION_PURGE_EXECUTED",
            target_type="retention_policy",
            target_id="scheduled_purge",
            correlation_id=uuid.uuid4().hex,
            new_values=summary,
        )
        db.commit()
    else:
        db.rollback()

    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Purge expired HunarLink operational records.")
    parser.add_argument(
        "--execute",
        action="store_true",
        help="Commit deletions (omit for dry-run preview).",
    )
    parser.add_argument("--login-log-days", type=int, default=90)
    parser.add_argument("--orphan-scan-days", type=int, default=30)
    parser.add_argument("--webhook-days", type=int, default=90)
    args = parser.parse_args()

    settings = get_settings()
    SessionFactory = get_session_factory()
    with SessionFactory() as db:
        res = run_retention_purge(
            db,
            execute=args.execute,
            login_log_days=args.login_log_days,
            orphan_scan_days=args.orphan_scan_days,
            webhook_days=args.webhook_days,
            private_storage_dir=settings.private_storage_dir,
        )
    print(res)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
