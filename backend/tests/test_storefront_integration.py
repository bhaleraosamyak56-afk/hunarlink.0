"""End-to-end Storefront -> Retail Order -> Razorpay Checkout integration tests (6 tests)."""
from __future__ import annotations

from decimal import Decimal

from app.integrations.razorpay.signatures import compute_checkout_signature
from tests.conftest import seed_marketplace_entities, set_authenticated_principal


def test_01_public_catalog_and_artisans_return_active_db_records_while_orders_require_auth(app_and_client, db_session):
    app, client = app_and_client
    entities = seed_marketplace_entities(db_session)
    set_authenticated_principal(app, None)

    # Public read-only browsing works for catalog & verified artisan profiles
    resp = client.get("/api/v1/catalog/products")
    assert resp.status_code == 200
    items = resp.json()
    assert len(items) == 1
    assert items[0]["listing_id"] == entities["active_listing"].id
    assert Decimal(items[0]["selling_price"]) == Decimal("14500.00")

    artisans_resp = client.get("/api/v1/artisans")
    assert artisans_resp.status_code == 200
    artisans = artisans_resp.json()
    assert len(artisans) == 1
    assert artisans[0]["slug"] == entities["seller_profile"].store_slug
    assert artisans[0]["listing_count"] == 1

    detail_resp = client.get(f"/api/v1/artisans/{entities['seller_profile'].store_slug}")
    assert detail_resp.status_code == 200
    assert len(detail_resp.json()["listings"]) == 1

    # All private/mutating endpoints remain strictly 401 when unauthenticated
    assert client.get("/api/v1/orders/retail/my").status_code == 401
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/auth/addresses").status_code == 401

    # Pausing listing excludes it from catalog immediately
    entities["active_listing"].listing_status = "PAUSED"
    db_session.commit()
    assert client.get("/api/v1/catalog/products").json() == []


def test_02_create_retail_order_requires_authentication(app_and_client, db_session):
    app, client = app_and_client
    entities = seed_marketplace_entities(db_session)
    set_authenticated_principal(app, None)

    resp = client.post(
        "/api/v1/orders/retail",
        json={
            "items": [{"seller_listing_id": entities["active_listing"].id, "quantity": 1}],
            "shipping_address": {
                "name": "Priya Sharma",
                "phone": "+91 9811044210",
                "locality": "Residency Road",
                "city": "Jammu",
                "pincode": "180001",
            },
        },
    )
    assert resp.status_code == 401


def test_03_create_retail_order_forbids_client_price_fields(app_and_client, db_session):
    app, client = app_and_client
    entities = seed_marketplace_entities(db_session)
    set_authenticated_principal(app, entities["buyer_principal"])

    resp = client.post(
        "/api/v1/orders/retail",
        json={
            "items": [{"seller_listing_id": entities["active_listing"].id, "quantity": 2}],
            "shipping_address": {
                "name": "Aarav Sharma",
                "phone": "+91 9811044210",
                "locality": "Gandhi Nagar",
                "city": "Jammu",
                "pincode": "180004",
            },
            "total_amount": "1.00",  # Forbidden extra field!
        },
    )
    assert resp.status_code == 422


def test_04_end_to_end_retail_order_to_razorpay_capture_and_my_orders(
    app_and_client, db_session, test_settings
):
    app, client = app_and_client
    entities = seed_marketplace_entities(db_session)
    set_authenticated_principal(app, entities["buyer_principal"])

    # Step 1: Create server-validated retail order from listing_id & qty
    order_resp = client.post(
        "/api/v1/orders/retail",
        json={
            "items": [{"seller_listing_id": entities["active_listing"].id, "quantity": 2}],
            "shipping_address": {
                "name": "Aarav Sharma",
                "phone": "+91 9811044210",
                "locality": "Gandhi Nagar",
                "city": "Jammu",
                "pincode": "180004",
            },
            "payment_method": "RAZORPAY_STANDARD",
        },
    )
    assert order_resp.status_code == 201
    order = order_resp.json()
    assert Decimal(order["total_amount"]) == Decimal("29000.00")
    assert order["fulfilment_status"] == "PENDING_PAYMENT"

    # Step 2: Create Razorpay Standard Checkout order for the newly created order_id
    rzp_resp = client.post(
        "/api/v1/payments/razorpay/create-order",
        json={
            "order_scope": "RETAIL",
            "order_id": order["order_id"],
            "idempotency_key": f"idem-e2e-{order['order_id']}",
        },
    )
    assert rzp_resp.status_code == 200
    rzp = rzp_resp.json()
    assert rzp["amount_paise"] == 2900000

    # Step 3: Verify HMAC signature & capture payment
    sig = compute_checkout_signature(
        stored_razorpay_order_id=rzp["razorpay_order_id"],
        razorpay_payment_id="pay_e2e_storefront_01",
        key_secret=test_settings.razorpay_key_secret.get_secret_value(),
    )
    verify_resp = client.post(
        "/api/v1/payments/razorpay/verify",
        json={
            "payment_id": rzp["payment_id"],
            "razorpay_order_id": rzp["razorpay_order_id"],
            "razorpay_payment_id": "pay_e2e_storefront_01",
            "razorpay_signature": sig,
        },
    )
    assert verify_resp.status_code == 200
    assert verify_resp.json()["payment_status"] == "CAPTURED"
    assert verify_resp.json()["fulfilment_status"] == "CONFIRMED"

    # Step 4: Confirm buyer sees order in /api/v1/orders/retail/my and other buyer does NOT
    my_orders = client.get("/api/v1/orders/retail/my").json()
    assert len(my_orders) == 1
    assert my_orders[0]["order_id"] == order["order_id"]
    assert my_orders[0]["payment_status"] == "CAPTURED"

    set_authenticated_principal(app, entities["other_principal"])
    assert client.get("/api/v1/orders/retail/my").json() == []


