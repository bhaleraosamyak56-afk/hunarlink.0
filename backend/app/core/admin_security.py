"""Password hashing (PBKDF2-HMAC-SHA256) & HS256 JWT helpers for dedicated Admin login.

Security rules:
  - Passwords are NEVER stored in plaintext; always salted PBKDF2-HMAC-SHA256
    with 390,000 iterations and constant-time comparison.
  - Admin JWTs carry `iss="hunarlink-admin"` and `token_type="admin_password_session"`,
    and every protected request still re-checks `admin_credentials`, `admin_profiles`,
    and `ADMIN` role live in the database.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

import jwt
from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from sqlalchemy import inspect as sa_inspect, select
from sqlalchemy.orm import Session

from app.core.audit import record_audit_log
from app.core.config import Settings

PBKDF2_ITERATIONS = 390_000
ADMIN_JWT_ISSUER = "hunarlink-admin"
ADMIN_TOKEN_TYPE = "admin_password_session"

# Ephemeral runtime fallback used only in local dev when ADMIN_JWT_SECRET is unset in .env
_PROCESS_FALLBACK_SECRET = secrets.token_urlsafe(48)
_REVOKED_JTIS_LOCK = threading.Lock()
_REVOKED_JTIS_CACHE: set[str] = set()


def _signing_secret(settings: Settings) -> str:
    configured = settings.admin_jwt_secret.get_secret_value().strip()
    if configured:
        return configured
    if settings.is_production:
        raise RuntimeError("ADMIN_JWT_SECRET must be configured in production.")
    return _PROCESS_FALLBACK_SECRET


def _totp_fernet(settings: Settings) -> Fernet:
    raw_key = settings.admin_totp_encryption_key.get_secret_value().strip()
    if not raw_key:
        raw_key = _signing_secret(settings)
    hkdf = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=b"hunarlink-admin-totp-salt-v1",
        info=b"hunarlink-admin-totp-fernet-v1",
    )
    derived = hkdf.derive(raw_key.encode("utf-8"))
    return Fernet(base64.urlsafe_b64encode(derived))


def encrypt_totp_secret(plain_secret: str, settings: Settings) -> str:
    cleaned = "".join(plain_secret.strip().split()).upper()
    if not cleaned:
        raise ValueError("TOTP secret cannot be empty.")
    token = _totp_fernet(settings).encrypt(cleaned.encode("utf-8")).decode("ascii")
    return f"enc:v1:{token}"


def decrypt_totp_secret(stored_value: str | None, settings: Settings) -> str:
    raw = (stored_value or "").strip()
    if not raw:
        return ""
    if raw.startswith("enc:v1:"):
        token = raw[len("enc:v1:") :]
        try:
            return _totp_fernet(settings).decrypt(token.encode("ascii")).decode("utf-8")
        except (InvalidToken, ValueError):
            return ""
    # Legacy plaintext Base32 support for zero-downtime migration
    return raw


def is_totp_secret_encrypted(stored_value: str | None) -> bool:
    return (stored_value or "").strip().startswith("enc:v1:")


def hash_admin_password(plain_password: str) -> str:
    if not plain_password or len(plain_password) < 8:
        raise ValueError("Admin password must be at least 8 characters long.")
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac(
        "sha256",
        plain_password.encode("utf-8"),
        salt.encode("utf-8"),
        PBKDF2_ITERATIONS,
    )
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt}${dk.hex()}"


def verify_admin_password(plain_password: str, stored_hash: str) -> bool:
    if not plain_password or not stored_hash:
        return False
    try:
        parts = stored_hash.split("$")
        if len(parts) != 4 or parts[0] != "pbkdf2_sha256":
            return False
        iterations = int(parts[1])
        salt = parts[2]
        expected_hex = parts[3]
        dk = hashlib.pbkdf2_hmac(
            "sha256",
            plain_password.encode("utf-8"),
            salt.encode("utf-8"),
            iterations,
        )
        return hmac.compare_digest(dk.hex(), expected_hex)
    except Exception:
        return False


def create_admin_session_token(
    *,
    user_id: str,
    email: str = "",
    token_version: int = 1,
    settings: Settings,
) -> tuple[str, int]:
    now = datetime.now(timezone.utc)
    ttl = int(settings.admin_session_ttl_seconds)
    # Keep PII (such as email) out of JWT payloads; DB lookup loads current email.
    payload = {
        "sub": user_id,
        "jti": uuid.uuid4().hex,
        "tv": int(token_version),
        "iss": ADMIN_JWT_ISSUER,
        "token_type": ADMIN_TOKEN_TYPE,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=ttl)).timestamp()),
    }
    token = jwt.encode(payload, _signing_secret(settings), algorithm="HS256")
    return token, ttl


def generate_totp_secret() -> str:
    """Generate a 160-bit Base32 RFC 6238 secret without padding."""
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def _normalize_base32_secret(secret: str) -> bytes:
    cleaned = "".join(secret.strip().split()).upper()
    pad = (-len(cleaned)) % 8
    return base64.b32decode(cleaned + ("=" * pad), casefold=True)


def generate_totp_code(
    secret: str,
    *,
    for_time: int | None = None,
    step: int = 30,
    digits: int = 6,
) -> str:
    key = _normalize_base32_secret(secret)
    counter = int((for_time if for_time is not None else time.time()) // step)
    msg = struct.pack(">Q", counter)
    digest = hmac.new(key, msg, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code_int = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return str(code_int % (10**digits)).zfill(digits)


def verify_totp_code(
    secret: str,
    code: str,
    *,
    for_time: int | None = None,
    valid_window: int = 1,
    step: int = 30,
    digits: int = 6,
) -> bool:
    if not secret or not code:
        return False
    cleaned = "".join(c for c in code.strip() if c.isdigit())
    if len(cleaned) != digits:
        return False
    ts = int(for_time if for_time is not None else time.time())
    try:
        for delta in range(-valid_window, valid_window + 1):
            candidate = generate_totp_code(secret, for_time=ts + (delta * step), step=step, digits=digits)
            if hmac.compare_digest(candidate, cleaned):
                return True
    except Exception:
        return False
    return False


def build_totp_uri(*, email: str, secret: str, issuer: str = "HunarLink Admin") -> str:
    label = quote(f"{issuer}:{email}")
    iss = quote(issuer)
    return f"otpauth://totp/{label}?secret={secret}&issuer={iss}&algorithm=SHA1&digits=6&period=30"


def get_admin_token_version(db: Session, user_id: str) -> int:
    try:
        if not sa_inspect(db.connection()).has_table("admin_security_state"):
            return 1
        from app.models.core_models import AdminSecurityState

        row = db.scalar(select(AdminSecurityState).where(AdminSecurityState.user_id == user_id))
        return int(row.token_version) if row is not None else 1
    except Exception:
        return 1


def revoke_admin_jti(
    db: Session,
    *,
    jti: str,
    user_id: str,
    correlation_id: str = "",
    ip_address: str | None = None,
) -> None:
    clean_jti = (jti or "").strip()
    if not clean_jti:
        return
    with _REVOKED_JTIS_LOCK:
        _REVOKED_JTIS_CACHE.add(clean_jti)
        if len(_REVOKED_JTIS_CACHE) > 20_000:
            _REVOKED_JTIS_CACHE.clear()
            _REVOKED_JTIS_CACHE.add(clean_jti)
    record_audit_log(
        db,
        actor_user_id=user_id,
        actor_role="ADMIN",
        action="ADMIN_SESSION_REVOKED",
        target_type="admin_sessions",
        target_id=clean_jti,
        correlation_id=correlation_id or uuid.uuid4().hex,
        ip_address=ip_address,
    )


def is_admin_jti_revoked(db: Session, jti: str | None) -> bool:
    clean_jti = (jti or "").strip()
    if not clean_jti:
        return False
    with _REVOKED_JTIS_LOCK:
        if clean_jti in _REVOKED_JTIS_CACHE:
            return True
    try:
        from app.models.core_models import AuditLog

        found = db.scalar(
            select(AuditLog.id)
            .where(
                AuditLog.action == "ADMIN_SESSION_REVOKED",
                AuditLog.target_id == clean_jti,
            )
            .limit(1)
        )
        if found is not None:
            with _REVOKED_JTIS_LOCK:
                _REVOKED_JTIS_CACHE.add(clean_jti)
            return True
    except Exception:
        return False
    return False


def verify_admin_session_token(token: str, settings: Settings) -> dict | None:
    """Return decoded claims if `token` is a valid HunarLink Admin HS256 JWT, else None."""
    try:
        header = jwt.get_unverified_header(token)
    except Exception:
        return None
    if header.get("alg") != "HS256":
        return None
    try:
        claims = jwt.decode(
            token,
            _signing_secret(settings),
            algorithms=["HS256"],
            issuer=ADMIN_JWT_ISSUER,
            leeway=15,
        )
        if claims.get("token_type") != ADMIN_TOKEN_TYPE or not claims.get("sub"):
            return None
        return claims
    except Exception:
        return None
