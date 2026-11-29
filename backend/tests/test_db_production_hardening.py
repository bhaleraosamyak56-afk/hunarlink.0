"""Production DB handling tests: reservation lifecycle, pool config, rollback, N+1 prevention."""
from __future__ import annotations

import hashlib
import hmac
import json
import uuid
from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import event, select

from app.core import database as db_core
from app.core.config import Settings
from app.integrations.razorpay.signatures import compute_checkout_signature
from app.models.base import new_uuid, utcnow
from app.models.core_models import (
    Category,
    InventoryTransaction,
    Product,
    ProductVariant,
    SellerProductListing,
    SellerProfile,
    StockReservation,
    WarehouseStock,
)
from scripts.retention_purge import run_retention_purge
from tests.conftest import (
    create_user_with_roles,
    seed_marketplace_entities,
    set_authenticated_principal,
)


def test_01_expired_stock_reservation_reclaimed_automatically_on_checkout(
    app_and_client, db_session
):
    app, client = app_and_client
    entities = seed_marketplace_entities(db_session)
    stock = entities["stock"]  # available=10.000
    listing = entities["active_listing"]
    listing.max_order_qty = 10
    db_session.commit()

    set_authenticated_principal(app, entities["buyer_principal"])
    shipping = {
        "name": "Aarav Buyer",
        "phone": "+91 9811044210",
        "locality": "Residency Road",
        "city": "Srinagar",
        "pincode": "190001",
    }

    # First checkout reserves 7 units -> available=3, reserved=7
    r1 = client.post(
        "/api/v1/orders/retail",
        json={
            "items": [{"seller_listing_id": listing.id, "quantity": 7}],
            "shipping_address": shipping,
            "payment_method": "RAZORPAY_STANDARD",
        },
    )
    assert r1.status_code == 201, r1.text
    order1_id = r1.json()["order_id"]

    res1 = db_session.scalar(
        select(StockReservation).where(StockReservation.retail_order_id == order1_id)
    )
    assert res1 is not None
    assert res1.reservation_scope == "RETAIL_ORDER"
    assert res1.reservation_status == "ACTIVE"

    db_session.refresh(stock)
    assert stock.available_quantity == Decimal("3.000")
    assert stock.reserved_quantity == Decimal("7.000")

    # While active, requesting 6 units must fail with 409
    r_fail = client.post(
        "/api/v1/orders/retail",
        json={
            "items": [{"seller_listing_id": listing.id, "quantity": 6}],
            "shipping_address": shipping,
            "payment_method": "RAZORPAY_STANDARD",
        },
    )
    assert r_fail.status_code == 409

    # Expire the first reservation -> next checkout reclaims it automatically!
    res1.expires_at = utcnow() - timedelta(minutes=5)
    db_session.commit()

    r2 = client.post(
        "/api/v1/orders/retail",
        json={
            "items": [{"seller_listing_id": listing.id, "quantity": 6}],
            "shipping_address": shipping,
            "payment_method": "RAZORPAY_STANDARD",
        },
    )
    assert r2.status_code == 201, r2.text
    order2_id = r2.json()["order_id"]

    db_session.refresh(res1)
    assert res1.reservation_status == "EXPIRED"
    assert res1.resolved_at is not None

    res2 = db_session.scalar(
        select(StockReservation).where(StockReservation.retail_order_id == order2_id)
    )
    assert res2 is not None
    assert res2.reservation_status == "ACTIVE"

    db_session.refresh(stock)
    assert stock.available_quantity == Decimal("4.000")
    assert stock.reserved_quantity == Decimal("6.000")

    tx_types = list(
        db_session.scalars(
            select(InventoryTransaction.movement_type).where(
                InventoryTransaction.warehouse_stock_id == stock.id
            )
        ).all()
    )
    assert "RELEASE_RESERVATION" in tx_types