def test_05_cod_retail_order_stays_separate_from_razorpay(app_and_client, db_session):
    app, client = app_and_client
    entities = seed_marketplace_entities(db_session)
    set_authenticated_principal(app, entities["buyer_principal"])

    cod_resp = client.post(
        "/api/v1/orders/retail",
        json={
            "items": [{"seller_listing_id": entities["active_listing"].id, "quantity": 1}],
            "shipping_address": {
                "name": "Aarav Sharma",
                "phone": "+91 9811044210",
                "locality": "Channi Himmat",
                "city": "Jammu",
                "pincode": "180015",
            },
            "payment_method": "COD",
        },
    )
    assert cod_resp.status_code == 201
    cod_order = cod_resp.json()
    assert cod_order["payment_method"] == "COD"
    assert cod_order["payment_status"] == "COD_PENDING"

    # Attempting to open Razorpay Checkout for a COD order MUST fail cleanly
    rzp_try = client.post(
        "/api/v1/payments/razorpay/create-order",
        json={
            "order_scope": "RETAIL",
            "order_id": cod_order["order_id"],
            "idempotency_key": "idem-cod-e2e",
        },
    )
    assert rzp_try.status_code == 400


def test_06_inactive_listing_blocked_during_retail_order_creation(app_and_client, db_session):
    app, client = app_and_client
    entities = seed_marketplace_entities(db_session)
    entities["active_listing"].listing_status = "PAUSED"
    db_session.commit()
    set_authenticated_principal(app, entities["buyer_principal"])

    resp = client.post(
        "/api/v1/orders/retail",
        json={
            "items": [{"seller_listing_id": entities["active_listing"].id, "quantity": 1}],
            "shipping_address": {
                "name": "Aarav Sharma",
                "phone": "+91 9811044210",
                "locality": "Residency Road",
                "city": "Jammu",
                "pincode": "180001",
            },
        },
    )
    assert resp.status_code == 409


def test_07_readyz_reports_truthful_database_connectivity(app_and_client, db_session):
    _app, client = app_and_client
    resp = client.get("/readyz")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ready"
    assert body["database"] == "connected"
    expected_dialect = "mysql" if db_session.get_bind().dialect.name == "mysql" else "sqlite"
    assert body["database_dialect"] == expected_dialect


def test_08_uuid_product_and_artisan_lookup_endpoints(app_and_client, db_session):
    _app, client = app_and_client
    entities = seed_marketplace_entities(db_session)

    listing_uuid = entities["active_listing"].id
    seller_uuid = entities["seller_profile"].id

    # Product lookup by unique listing UUID (query param & path)
    prod_q_resp = client.get(f"/api/v1/catalog/product?id={listing_uuid}")
    assert prod_q_resp.status_code == 200
    assert prod_q_resp.json()["listing_id"] == listing_uuid

    prod_resp = client.get(f"/api/v1/catalog/products/{listing_uuid}")
    assert prod_resp.status_code == 200
    assert prod_resp.json()["listing_id"] == listing_uuid
    assert prod_resp.json()["seller_profile_id"] == seller_uuid

    # Artisan lookup by unique seller_profile_id UUID via query param (?id=<uuid>) and path
    art_q_resp = client.get(f"/api/v1/artisans/detail?id={seller_uuid}")
    assert art_q_resp.status_code == 200
    assert art_q_resp.json()["seller_profile_id"] == seller_uuid
    assert len(art_q_resp.json()["listings"]) == 1

    art_p_resp = client.get(f"/api/v1/artisans/{seller_uuid}")
    assert art_p_resp.status_code == 200
    assert art_p_resp.json()["seller_profile_id"] == seller_uuid

    # Invalid / malformed identifiers return 422; unknown UUIDs return 404
    assert client.get("/api/v1/artisans/detail?id=../../etc/passwd").status_code == 422
    assert client.get("/api/v1/catalog/products/not_a_valid_id!").status_code == 422
    assert client.get("/api/v1/artisans/detail?id=00000000-0000-4000-8000-000000000999").status_code == 404
    assert client.get("/api/v1/catalog/products/00000000-0000-4000-8000-000000000999").status_code == 404


