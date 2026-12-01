from __future__ import annotations

import hashlib
import hmac

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.auth import AuthenticatedPrincipal, get_current_principal
from app.core.config import Settings, get_settings
from app.modules.media.cloudinary import cloudinary_signature, router
from app.modules.storefront.schemas import SellerStudioListingInput


def test_cloudinary_signature_uses_sorted_params_and_backend_secret() -> None:
    params = {
        "timestamp": 1712345678,
        "folder": "hunarlink/products/seller-1",
        "public_id": "image-123",
        "overwrite": "false",
    }
    secret = "test-cloudinary-secret"
    expected_payload = (
        "folder=hunarlink/products/seller-1&overwrite=false&public_id=image-123&timestamp=1712345678"
        + secret
    )
    expected = hmac.new(secret.encode(), expected_payload.encode(), hashlib.sha1).hexdigest()

    assert cloudinary_signature(params, secret) == expected
    assert cloudinary_signature(dict(reversed(list(params.items()))), secret) == expected


def _signature_test_client(settings: Settings, *, roles: frozenset[str] = frozenset({"DIRECT_SELLER"})) -> TestClient:
    app = FastAPI()
    app.include_router(router, prefix="/api/v1")
    principal = AuthenticatedPrincipal(
        user_id="seller-test-id",
        clerk_user_id="clerk-seller-test-id",
        email="seller@example.test",
        account_status="ACTIVE",
        roles=roles,
    )
    app.dependency_overrides[get_current_principal] = lambda: principal
    app.dependency_overrides[get_settings] = lambda: settings
    return TestClient(app)


def test_signed_upload_endpoint_is_authenticated_and_scoped() -> None:
    settings = Settings(
        _env_file=None,
        cloudinary_cloud_name="hunarlink-demo",
        cloudinary_api_key="public-key",
        cloudinary_api_secret="private-secret",
    )
    with _signature_test_client(settings) as client:
        response = client.post("/api/v1/media/cloudinary/signature")

    assert response.status_code == 200
    data = response.json()
    assert data["upload_url"] == "https://api.cloudinary.com/v1_1/hunarlink-demo/image/upload"
    assert data["folder"] == "hunarlink/products/seller-test-id"
    assert data["public_id"]
    params = {
        "folder": data["folder"],
        "overwrite": "false",
        "public_id": data["public_id"],
        "timestamp": data["timestamp"],
    }
    assert data["signature"] == cloudinary_signature(params, "private-secret")
    assert "private-secret" not in response.text


def test_signed_upload_endpoint_requires_direct_seller_role() -> None:
    settings = Settings(
        _env_file=None,
        cloudinary_cloud_name="hunarlink-demo",
        cloudinary_api_key="public-key",
        cloudinary_api_secret="private-secret",
    )
    with _signature_test_client(settings, roles=frozenset({"CUSTOMER"})) as client:
        response = client.post("/api/v1/media/cloudinary/signature")

    assert response.status_code == 403


def test_signed_upload_endpoint_reports_missing_cloudinary_configuration() -> None:
    with _signature_test_client(Settings(_env_file=None)) as client:
        response = client.post("/api/v1/media/cloudinary/signature")

    assert response.status_code == 503


def _listing_input(image_url: str) -> SellerStudioListingInput:
    return SellerStudioListingInput(
        title="Handwoven Pashmina Shawl",
        guild="pashmina",
        selling_price="25000",
        image_url=image_url,
    )


def test_seller_listing_accepts_hunarlink_and_cloudinary_images() -> None:
    assert _listing_input("assets/products/pashmina_01.jpg").image_url == "assets/products/pashmina_01.jpg"
    assert (
        _listing_input("https://res.cloudinary.com/demo-cloud/image/upload/example.jpg").image_url
        == "https://res.cloudinary.com/demo-cloud/image/upload/example.jpg"
    )


@pytest.mark.parametrize(
    "image_url",
    [
        "data:image/jpeg;base64,AAAA",
        "javascript:alert(1)",
        "https://example.com/image.jpg",
        "assets/../private/file.jpg",
    ],
)
def test_seller_listing_rejects_untrusted_image_urls(image_url: str) -> None:
    with pytest.raises(ValidationError):
        _listing_input(image_url)
