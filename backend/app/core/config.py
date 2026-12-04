"""Typed application settings loaded from environment variables (never hardcoded)."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import List, Tuple

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL

# backend/app/core/config.py -> backend/
BACKEND_DIR = Path(__file__).resolve().parents[2]
# `backend/.env` is authoritative no matter which directory the process was
# started from; a `.env` in the current working directory is read first and may
# fill gaps, but pydantic-settings lets later files win, so `backend/.env`
# overrides it. Relative paths like PRIVATE_STORAGE_DIR are resolved against the
# backend folder (see `private_storage_path`) so uploads never land in the
# frontend's folder when the API is started from the repository root.
_ENV_FILES: Tuple[str, ...] = (".env", str(BACKEND_DIR / ".env"))


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_ENV_FILES,
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_env: str = Field(default="development")
    app_name: str = Field(default="HunarLink API")
    api_v1_prefix: str = Field(default="/api/v1")
    debug: bool = Field(default=False)

    # Explicit CORS & Host allowlists (never wildcard in production)
    cors_allowed_origins: str = Field(
        default=(
            "http://localhost:5173,http://127.0.0.1:5173,"
            "http://localhost:5174,http://127.0.0.1:5174,"
            "http://localhost:5175,http://127.0.0.1:5175"
        )
    )
    trusted_hosts: str = Field(default="localhost,127.0.0.1,testserver")
    frontend_base_url: str = Field(default="http://localhost:5173")

    # MySQL 8.4 LTS connection parts
    mysql_host: str = Field(default="127.0.0.1")
    mysql_port: int = Field(default=3306)
    mysql_database: str = Field(default="hunarlink")
    mysql_user: str = Field(default="hunarlink_app")
    mysql_password: SecretStr = Field(default=SecretStr(""))
    mysql_charset: str = Field(default="utf8mb4")
    # Optional CA-verified TLS settings for TiDB Cloud / remote MySQL-compatible DBs.
    mysql_ssl_ca: str = Field(default="")
    mysql_ssl_verify_cert: bool = Field(default=True)
    mysql_ssl_verify_identity: bool = Field(default=True)
    database_url: str = Field(default="")
    db_pool_size: int = Field(default=10, ge=1, le=100)
    db_max_overflow: int = Field(default=20, ge=0, le=200)
    db_pool_recycle_seconds: int = Field(default=1800, ge=60, le=86400)
    db_pool_timeout_seconds: int = Field(default=30, ge=5, le=120)

    # Clerk authentication (identity only)
    clerk_issuer: str = Field(default="")
    clerk_jwks_url: str = Field(default="")
    clerk_audience: str = Field(default="")
    clerk_webhook_secret: SecretStr = Field(default=SecretStr(""))
    clerk_secret_key: SecretStr = Field(default=SecretStr(""))

    # Dedicated Admin Email+Password JWT signing secret (HS256; never hardcode in prod)
    admin_jwt_secret: SecretStr = Field(default=SecretStr(""))
    admin_totp_encryption_key: SecretStr = Field(default=SecretStr(""))
    admin_session_ttl_seconds: int = Field(default=28800, ge=300, le=86400)

    # CraftProof HMAC-SHA256 QR signing secret (configure in prod; ephemeral fallback in dev)
    qr_signing_secret: SecretStr = Field(default=SecretStr(""))

    # Automated DPDP retention purge scheduler (opt-in background loop)
    retention_scheduler_enabled: bool = Field(default=False)
    retention_purge_interval_hours: int = Field(default=24, ge=1, le=720)

    # Razorpay Standard Checkout (India / INR initial release)
    razorpay_mode: str = Field(default="test")
    razorpay_key_id: str = Field(default="")
    razorpay_key_secret: SecretStr = Field(default=SecretStr(""))
    razorpay_webhook_secret: SecretStr = Field(default=SecretStr(""))
    razorpay_currency: str = Field(default="INR")
    razorpay_timeout_seconds: int = Field(default=15, ge=2, le=60)

    # Cloudinary public product-image delivery (API secret is backend-only)
    cloudinary_cloud_name: str = Field(default="")
    cloudinary_api_key: str = Field(default="")
    cloudinary_api_secret: SecretStr = Field(default=SecretStr(""))

    # Private document storage & ASIGS file security
    private_storage_dir: str = Field(default="./var/private_uploads")
    max_upload_size_bytes: int = Field(default=5 * 1024 * 1024, ge=1024)
    malware_scanner_mode: str = Field(default="disabled")
    require_clean_scan_for_download: bool = Field(default=False)
    malware_scanner_host: str = Field(default="127.0.0.1")
    malware_scanner_port: int = Field(default=3310, ge=1, le=65535)
    malware_scanner_timeout_seconds: int = Field(default=10, ge=1, le=60)
    trust_proxy_headers: bool = Field(default=False)

    # GI reference dataset version for deterministic verification
    gi_reference_dataset_version: str = Field(default="unconfigured")

    @property
    def is_production(self) -> bool:
        return self.app_env.strip().lower() == "production"

    def validate_production_readiness(self) -> None:
        """Fail fast at startup if production secrets or allowlists are unsafe."""
        if not self.is_production:
            return
        errors: list[str] = []
        if len(self.admin_jwt_secret.get_secret_value().strip()) < 32:
            errors.append("ADMIN_JWT_SECRET must be set to at least 32 characters in production.")
        if len(self.qr_signing_secret.get_secret_value().strip()) < 32:
            errors.append("QR_SIGNING_SECRET must be set to at least 32 characters in production.")
        if not self.clerk_issuer.strip() or not self.clerk_jwks_url.strip():
            errors.append("CLERK_ISSUER and CLERK_JWKS_URL must be configured in production.")
        if self.malware_scanner_mode.strip().lower() not in ("clamav", "clamd"):
            errors.append("MALWARE_SCANNER_MODE must be configured ('clamav' or 'clamd') in production.")
        if self.razorpay_key_id.strip():
            if not self.razorpay_key_secret.get_secret_value().strip():
                errors.append("RAZORPAY_KEY_SECRET must be configured when RAZORPAY_KEY_ID is set.")
            if not self.razorpay_webhook_secret.get_secret_value().strip():
                errors.append("RAZORPAY_WEBHOOK_SECRET must be configured when RAZORPAY_KEY_ID is set.")
        origins = self.cors_origins_list
        if not origins or any(o == "*" or o.endswith("://*") for o in origins):
            errors.append("CORS_ALLOWED_ORIGINS must list explicit non-wildcard origins in production.")
        hosts = self.trusted_hosts_list
        if not hosts or "*" in hosts:
            errors.append("TRUSTED_HOSTS must list explicit non-wildcard hostnames in production.")
        if errors:
            raise RuntimeError("Production configuration check failed: " + " | ".join(errors))

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.cors_allowed_origins.split(",") if o.strip()]

    @property
    def trusted_hosts_list(self) -> List[str]:
        return [h.strip() for h in self.trusted_hosts.split(",") if h.strip()]

    @property
    def private_storage_path(self) -> Path:
        """Absolute private-upload root, anchored to `backend/` unless absolute.

        Uploaded KYC/craft documents are stored and later looked up relative to
        this root, so it must not move with the working directory: starting the
        API from the repo root used to write them under the frontend's `app/`.
        """
        configured = Path(self.private_storage_dir).expanduser()
        if configured.is_absolute():
            return configured.resolve()
        return (BACKEND_DIR / configured).resolve()

    def build_mysql_url(self) -> URL:
        """Build a safe SQLAlchemy MySQL URL even when passwords contain special chars."""
        return URL.create(
            drivername="mysql+pymysql",
            username=self.mysql_user,
            password=self.mysql_password.get_secret_value(),
            host=self.mysql_host,
            port=self.mysql_port,
            database=self.mysql_database,
            query={"charset": self.mysql_charset},
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