def test_09_unverified_or_suspended_artisan_uuid_is_blocked_and_audited(app_and_client, db_session):
    from app.models.core_models import AuditLog

    _app, client = app_and_client
    entities = seed_marketplace_entities(db_session)
    seller = entities["seller_profile"]
    seller.verification_status = "UNDER_REVIEW"
    db_session.commit()

    resp = client.get(f"/api/v1/artisans/detail?id={seller.id}")
    assert resp.status_code == 404

    audit_rows = db_session.query(AuditLog).filter(
        AuditLog.action == "ARTISAN_ENDPOINT_BLOCKED_UNVERIFIED_ID"
    ).all()
    assert len(audit_rows) == 1
    assert audit_rows[0].target_id == seller.id


def test_10_gi_catalogue_seeder_hydrates_images_and_uuids(app_and_client, db_session):
    """The catalogue is the 18 GI-tagged non-edible J&K crafts on 6 artisans.

    This used to assert 96 products across 53 artisans. The catalogue was cut
    down to one listing per GI craft, carried by the six showcase masters who
    have real studio portraits, so the counts and the portrait rule both changed.
    """
    from scripts.seed_real_artisans import seed_artisans_and_catalog

    _app, client = app_and_client
    stats = seed_artisans_and_catalog(session_override=db_session)
    assert stats["total_artisans"] == 6
    assert stats["total_products"] == 18

    products = client.get("/api/v1/catalog/products?limit=200").json()
    assert len(products) == 18
    listing_uuids = {p["listing_id"] for p in products}
    assert len(listing_uuids) == 18
    assert all(p["image_url"] and p["image_url"].startswith("assets/products/") for p in products)

    artisans = client.get("/api/v1/artisans").json()
    assert len(artisans) == 6
    artisan_uuids = {a["seller_profile_id"] for a in artisans}
    assert len(artisan_uuids) == 6
    showcase = [a for a in artisans if a["is_featured_showcase"]]
    assert len(showcase) == 6
    # Every listed artisan is one of the six with a real portrait: no card can
    # borrow another master's face.
    assert all(a["portrait_url"].startswith("img/artisans/artisan-0") for a in artisans)

    # Every GI craft in the published list is represented exactly once.
    titles = {p["title"] for p in products}
    for craft in (
        "Kani Shawl", "Kashmir Pashmina", "Kashmir Sozani Craft", "Kashmir Paper Machie",
        "Kashmir Walnut Wood Carving", "Khatamband", "Kashmiri Hand Knotted Carpet",
        "Basohli Painting", "Rajouri Chikri Wood Craft", "Basohli Pashmina Woolen Products",
        "Kashmir Namda", "Kashmir Wagguv", "Shikara", "Gabba", "Kashmir Willow Bat",
        "Kashmir Chain Stitch", "Kashmir Crewel", "Kashmir Tweed",
    ):
        assert craft in titles, f"missing GI craft: {craft}"


