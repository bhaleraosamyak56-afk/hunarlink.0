"""Authenticated, short-lived Cloudinary signatures for direct browser image uploads."""
from __future__ import annotations

import hashlib
import time
import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

from app.core.auth import AuthenticatedPrincipal, require_platform_role
from app.core.config import Settings, get_settings
from app.core.security import SlidingWindowRateLimiter

router = APIRouter(prefix="/media/cloudinary", tags=["Media Uploads"])
_signature_limiter = SlidingWindowRateLimiter(max_requests=30, window_seconds=60)


class CloudinaryUploadSignature(BaseModel):
    cloud_name: str
    api_key: str
    timestamp: int
    signature: str
    folder: str
    public_id: str
    overwrite: bool
    upload_url: str


def cloudinary_signature(params: dict[str, Any], api_secret: str) -> str:
    """Build Cloudinary's SHA-1 upload signature from sorted, non-empty params."""
    canonical = "&".join(
        f"{key}={value}"
        for key, value in sorted(params.items())
        if value is not None and value != ""
    )
    # Cloudinary's upload API uses SHA-1 over the canonical params plus the
    # API secret (not HMAC-SHA1).
    return hashlib.sha1(f"{canonical}{api_secret}".encode("utf-8")).hexdigest()


@router.post("/signature", response_model=CloudinaryUploadSignature)
def create_cloudinary_upload_signature(
    principal: AuthenticatedPrincipal = Depends(require_platform_role("DIRECT_SELLER")),
    settings: Settings = Depends(get_settings),
) -> CloudinaryUploadSignature:
    """Issue a constrained signature; the Cloudinary API secret never reaches the browser."""
    cloud_name = settings.cloudinary_cloud_name.strip()
    api_key = settings.cloudinary_api_key.strip()
    api_secret = settings.cloudinary_api_secret.get_secret_value().strip()
    if not cloud_name or not api_key or not api_secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Cloudinary image storage is not configured on this environment.",
        )

    allowed, _retry_after = _signature_limiter.allow(f"cloudinary-sign:{principal.user_id}")
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Image upload limit reached. Please wait before trying again.",
            headers={"Retry-After": "60"},
        )

    timestamp = int(time.time())
    # IDs are generated server-side so uploads cannot overwrite another artisan's asset.
    folder = f"hunarlink/products/{principal.user_id}"
    public_id = uuid.uuid4().hex
    params = {
        "folder": folder,
        "overwrite": "false",
        "public_id": public_id,
        "timestamp": timestamp,
    }
    signature = cloudinary_signature(params, api_secret)

    return CloudinaryUploadSignature(
        cloud_name=cloud_name,
        api_key=api_key,
        timestamp=timestamp,
        signature=signature,
        folder=folder,
        public_id=public_id,
        overwrite=False,
        upload_url=f"https://api.cloudinary.com/v1_1/{cloud_name}/image/upload",
    )