def test_02_payment_capture_consumes_and_failure_releases_stock_reservations(
    app_and_client, db_session, test_settings
):
    app, client = app_and_client
    entities = seed_marketplace_entities(db_session)
    stock = entities["stock"]  # available=10.000
    listing = entities["active_listing"]

    set_authenticated_principal(app, entities["buyer_principal"])
    shipping = {
        "name": "Aarav Buyer",
        "phone": "+91 9811044210",
        "locality": "Lal Chowk",
        "city": "Srinagar",
        "pincode": "190001",
    }

    # 1. Online checkout -> CAPTURED consumes reservation
    order_resp = client.post(
        "/api/v1/orders/retail",
        json={
            "items": [{"seller_listing_id": listing.id, "quantity": 3}],
            "shipping_address": shipping,
            "payment_method": "RAZORPAY_STANDARD",
        },
    )
    assert order_resp.status_code == 201, order_resp.text
    order1_id = order_resp.json()["order_id"]

    pay_create = client.post(
        "/api/v1/payments/razorpay/create-order",
        json={
            "order_scope": "RETAIL",
            "order_id": order1_id,
            "idempotency_key": f"idem-cap-{uuid.uuid4().hex}",
        },
    )
    assert pay_create.status_code == 200, pay_create.text
    pay_data = pay_create.json()

    rzp_pay_id = f"pay_cap_{uuid.uuid4().hex[:10]}"
    sig = compute_checkout_signature(
        stored_razorpay_order_id=pay_data["razorpay_order_id"],
        razorpay_payment_id=rzp_pay_id,
        key_secret=test_settings.razorpay_key_secret.get_secret_value(),
    )
    verify_resp = client.post(
        "/api/v1/payments/razorpay/verify",
        json={
            "payment_id": pay_data["payment_id"],
            "razorpay_order_id": pay_data["razorpay_order_id"],
            "razorpay_payment_id": rzp_pay_id,
            "razorpay_signature": sig,
        },
    )
    assert verify_resp.status_code == 200, verify_resp.text
    assert verify_resp.json()["payment_status"] == "CAPTURED"

    res1 = db_session.scalar(
        select(StockReservation).where(StockReservation.retail_order_id == order1_id)
    )
    assert res1.reservation_status == "CONSUMED"
    db_session.refresh(stock)
    assert stock.available_quantity == Decimal("7.000")
    assert stock.reserved_quantity == Decimal("0.000")

    # 2. Failed payment webhook releases ACTIVE reservation back to available_quantity
    order2_resp = client.post(
        "/api/v1/orders/retail",
        json={
            "items": [{"seller_listing_id": listing.id, "quantity": 2}],
            "shipping_address": shipping,
            "payment_method": "RAZORPAY_STANDARD",
        },
    )
    assert order2_resp.status_code == 201
    order2_id = order2_resp.json()["order_id"]

    pay2_create = client.post(
        "/api/v1/payments/razorpay/create-order",
        json={
            "order_scope": "RETAIL",
            "order_id": order2_id,
            "idempotency_key": f"idem-fail-{uuid.uuid4().hex}",
        },
    )
    assert pay2_create.status_code == 200
    rzp_order2 = pay2_create.json()["razorpay_order_id"]

    db_session.refresh(stock)
    assert stock.available_quantity == Decimal("5.000")
    assert stock.reserved_quantity == Decimal("2.000")

    hook_body = json.dumps(
        {
            "event": "payment.failed",
            "payload": {
                "payment": {
                    "entity": {
                        "id": f"pay_fail_{uuid.uuid4().hex[:8]}",
                        "order_id": rzp_order2,
                        "status": "failed",
                        "error_code": "BAD_REQUEST_ERROR",
                        "error_description": "Bank declined",
                    }
                }
            },
        }
    ).encode("utf-8")
    hook_sig = hmac.new(
        test_settings.razorpay_webhook_secret.get_secret_value().encode("utf-8"),
        hook_body,
        hashlib.sha256,
    ).hexdigest()
    hook_resp = client.post(
        "/api/v1/webhooks/razorpay",
        content=hook_body,
        headers={
            "X-Razorpay-Signature": hook_sig,
            "X-Razorpay-Event-Id": f"evt_fail_{uuid.uuid4().hex[:8]}",
            "Content-Type": "application/json",
        },
    )
    assert hook_resp.status_code == 200, hook_resp.text

    res2 = db_session.scalar(
        select(StockReservation).where(StockReservation.retail_order_id == order2_id)
    )
    assert res2.reservation_status == "RELEASED"
    db_session.refresh(stock)
    assert stock.available_quantity == Decimal("7.000")
    assert stock.reserved_quantity == Decimal("0.000")

    # 3. Confirmed COD order holds reserved stock and is protected from TTL expiration
    cod_resp = client.post(
        "/api/v1/orders/retail",
        json={
            "items": [{"seller_listing_id": listing.id, "quantity": 1}],
            "shipping_address": shipping,
            "payment_method": "COD",
        },
    )
    assert cod_resp.status_code == 201
    cod_res = db_session.scalar(
        select(StockReservation).where(StockReservation.retail_order_id == cod_resp.json()["order_id"])
    )
    assert cod_res.reservation_status == "ACTIVE"
    cod_res.expires_at = utcnow() - timedelta(minutes=1)
    db_session.commit()
    assert run_retention_purge(db_session, execute=True)["expired_reservations_released"] == 0
    db_session.refresh(cod_res)
    assert cod_res.reservation_status == "ACTIVE"


def test_03_retention_purge_releases_expired_reservations(app_and_client, db_session):
    app, client = app_and_client
    entities = seed_marketplace_entities(db_session)
    stock = entities["stock"]

    set_authenticated_principal(app, entities["buyer_principal"])
    resp = client.post(
        "/api/v1/orders/retail",
        json={
            "items": [{"seller_listing_id": entities["active_listing"].id, "quantity": 4}],
            "shipping_address": {
                "name": "Aarav Buyer",
                "phone": "+91 9811044210",
                "locality": "Lal Chowk",
                "city": "Srinagar",
                "pincode": "190001",
            },
            "payment_method": "RAZORPAY_STANDARD",
        },
    )
    assert resp.status_code == 201
    res = db_session.scalar(
        select(StockReservation).where(StockReservation.retail_order_id == resp.json()["order_id"])
    )
    res.expires_at = utcnow() - timedelta(minutes=2)
    db_session.commit()

    dry = run_retention_purge(db_session, execute=False)
    assert dry["expired_reservations_released"] == 1
    db_session.refresh(stock)
    assert stock.available_quantity == Decimal("6.000")

    real = run_retention_purge(db_session, execute=True)
    assert real["expired_reservations_released"] == 1
    db_session.refresh(stock)
    assert stock.available_quantity == Decimal("10.000")
    assert stock.reserved_quantity == Decimal("0.000")