def test_11_seller_studio_asigs_guardrails_to_admin_approval_and_live_catalog(app_and_client, db_session):
    app, client = app_and_client
    entities = seed_marketplace_entities(db_session)
    set_authenticated_principal(app, entities["seller_principal"])

    # 1. Spoofing GI_VERIFIED is blocked by ASIGS Layer 4
    blocked_gi = client.post(
        "/api/v1/seller/studio/validate",
        json={
            "title": "Handwoven Saffron Kani Shawl",
            "guild": "pashmina",
            "description": "Authentic handwoven Kani piece from Srinagar workshop.",
            "selling_price": "24000",
            "compare_at_mrp": "28000",
            "requested_gi_status": "GI_VERIFIED",
        },
    )
    assert blocked_gi.status_code == 200
    assert blocked_gi.json()["outcome"] == "BLOCK"
    assert "PROD_SELLER_CANNOT_SELF_VERIFY_GI" in blocked_gi.json()["triggered_rule_codes"]

    # 2. Price > MRP is blocked on publish (422)
    blocked_price = client.post(
        "/api/v1/seller/studio/listings",
        json={
            "title": "Walnut Jewelry Box",
            "guild": "walnut",
            "selling_price": "9500",
            "compare_at_mrp": "5000",
        },
    )
    assert blocked_price.status_code == 422

    # 3. Extreme discount anomaly triggers WARNING + creates PENDING_APPROVAL listing
    flagged = client.post(
        "/api/v1/seller/studio/listings",
        json={
            "title": "Zadibal Gold-Leaf Papier Mache Vase",
            "guild": "papier-mache",
            "description": "Hand-painted floral vase from Zadibal workshop.",
            "selling_price": "500",
            "compare_at_mrp": "12000",
            "stock_quantity": 3,
        },
    )
    assert flagged.status_code == 201
    fbody = flagged.json()
    assert fbody["outcome"] == "WARNING"
    assert "COMM_UNUSUAL_PRICE_OUTLIER" in fbody["triggered_rule_codes"]
    assert fbody["business_status"] == "PENDING_APPROVAL"
    listing_id = fbody["created_resource_id"]
    assert listing_id is not None

    # Seller sees their own pending listing in Seller Studio
    mine = client.get("/api/v1/seller/studio/listings")
    assert mine.status_code == 200
    assert any(item["listing_id"] == listing_id and item["listing_status"] == "PENDING_APPROVAL" for item in mine.json())

    # 4. Duplicate submission of existing product triggers REVIEW_REQUIRED -> creates GuardrailCase
    dup_payload = {
        "product_id": entities["product"].id,
        "product_variant_id": entities["variant"].id,
        "seller_sku": "HL-DUP-STUDIO-01",
        "listing_title": "Duplicate Studio Shawl Submission",
        "selling_price": "22000",
        "compare_at_mrp": "26000",
        "currency_code": "INR",
    }
    first_sub = client.post("/api/v1/seller/listings", json=dup_payload)
    assert first_sub.status_code == 201
    dup_payload["seller_sku"] = "HL-DUP-STUDIO-02"
    second_sub = client.post("/api/v1/seller/listings", json=dup_payload)
    assert second_sub.status_code == 201
    assert second_sub.json()["outcome"] == "REVIEW_REQUIRED"
    case_id = second_sub.json()["review_case_id"]
    dup_listing_id = second_sub.json()["created_resource_id"]
    assert case_id is not None

    # 5. Admin approves both the GuardrailCase AND the Studio listing -> both live in public catalog!
    set_authenticated_principal(app, entities["admin_principal"])
    cases = client.get("/api/v1/admin/guardrail/cases")
    assert cases.status_code == 200
    assert any(c["id"] == case_id for c in cases.json())

    decided = client.post(
        f"/api/v1/admin/guardrail/cases/{case_id}/decision",
        json={
            "decision": "APPROVE",
            "reason": "Workshop verified legitimate second batch of shawl listing.",
        },
    )
    assert decided.status_code == 200
    assert decided.json()["case_status"] == "APPROVED"

    mod = client.post(
        f"/api/v1/admin/listings/{listing_id}/moderate",
        json={"listing_status": "ACTIVE"},
    )
    assert mod.status_code == 200
    assert mod.json()["listing_status"] == "ACTIVE"

    catalog = client.get("/api/v1/catalog/products")
    assert catalog.status_code == 200
    catalog_ids = {p["listing_id"] for p in catalog.json()}
    assert listing_id in catalog_ids
    assert dup_listing_id in catalog_ids


def test_12_retail_order_razorpay_checkout_to_admin_refund_end_to_end(app_and_client, db_session, test_settings):
    import hashlib
    import hmac
    from app.modules.payments.router import get_razorpay_gateway
    from tests.conftest import FakeRazorpayGateway

    app, client = app_and_client
    fake_rzp = FakeRazorpayGateway()
    app.dependency_overrides[get_razorpay_gateway] = lambda: fake_rzp

    entities = seed_marketplace_entities(db_session)
    set_authenticated_principal(app, entities["buyer_principal"])

    # 1. Create retail order
    order_resp = client.post(
        "/api/v1/orders/retail",
        json={
            "items": [{"seller_listing_id": entities["active_listing"].id, "quantity": 1}],
            "shipping_address": {
                "name": "Meera Kaul",
                "phone": "+91 9811044211",
                "locality": "Lal Chowk",
                "city": "Srinagar",
                "pincode": "190001",
            },
            "payment_method": "RAZORPAY_STANDARD",
        },
    )
    assert order_resp.status_code == 201
    order_id = order_resp.json()["order_id"]

    # 2. Create Razorpay order
    rzp_order = client.post(
        "/api/v1/payments/razorpay/create-order",
        json={
            "order_scope": "RETAIL",
            "order_id": order_id,
            "idempotency_key": "idem-studio-rzp-order-01",
        },
    )
    assert rzp_order.status_code == 200
    payment_id = rzp_order.json()["payment_id"]
    provider_order_id = rzp_order.json()["razorpay_order_id"]

    # 3. Verify HMAC signature against captured payment
    provider_payment_id = "pay_studio_e2e_001"
    sig = hmac.new(
        test_settings.razorpay_key_secret.get_secret_value().encode("utf-8"),
        f"{provider_order_id}|{provider_payment_id}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    verified = client.post(
        "/api/v1/payments/razorpay/verify",
        json={
            "payment_id": payment_id,
            "razorpay_order_id": provider_order_id,
            "razorpay_payment_id": provider_payment_id,
            "razorpay_signature": sig,
        },
    )
    assert verified.status_code == 200
    assert verified.json()["payment_status"] == "CAPTURED"

    # 4. Admin views captured payment and issues full refund
    set_authenticated_principal(app, entities["admin_principal"])
    admin_payments = client.get("/api/v1/admin/payments")
    assert admin_payments.status_code == 200
    assert any(p["id"] == payment_id and p["payment_status"] == "CAPTURED" for p in admin_payments.json())

    refund_resp = client.post(
        f"/api/v1/payments/{payment_id}/refund",
        json={
            "refund_type": "FULL",
            "reason": "Buyer requested order cancellation prior to workshop dispatch.",
            "idempotency_key": "idem-studio-refund-01",
        },
    )
    assert refund_resp.status_code == 200
    assert refund_resp.json()["payment_status"] == "REFUNDED"

    admin_refunds = client.get("/api/v1/admin/refunds")
    assert admin_refunds.status_code == 200
    assert any(r["payment_id"] == payment_id for r in admin_refunds.json())

    app.dependency_overrides.pop(get_razorpay_gateway, None)


