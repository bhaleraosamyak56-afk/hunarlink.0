"""Svix-verified Clerk webhook handler (`POST /api/v1/webhooks/clerk`).

Synchronizes out-of-band user deletions and profile/email updates made directly
in the Clerk Dashboard so HunarLink never retains stale PII or active sessions
after an external Clerk deletion.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import record_audit_log
from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.security import get_client_ip
from app.models.core_models import AuditLog, User
from app.modules.auth.deletion import execute_user_deletion

clerk_webhook_router = APIRouter(tags=["Webhooks (Clerk)"])

_SVIX_TOLERANCE_SECONDS = 300


def _decode_svix_secret(secret: str) -> bytes:
    cleaned = secret.strip()
    if cleaned.startswith("whsec_"):
        cleaned = cleaned[len("whsec_") :]
    pad = (-len(cleaned)) % 4
    return base64.b64decode(cleaned + ("=" * pad))


def verify_svix_signature(
    *,
    raw_body: bytes,
    svix_id: str | None,
    svix_timestamp: str | None,
    svix_signature: str | None,
    webhook_secret: str,
    now_ts: int | None = None,
) -> bool:
    if not svix_id or not svix_timestamp or not svix_signature or not webhook_secret:
        return False
    try:
        ts_int = int(svix_timestamp.strip())
    except ValueError:
        return False
    current = int(time.time()) if now_ts is None else int(now_ts)
    if abs(current - ts_int) > _SVIX_TOLERANCE_SECONDS:
        return False

    try:
        key = _decode_svix_secret(webhook_secret)
    except Exception:
        return False

    signed_payload = f"{svix_id}.{svix_timestamp}.".encode("utf-8") + raw_body
    expected_b64 = base64.b64encode(hmac.new(key, signed_payload, hashlib.sha256).digest()).decode(
        "ascii"
    )
    for token in svix_signature.strip().split():
        parts = token.split(",", 1)
        if len(parts) == 2 and parts[0] == "v1":
            if hmac.compare_digest(parts[1], expected_b64):
                return True
    return False


@clerk_webhook_router.post("/webhooks/clerk")
async def clerk_webhook(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    secret = settings.clerk_webhook_secret.get_secret_value().strip()
    if not secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="CLERK_WEBHOOK_SECRET is not configured on this server.",
        )

    raw_body = await request.body()
    svix_id = request.headers.get("svix-id")
    svix_ts = request.headers.get("svix-timestamp")
    svix_sig = request.headers.get("svix-signature")

    if not verify_svix_signature(
        raw_body=raw_body,
        svix_id=svix_id,
        svix_timestamp=svix_ts,
        svix_signature=svix_sig,
        webhook_secret=secret,
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid Clerk webhook signature.",
        )

    # Idempotent replay guard
    existing = db.scalar(
        select(AuditLog.id)
        .where(
            AuditLog.action == "CLERK_WEBHOOK_PROCESSED",
            AuditLog.target_id == (svix_id or ""),
        )
        .limit(1)
    )
    if existing is not None:
        return {"received": True, "idempotent_replay": True}

    try:
        event = json.loads(raw_body.decode("utf-8"))
    except Exception:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Malformed webhook JSON.")

    event_type = str(event.get("type") or "").strip()
    data = event.get("data") if isinstance(event.get("data"), dict) else {}
    clerk_user_id = str(data.get("id") or "").strip()

    outcome = "ignored"
    if event_type == "user.deleted" and clerk_user_id:
        user = db.scalar(select(User).where(User.clerk_user_id == clerk_user_id))
        if user is not None:
            execute_user_deletion(
                db,
                user=user,
                actor_user_id=None,
                actor_role="CLERK_WEBHOOK",
                reason="Out-of-band deletion from Clerk Dashboard",
                request=request,
                clerk_secret="",
                allow_purge_if_clean=False,
                audit_action="CLERK_WEBHOOK_USER_DELETED",
                self_delete_mode=False,
            )
            outcome = "user_anonymized"
        else:
            outcome = "user_not_found"

    elif event_type == "user.updated" and clerk_user_id:
        user = db.scalar(select(User).where(User.clerk_user_id == clerk_user_id))
        if user is not None and user.account_status == "ACTIVE":
            primary_email_id = data.get("primary_email_address_id")
            for addr in data.get("email_addresses") or []:
                if isinstance(addr, dict) and (
                    not primary_email_id or addr.get("id") == primary_email_id
                ):
                    new_email = str(addr.get("email_address") or "").strip().lower()
                    ver = addr.get("verification") if isinstance(addr.get("verification"), dict) else {}
                    is_ver = str(ver.get("status") or "").lower() == "verified"
                    if new_email and is_ver:
                        conflict = db.scalar(
                            select(User.id).where(User.email == new_email, User.id != user.id)
                        )
                        if conflict is None:
                            user.email = new_email
                            user.email_verified = True
                    break
            first = str(data.get("first_name") or "").strip()
            last = data.get("last_name")
            if first:
                user.first_name = first[:100]
            if last is not None:
                user.last_name = str(last).strip()[:100] or None
            user.display_name = f"{user.first_name} {user.last_name or ''}".strip()[:160]
            outcome = "user_updated"

    record_audit_log(
        db,
        actor_user_id=None,
        actor_role="CLERK_WEBHOOK",
        action="CLERK_WEBHOOK_PROCESSED",
        target_type="clerk_webhooks",
        target_id=(svix_id or uuid.uuid4().hex)[:64],
        correlation_id=getattr(request.state, "correlation_id", "") or str(uuid.uuid4()),
        new_values={"event_type": event_type, "clerk_user_id": clerk_user_id, "outcome": outcome},
        ip_address=get_client_ip(request, trust_proxy=settings.trust_proxy_headers),
    )
    db.commit()
    return {"received": True, "event_type": event_type, "outcome": outcome}