def test_04_catalog_and_artisans_endpoints_avoid_n_plus_1_queries(app_and_client, db_session):
    app, client = app_and_client
    cat = Category(
        id=new_uuid(),
        code=f"CAT-{uuid.uuid4().hex[:5].upper()}",
        slug=f"cat-{uuid.uuid4().hex[:6]}",
        name="Kashmir Crafts",
        is_gi_eligible_category=True,
        is_active=True,
    )
    db_session.add(cat)
    db_session.flush()

    for idx in range(6):
        user, _ = create_user_with_roles(
            db_session,
            email=f"batch-artisan-{idx}-{uuid.uuid4().hex[:6]}@example.com",
            full_name=f"Batch Artisan {idx}",
            roles=["DIRECT_SELLER"],
        )
        sp = SellerProfile(
            id=new_uuid(),
            user_id=user.id,
            store_name=f"Batch Loom {idx}",
            store_slug=f"batch-loom-{idx}-{uuid.uuid4().hex[:6]}",
            craft_specialty="Pashmina",
            workshop_district="Srinagar",
            verification_path="GI",
            profile_status="ACTIVE",
            verification_status="APPROVED",
        )
        db_session.add(sp)
        db_session.flush()
        prod = Product(
            id=new_uuid(),
            category_id=cat.id,
            sku_root=f"BSKU-{idx}-{uuid.uuid4().hex[:5].upper()}",
            slug=f"bprod-{idx}-{uuid.uuid4().hex[:6]}",
            name=f"Batch Shawl {idx}",
            description="Handwoven craft",
            approval_status="APPROVED",
            gi_status="GI_VERIFIED",
            is_active=True,
        )
        db_session.add(prod)
        db_session.flush()
        var = ProductVariant(
            id=new_uuid(),
            product_id=prod.id,
            variant_sku=f"BVAR-{idx}-{uuid.uuid4().hex[:5].upper()}",
            variant_name="Default",
            base_mrp=Decimal("12000.00"),
            is_active=True,
        )
        db_session.add(var)
        db_session.flush()
        db_session.add(
            SellerProductListing(
                id=new_uuid(),
                seller_profile_id=sp.id,
                product_id=prod.id,
                product_variant_id=var.id,
                seller_sku=f"BSL-{idx}-{uuid.uuid4().hex[:5].upper()}",
                listing_title=f"Batch Shawl {idx}",
                selling_price=Decimal("9500.00"),
                compare_at_mrp=Decimal("12000.00"),
                currency_code="INR",
                min_order_qty=1,
                max_order_qty=5,
                listing_status="ACTIVE",
            )
        )
    db_session.commit()

    set_authenticated_principal(app, None)
    engine = db_session.get_bind()
    query_count = 0

    def _count_queries(_conn, _cursor, _statement, _parameters, _context, _executemany):
        nonlocal query_count
        query_count += 1

    event.listen(engine, "before_cursor_execute", _count_queries)
    try:
        query_count = 0
        cat_resp = client.get("/api/v1/catalog/products")
        assert cat_resp.status_code == 200
        assert len(cat_resp.json()) >= 6
        assert query_count <= 7, f"N+1 regression in /catalog/products: {query_count} queries"

        query_count = 0
        art_resp = client.get("/api/v1/artisans")
        assert art_resp.status_code == 200
        assert len(art_resp.json()) >= 6
        assert query_count <= 7, f"N+1 regression in /artisans: {query_count} queries"
    finally:
        event.remove(engine, "before_cursor_execute", _count_queries)


def test_05_mysql_pool_config_and_get_db_rollback_on_exception(monkeypatch):
    cfg = Settings(
        app_env="production",
        database_url="mysql+pymysql://u:p@127.0.0.1:3306/hunarlink?charset=utf8mb4",
        db_pool_size=12,
        db_max_overflow=24,
        db_pool_recycle_seconds=900,
        db_pool_timeout_seconds=15,
    )
    engine = db_core.create_db_engine(cfg)
    try:
        assert engine.pool.size() == 12
        assert engine.pool._max_overflow == 24
        assert engine.pool._recycle == 900
        assert engine.pool._timeout == 15
    finally:
        engine.dispose()

    class _FakeSession:
        def __init__(self):
            self.rolled_back = False
            self.closed = False

        def rollback(self):
            self.rolled_back = True

        def close(self):
            self.closed = True

    fake = _FakeSession()
    monkeypatch.setattr(db_core, "get_session_factory", lambda: lambda: fake)
    gen = db_core.get_db()
    yielded = next(gen)
    assert yielded is fake
    with pytest.raises(RuntimeError):
        gen.throw(RuntimeError("boom"))
    assert fake.rolled_back is True
    assert fake.closed is True