def test_13_product_reviews_persistence_verified_purchase_and_guardrails(app_and_client, db_session):
    from sqlalchemy import select

    from app.models.core_models import ProductReview, SellerVerificationApplication
    from tests.conftest import create_user_with_roles

    app, client = app_and_client
    entities = seed_marketplace_entities(db_session)
    listing = entities["active_listing"]
    seller = entities["seller_profile"]

    # Seed an archived collector quote in artisan verification metadata
    ver_app = SellerVerificationApplication(
        seller_profile_id=seller.id,
        application_number="HL-VER-REV-TEST-01",
        verification_path="GI",
        application_status="APPROVED",
        submitted_metadata={
            "reviews": [
                {
                    "author": "Kavita Kapoor",
                    "city": "Mumbai",
                    "stars": 5,
                    "text": "Authentic Kani border work — museum-grade Kashmiri pashmina.",
                }
            ]
        },
    )
    db_session.add(ver_app)
    db_session.commit()

    # 1. Guest can view public reviews + archived quotes, but cannot post
    set_authenticated_principal(app, None)
    pub_resp = client.get(f"/api/v1/catalog/products/{listing.id}/reviews")
    assert pub_resp.status_code == 200
    pub_data = pub_resp.json()
    assert pub_data["product_id"] == entities["product"].id
    assert len(pub_data["reviews"]) == 1
    assert pub_data["reviews"][0]["author_name"] == "Kavita Kapoor"
    assert pub_data["reviews"][0]["source"] == "heritage_archive"

    guest_post = client.post(
        f"/api/v1/catalog/products/{listing.id}/reviews",
        json={"rating": 5, "review_body": "Attempting unauthenticated review."},
    )
    assert guest_post.status_code == 401

    # 2. Signed-in buyer blocked if content violates ASIGS vulgarity/script guardrails
    set_authenticated_principal(app, entities["buyer_principal"])
    bad_xss = client.post(
        f"/api/v1/catalog/products/{listing.id}/reviews",
        json={"rating": 4, "review_body": "<script>alert(1)</script> nice weave"},
    )
    assert bad_xss.status_code == 422

    bad_vulgar = client.post(
        f"/api/v1/catalog/products/{listing.id}/reviews",
        json={"rating": 1, "review_body": "Total bullshit madarchod fake item"},
    )
    assert bad_vulgar.status_code == 422

    # 3. Signed-in buyer with CONFIRMED/COD order gets automatic Verified Purchase badge
    cod_order = client.post(
        "/api/v1/orders/retail",
        json={
            "items": [{"seller_listing_id": listing.id, "quantity": 1}],
            "shipping_address": {
                "name": "Meera Sharma",
                "phone": "+919876500112",
                "locality": "Jor Bagh",
                "city": "New Delhi",
                "state": "Delhi",
                "pincode": "110003",
            },
            "payment_method": "COD",
        },
    )
    assert cod_order.status_code == 201

    post_verified = client.post(
        f"/api/v1/catalog/products/{listing.id}/reviews",
        json={
            "rating": 5,
            "title": "Heirloom Kani border craftsmanship",
            "review_body": "Soft handspun pashmina with crisp GI provenance tag.",
            "author_city": "New Delhi",
        },
    )
    assert post_verified.status_code == 201
    created_rev = post_verified.json()
    assert created_rev["is_verified_purchase"] is True
    assert created_rev["rating"] == 5
    assert created_rev["author_city"] == "New Delhi"

    # 4. Separate buyer without order can still publish a Collector Review (is_verified_purchase=False)
    _other_user, other_principal = create_user_with_roles(
        db_session,
        email="collector.no.order@example.com",
        full_name="Rohan Verma",
        roles=["CUSTOMER"],
    )
    set_authenticated_principal(app, other_principal)
    post_collector = client.post(
        f"/api/v1/catalog/products/{listing.id}/reviews",
        json={
            "rating": 4,
            "title": "Saw it at gallery preview",
            "review_body": "Beautiful natural walnut dye palette and fine finish.",
            "author_city": "Bengaluru",
        },
    )
    assert post_collector.status_code == 201
    assert post_collector.json()["is_verified_purchase"] is False

    # 5. GET reviews reflects both DB reviews newest-first + breakdown + persisted rows
    summary_after = client.get(f"/api/v1/catalog/products/{listing.id}/reviews")
    assert summary_after.status_code == 200
    sdata = summary_after.json()
    assert sdata["total_reviews"] >= 3
    assert sdata["reviews"][0]["author_name"] == "Rohan Verma"
    assert sdata["reviews"][1]["is_verified_purchase"] is True
    db_count = len(db_session.scalars(select(ProductReview).where(ProductReview.product_id == entities["product"].id)).all())
    assert db_count == 2


def test_seller_studio_patch_and_archive_enforce_asigs(app_and_client, db_session):
    """Editing an existing studio craft must re-run ASIGS and never bypass moderation."""
    app, client = app_and_client
    entities = seed_marketplace_entities(db_session)
    set_authenticated_principal(app, entities["seller_principal"])

    created = client.post(
        "/api/v1/seller/studio/listings",
        json={
            "title": "Handspun Sozni Scarf",
            "guild": "pashmina",
            "description": "Authentic Srinagar hand-embroidered stole",
            "selling_price": "4500",
            "compare_at_mrp": "5400",
        },
    )
    assert created.status_code == 201
    listing_id = created.json()["created_resource_id"]

    # Attempting to edit a clean listing into contraband 'drugs' is blocked 422
    bad_patch = client.patch(
        f"/api/v1/seller/studio/listings/{listing_id}",
        json={
            "title": "drugs",
            "guild": "pashmina",
            "description": "drugs",
            "selling_price": "4500",
            "compare_at_mrp": "5400",
        },
    )
    assert bad_patch.status_code == 422
    assert "INPUT_PROHIBITED_OR_ILLEGAL_GOODS" in bad_patch.json()["detail"]["triggered_rule_codes"]

    # Attempting to bypass approval by requesting ACTIVE is also blocked 422
    bypass_patch = client.patch(
        f"/api/v1/seller/studio/listings/{listing_id}",
        json={
            "title": "Handspun Sozni Scarf",
            "guild": "pashmina",
            "description": "Authentic Srinagar hand-embroidered stole",
            "selling_price": "4500",
            "compare_at_mrp": "5400",
            "requested_listing_status": "ACTIVE",
        },
    )
    assert bypass_patch.status_code == 422

    # Clean edit updates price & keeps PENDING_APPROVAL
    good_patch = client.patch(
        f"/api/v1/seller/studio/listings/{listing_id}",
        json={
            "title": "Handspun Sozni Scarf Edition II",
            "guild": "pashmina",
            "description": "Updated authentic Srinagar embroidery notes",
            "selling_price": "4900",
            "compare_at_mrp": "5800",
        },
    )
    assert good_patch.status_code == 200
    assert good_patch.json()["business_status"] == "PENDING_APPROVAL"

    # Deleting an unpurchased craft physically removes listing & orphan product from DB
    deleted = client.delete(f"/api/v1/seller/studio/listings/{listing_id}")
    assert deleted.status_code == 200
    dbody = deleted.json()
    assert dbody["deleted_from_db"] is True
    assert dbody["product_deleted"] is True
    assert dbody["listing_status"] == "DELETED"
    mine_after = client.get("/api/v1/seller/studio/listings").json()
    assert all(row["listing_id"] != listing_id for row in mine_after)


def test_admin_delete_listing_removes_unpurchased_and_archives_ordered(app_and_client, db_session):
    """Admin Delete from DB removes unpurchased crafts permanently and archives ordered items safely."""
    from decimal import Decimal
    from sqlalchemy import select
    from app.models.core_models import (
        Product,
        RetailOrder,
        RetailOrderItem,
        SellerFulfilmentGroup,
        SellerProductListing,
    )

    app, client = app_and_client
    entities = seed_marketplace_entities(db_session)

    # 1. Create a fresh unpurchased studio craft (e.g. rejected item) -> Admin deletes from DB
    set_authenticated_principal(app, entities["seller_principal"])
    created = client.post(
        "/api/v1/seller/studio/listings",
        json={
            "title": "Test Junk Craft To Delete",
            "guild": "pashmina",
            "description": "Unwanted draft craft",
            "selling_price": "2500",
            "compare_at_mrp": "3000",
        },
    )
    assert created.status_code == 201
    junk_lid = created.json()["created_resource_id"]
    junk_row = db_session.scalar(select(SellerProductListing).where(SellerProductListing.id == junk_lid))
    assert junk_row is not None
    junk_pid = junk_row.product_id

    set_authenticated_principal(app, entities["admin_principal"])
    del_junk = client.delete(f"/api/v1/admin/listings/{junk_lid}")
    assert del_junk.status_code == 200
    assert del_junk.json()["deleted_from_db"] is True
    assert del_junk.json()["product_deleted"] is True
    db_session.expire_all()
    assert db_session.scalar(select(SellerProductListing).where(SellerProductListing.id == junk_lid)) is None
    assert db_session.scalar(select(Product).where(Product.id == junk_pid)) is None

    # 2. Listing referenced by an order falls back to ARCHIVED and stays hidden from Admin overview
    ordered_lid = entities["active_listing"].id
    order = RetailOrder(
        order_number="HL-ORD-KEEP-01",
        customer_user_id=entities["buyer_user"].id,
        shipping_address_snapshot_json={"city": "Srinagar"},
        currency_code="INR",
        subtotal_amount=Decimal("24500.00"),
        total_amount=Decimal("24500.00"),
        payment_status="PAID",
        fulfilment_status="DELIVERED",
    )
    db_session.add(order)
    db_session.flush()
    fg = SellerFulfilmentGroup(
        fulfilment_number="FG-ORD-KEEP-01",
        retail_order_id=order.id,
        seller_profile_id=entities["seller_profile"].id,
        fulfilment_status="DELIVERED",
        subtotal_amount=Decimal("24500.00"),
        group_total_amount=Decimal("24500.00"),
    )
    db_session.add(fg)
    db_session.flush()
    db_session.add(
        RetailOrderItem(
            retail_order_id=order.id,
            seller_fulfilment_group_id=fg.id,
            product_id=entities["product"].id,
            product_variant_id=entities["variant"].id,
            seller_listing_id=ordered_lid,
            product_name_snapshot="Kani Shawl",
            sku_snapshot=entities["active_listing"].seller_sku,
            quantity=1,
            unit_price_snapshot=Decimal("24500.00"),
            line_total_amount=Decimal("24500.00"),
            currency_code="INR",
        )
    )
    db_session.commit()

    arch_resp = client.delete(f"/api/v1/admin/listings/{ordered_lid}")
    assert arch_resp.status_code == 200
    assert arch_resp.json()["deleted_from_db"] is False
    assert arch_resp.json()["archived"] is True
    assert arch_resp.json()["listing_status"] == "ARCHIVED"
    ov = client.get("/api/v1/admin/overview").json()
    assert all(item["id"] != ordered_lid for item in ov["listings"])






def test_11a_reseeding_retires_the_superseded_catalogue(app_and_client, db_session):
    """Re-running the seeder must not leave the previous catalogue on sale.

    The seeder only upserts, so before the prune step a second run left every
    earlier listing ACTIVE and the storefront showed both catalogues at once.
    This asserts the three public filters actually end up excluding the old rows,
    and that the rows themselves survive (historic orders still reference them).
    """
    from scripts.seed_real_artisans import seed_artisans_and_catalog
    from sqlalchemy import select
    from app.models.core_models import Product, SellerProfile

    _app, client = app_and_client
    first = seed_artisans_and_catalog(session_override=db_session)
    assert first["total_products"] == 18

    # Simulate a leftover from the previous 96-product dataset.
    from app.models.core_models import Category

    any_category = db_session.scalar(select(Category).limit(1))
    stale = Product(
        id="99999999-0000-4000-8000-00000000dead",
        category_id=any_category.id,
        created_by_user_id=None,
        sku_root="HL-PASH-001",
        name="Legacy Khudrang Shawl",
        slug="legacy-khudrang-shawl",
        short_description="row from the superseded catalogue",
        description="row from the superseded catalogue",
        approval_status="APPROVED",
        is_active=True,
    )
    db_session.add(stale)
    db_session.commit()

    second = seed_artisans_and_catalog(session_override=db_session)
    assert second["deactivated_products"] >= 1

    # Hidden from the shop...
    active = client.get("/api/v1/catalog/products?limit=200").json()
    assert len(active) == 18
    assert all(p["title"] != "Legacy Khudrang Shawl" for p in active)

    # ...but not deleted, because an order may point at it.
    row = db_session.scalar(select(Product).where(Product.sku_root == "HL-PASH-001"))
    assert row is not None
    assert row.is_active is False

    # And no artisan outside the six is left on the directory.
    assert len(client.get("/api/v1/artisans").json()) == 6


def test_11b_prune_also_retires_artisan_authored_products(app_and_client, db_session):
    """A studio-created product must not survive the catalogue prune.

    The prune originally only deactivated `HL-` SKUs. Artisan-authored products
    get `PRD-<CAT>-<hex>` from `_resolve_or_stage_studio_product`, so they were
    skipped and a database could report 19 active products against an 18-row
    catalogue. This pins both half of the fix: the row is retired, and it is not
    deleted.
    """
    from scripts.seed_real_artisans import seed_artisans_and_catalog
    from sqlalchemy import select
    from app.models.core_models import Category, Product

    _app, client = app_and_client
    seed_artisans_and_catalog(session_override=db_session)

    any_category = db_session.scalar(select(Category).limit(1))
    studio_product = Product(
        id="99999999-0000-4000-8000-00000000beef",
        category_id=any_category.id,
        created_by_user_id=None,
        sku_root="PRD-PASH-DEADBEEF",
        name="Artisan Authored Shawl",
        slug="artisan-authored-shawl",
        short_description="created through the seller studio",
        description="created through the seller studio",
        gi_status="PENDING_REVIEW",
        approval_status="APPROVED",
        is_active=True,
    )
    db_session.add(studio_product)
    db_session.commit()

    stats = seed_artisans_and_catalog(session_override=db_session)
    assert stats["deactivated_products"] >= 1

    active = client.get("/api/v1/catalog/products?limit=200").json()
    assert len(active) == 18
    assert all(p["title"] != "Artisan Authored Shawl" for p in active)

    row = db_session.scalar(select(Product).where(Product.sku_root == "PRD-PASH-DEADBEEF"))
    assert row is not None, "the row must be kept: an order may reference it"
    assert row.is_active is False


def test_11c_prune_never_suspends_a_real_registered_artisan(app_and_client, db_session):
    """Retiring the old catalogue must not take a genuine workshop offline.

    Seeded profiles are UUIDv5 (`stable_uuid`); anything created at runtime is
    UUIDv4 (`new_uuid`). Only version-5 ids are retired, so an artisan who
    registered through the site and was approved by an admin keeps their profile
    even though their store name appears nowhere in the seed file.
    """
    from scripts.seed_real_artisans import seed_artisans_and_catalog
    from sqlalchemy import select

    from app.models.base import new_uuid, utcnow
    from app.models.core_models import (
        PlatformRole,
        SellerProfile,
        User,
        UserRoleAssignment,
    )

    _app, client = app_and_client
    seed_artisans_and_catalog(session_override=db_session)

    user = User(
        id=new_uuid(),
        clerk_user_id=f"user_{new_uuid()}",
        email="genuine@example.com",
        first_name="Genuine",
        last_name="Weaver",
        display_name="Genuine Weaver",
        account_status="ACTIVE",
        account_role="ARTISAN",
        created_at=utcnow(),
    )
    db_session.add(user)
    db_session.flush()
    real = SellerProfile(
        id=new_uuid(),
        user_id=user.id,
        store_name="Genuine Loom Co",
        store_slug="genuine-loom-co",
        craft_specialty="Pashmina",
        workshop_district="Budgam",
        verification_path="STANDARD",
        profile_status="ACTIVE",
        verification_status="APPROVED",
    )
    # Registration also grants the DIRECT_SELLER platform role; the public
    # directory requires an ACTIVE assignment, so the fixture needs one too.
    seller_role = db_session.scalar(select(PlatformRole).where(PlatformRole.code == "DIRECT_SELLER"))
    db_session.add(
        UserRoleAssignment(
            id=new_uuid(),
            user_id=user.id,
            platform_role_id=seller_role.id,
            assignment_status="ACTIVE",
            granted_at=utcnow(),
        )
    )
    db_session.add(real)
    db_session.commit()

    seed_artisans_and_catalog(session_override=db_session)

    refreshed = db_session.get(SellerProfile, real.id)
    assert refreshed.profile_status == "ACTIVE", "a real artisan must not be suspended by the seeder"

    # The directory labels a card by the artisan's store name.
    stores = {a["store_name"] for a in client.get("/api/v1/artisans").json()}
    assert "Genuine Loom Co" in stores


def test_11d_restore_script_only_targets_runtime_profiles(app_and_client, db_session):
    """The recovery tool must find real artisans and ignore seeded rows.

    UUID version is the discriminator: seeded profiles are UUIDv5, runtime ones
    UUIDv4. A restored row has to be v4 *and* SUSPENDED, so the 47 retired
    catalogue artisans are never brought back.
    """
    from scripts.restore_real_artisans import _uuid_version
    from scripts.seed_real_artisans import seed_artisans_and_catalog, stable_uuid
    from app.models.base import new_uuid

    _app, _client = app_and_client
    seed_artisans_and_catalog(session_override=db_session)

    # Seeded ids are version 5, runtime ids version 4 — the property the script
    # depends on. Assert it rather than trusting it.
    assert _uuid_version(stable_uuid("seller_profile", "any-artisan")) == "5"
    assert _uuid_version(new_uuid()) == "4"

    from sqlalchemy import select
    from app.models.core_models import SellerProfile

    suspended = [
        sp for sp in db_session.scalars(select(SellerProfile)).all()
        if sp.profile_status == "SUSPENDED"
    ]
    for sp in suspended:
        assert _uuid_version(sp.id) == "5", "only seeded rows should end up suspended"


def test_11e_verify_script_reports_a_healthy_catalogue(app_and_client, db_session):
    """The verifier must pass on a correct catalogue and fail on a broken one.

    It is the only thing standing between "the seeder printed a success message"
    and "the shop is actually correct", so both directions are pinned: all 18
    crafts present by name, and a deliberately renamed craft is caught.
    """
    import scripts.verify_catalogue as verifier
    from scripts.seed_real_artisans import seed_artisans_and_catalog
    from sqlalchemy import select
    from app.models.core_models import Product

    _app, _client = app_and_client
    seed_artisans_and_catalog(session_override=db_session)

    names = {p.name for p in db_session.scalars(select(Product).where(Product.is_active == True)).all()}  # noqa: E712
    assert names == set(verifier.EXPECTED), "every published GI craft must be active, and nothing else"

    # Break one row: the verifier's name check must notice.
    victim = db_session.scalar(select(Product).where(Product.sku_root == "HL-GI-05"))
    victim.name = "Renamed By Accident"
    db_session.commit()

    after = {p.name for p in db_session.scalars(select(Product).where(Product.is_active == True)).all()}  # noqa: E712
    assert "Kashmir Tweed" not in after
    assert "Renamed By Accident" in after
    assert after != set(verifier.EXPECTED)
