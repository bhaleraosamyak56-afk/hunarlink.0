"""Comprehensive Phase 1 Buyer-Trust Tests:
  1. CraftProof Physical Unboxing Verification (serial + tamper-evident seal + HMAC QR + IDOR/AV guards)
  2. Artisan Payout Escrow Hold & Release (auto ON_HOLD on Razorpay capture, dispute block, admin release)
  3. Customer Returns & Dispute Lifecycle (REQUESTED -> APPROVED -> RECEIVED -> INSPECTED -> REFUND_INITIATED -> CLOSED)
  4. B2B / Corporate Gifting RFQs -> Dealer Quotes -> Accepted Quote Wholesale Order + Razorpay capture
  5. BI Analytics Summary & Retention Purge preservation of unboxing photo scans
"""
from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from app.integrations.razorpay.signatures import compute_checkout_signature
from app.models.base import new_uuid, utcnow
from app.models.core_models import Payout
from app.models.guardrail_models import FileSecurityScan
from app.modules.craftproof.qr import make_passport_serial, sign_passport_qr
from tests.conftest import (
    create_retail_order,
    seed_marketplace_entities,
    set_authenticated_principal,
)


def _capture_retail_order_via_razorpay(
    app, client, fake_razorpay, test_settings, *, buyer_principal, order_id
):
    set_authenticated_principal(app, buyer_principal)
    create_res = client.post(
        "/api/v1/payments/razorpay/create-order",
        json={
            "order_scope": "RETAIL",
            "order_id": order_id,
            "idempotency_key": f"idem-{new_uuid()}",
        },
    )
    assert create_res.status_code == 200, create_res.text
    created = create_res.json()

    rzp_pay_id = f"pay_{new_uuid().replace('-', '')[:16]}"
    sig = compute_checkout_signature(
        stored_razorpay_order_id=created["razorpay_order_id"],
        razorpay_payment_id=rzp_pay_id,
        key_secret=test_settings.razorpay_key_secret.get_secret_value(),
    )

    verify_res = client.post(
        "/api/v1/payments/razorpay/verify",
        json={
            "payment_id": created["payment_id"],
            "razorpay_order_id": created["razorpay_order_id"],
            "razorpay_payment_id": rzp_pay_id,
            "razorpay_signature": sig,
        },
    )
    assert verify_res.status_code == 200, verify_res.text
    return created["payment_id"]


def test_craftproof_unboxing_verification_and_tamper_escrow_hold(
    app_and_client, db_session, fake_razorpay, test_settings
):
    app, client = app_and_client
    env = seed_marketplace_entities(db_session)
    listing = env["active_listing"]

    # Create Craft Passport for listing
    set_authenticated_principal(app, env["seller_principal"])
    pp_res = client.post(
        f"/api/v1/seller/passports/for-listing/{listing.id}",
        json={"materials_summary": "100% Handspun Cashmere"},
    )
    assert pp_res.status_code == 201, pp_res.text
    passport_code = pp_res.json()["passport_code"]
    expected_serial = make_passport_serial(passport_code, listing.id)
    qr_sig = sign_passport_qr(
        passport_code=passport_code,
        serial_number=expected_serial,
        secret=test_settings,
    )

    # Create and pay retail order -> automatically creates ON_HOLD Payout
    order = create_retail_order(
        db_session,
        buyer_user_id=env["buyer_user"].id,
        seller_profile_id=env["seller_profile"].id,
        listing_id=listing.id,
        product_variant_id=env["variant"].id,
    )
    _capture_retail_order_via_razorpay(
        app,
        client,
        fake_razorpay,
        test_settings,
        buyer_principal=env["buyer_principal"],
        order_id=order.id,
    )

    # 1. Foreign buyer cannot attach unboxing check to someone else's order (IDOR guard)
    set_authenticated_principal(app, env["other_principal"])
    idor_res = client.post(
        f"/api/v1/passports/{passport_code}/unboxing-verify",
        json={
            "serial_number": expected_serial,
            "qr_sig": qr_sig,
            "seal_intact": True,
            "retail_order_id": order.id,
        },
    )
    assert idor_res.status_code == 403

    # 2. Infected photo scan is rejected
    infected_scan = FileSecurityScan(
        id=new_uuid(),
        uploader_user_id=env["buyer_user"].id,
        owner_scope="UNBOXING_PROOF",
        original_filename="tampered.jpg",
        claimed_content_type="image/jpeg",
        detected_mime_type="image/jpeg",
        file_size_bytes=1234,
        sha256_hash="a" * 64,
        scanner_engine="clamav",
        storage_key="private/tampered.jpg",
        scan_status="INFECTED",
    )
    db_session.add(infected_scan)
    db_session.commit()

    set_authenticated_principal(app, env["buyer_principal"])
    bad_photo_res = client.post(
        f"/api/v1/passports/{passport_code}/unboxing-verify",
        json={
            "serial_number": expected_serial,
            "seal_intact": True,
            "photo_scan_id": infected_scan.id,
        },
    )
    assert bad_photo_res.status_code == 400

    # 3. Clean authentic guest QR verification works without login
    set_authenticated_principal(app, None)
    auth_res = client.post(
        f"/api/v1/passports/{passport_code}/unboxing-verify",
        json={
            "serial_number": expected_serial,
            "qr_sig": qr_sig,
            "seal_intact": True,
            "buyer_notes": "Clean weave and matching hologram serial.",
        },
    )
    assert auth_res.status_code == 201, auth_res.text
    assert auth_res.json()["unboxing_status"] == "VERIFIED_AUTHENTIC"
    assert auth_res.json()["serial_matched"] is True
    assert auth_res.json()["qr_signature_valid"] is True

    # 4. Buyer reports broken seal on delivered order -> SEAL_TAMPERED + blocks payout release
    set_authenticated_principal(app, env["buyer_principal"])
    tamper_res = client.post(
        f"/api/v1/passports/{passport_code}/unboxing-verify",
        json={
            "serial_number": expected_serial,
            "qr_sig": qr_sig,
            "seal_intact": False,
            "retail_order_id": order.id,
            "buyer_notes": "Tamper seal arrived sliced open.",
        },
    )
    assert tamper_res.status_code == 201, tamper_res.text
    assert tamper_res.json()["unboxing_status"] == "SEAL_TAMPERED"
    assert tamper_res.json()["escrow_payout_held"] is True

    # 5. Serial mismatch check
    mismatch_res = client.post(
        f"/api/v1/passports/{passport_code}/unboxing-verify",
        json={"serial_number": "HL-TAG-FAKE000000", "seal_intact": True},
    )
    assert mismatch_res.status_code == 201
    assert mismatch_res.json()["unboxing_status"] == "SERIAL_MISMATCH"
    assert mismatch_res.json()["serial_matched"] is False

    # 6. Admin release blocked by unboxing alert unless explicit override reason >= 10 chars
    set_authenticated_principal(app, env["admin_principal"])
    payout = db_session.query(Payout).filter(Payout.retail_order_id == order.id).one()
    blocked = client.post(
        f"/api/v1/admin/payouts/{payout.id}/release",
        json={"settle_immediately": True},
    )
    assert blocked.status_code == 409

    short_override = client.post(
        f"/api/v1/admin/payouts/{payout.id}/release",
        json={"settle_immediately": True, "force_override": True, "reason": "short"},
    )
    assert short_override.status_code == 400

    # Public history exposes sanitized checks
    set_authenticated_principal(app, None)
    hist_res = client.get(f"/api/v1/passports/{passport_code}/unboxing-verifications")
    assert hist_res.status_code == 200
    assert hist_res.json()["count"] == 3


def test_escrow_payout_and_customer_returns_lifecycle(
    app_and_client, db_session, fake_razorpay, test_settings
):
    app, client = app_and_client
    env = seed_marketplace_entities(db_session)

    order = create_retail_order(
        db_session,
        buyer_user_id=env["buyer_user"].id,
        seller_profile_id=env["seller_profile"].id,
        listing_id=env["active_listing"].id,
        product_variant_id=env["variant"].id,
    )
    _capture_retail_order_via_razorpay(
        app,
        client,
        fake_razorpay,
        test_settings,
        buyer_principal=env["buyer_principal"],
        order_id=order.id,
    )

    # Seller sees ON_HOLD escrow payout
    set_authenticated_principal(app, env["seller_principal"])
    sp_res = client.get("/api/v1/seller/payouts")
    assert sp_res.status_code == 200
    assert sp_res.json()["count"] == 1
    payout = sp_res.json()["items"][0]
    assert payout["payout_status"] == "ON_HOLD"
    assert payout["gross_amount"] == 29000.0
    assert payout["net_payout_amount"] == 27550.0

    # Buyer cannot access admin payout endpoints
    set_authenticated_principal(app, env["buyer_principal"])
    assert client.get("/api/v1/admin/payouts").status_code == 403

    # Buyer requests return -> creates ReturnRequest + holds payout
    ret_res = client.post(
        "/api/v1/returns",
        json={
            "retail_order_id": order.id,
            "reason_code": "DAMAGED_ON_ARRIVAL",
            "reason_details": "Walnut gift box corner cracked during parcel transit.",
        },
    )
    assert ret_res.status_code == 201, ret_res.text
    ret_data = ret_res.json()
    return_id = ret_data["return_id"]
    assert ret_data["return_status"] == "REQUESTED"
    assert ret_data["requested_refund_amount"] == 29000.0
    assert len(ret_data["items"]) == 1

    # Duplicate active return on same order rejected
    dup_res = client.post(
        "/api/v1/returns",
        json={
            "retail_order_id": order.id,
            "reason_code": "QUALITY_DEFECT",
            "reason_details": "Opening a duplicate request should be rejected cleanly.",
        },
    )
    assert dup_res.status_code == 409

    # Foreign buyer cannot file return or inspect
    set_authenticated_principal(app, env["other_principal"])
    assert client.post(
        f"/api/v1/returns/{return_id}/decision",
        json={"target_status": "CANCELLED", "notes": "Not my return"},
    ).status_code == 403

    # Admin payout release blocked while return is open
    set_authenticated_principal(app, env["admin_principal"])
    assert client.post(
        f"/api/v1/admin/payouts/{payout['payout_id']}/release",
        json={"settle_immediately": True},
    ).status_code == 409

    # Seller approves & marks parcel received & inspected
    set_authenticated_principal(app, env["seller_principal"])
    assert client.get("/api/v1/seller/returns").json()["count"] == 1
    assert client.post(
        f"/api/v1/returns/{return_id}/decision",
        json={"target_status": "APPROVED", "notes": "Approved pickup by artisan workshop"},
    ).status_code == 200
    assert client.post(
        f"/api/v1/returns/{return_id}/decision",
        json={"target_status": "RECEIVED", "notes": "Parcel received back"},
    ).status_code == 200
    assert client.post(
        f"/api/v1/returns/{return_id}/decision",
        json={"target_status": "INSPECTED", "notes": "Verified intact", "restock_approved": True},
    ).status_code == 200

    # Seller cannot initiate refund or close (Admin only)
    assert client.post(
        f"/api/v1/returns/{return_id}/decision",
        json={"target_status": "REFUND_INITIATED", "notes": "Seller trying refund"},
    ).status_code == 403

    # Admin initiates refund & closes return
    set_authenticated_principal(app, env["admin_principal"])
    assert client.post(
        f"/api/v1/returns/{return_id}/decision",
        json={"target_status": "REFUND_INITIATED", "notes": "Refund queued"},
    ).status_code == 200
    closed = client.post(
        f"/api/v1/returns/{return_id}/decision",
        json={"target_status": "CLOSED", "notes": "Return resolved"},
    )
    assert closed.status_code == 200
    assert len(closed.json()["status_history"]) == 6

    # Now payout can be released & settled cleanly
    rel = client.post(
        f"/api/v1/admin/payouts/{payout['payout_id']}/release",
        json={"settle_immediately": True, "reason": "Post-return settlement cleared"},
    )
    assert rel.status_code == 200, rel.text
    assert rel.json()["payout_status"] == "SETTLED"
    assert rel.json()["settlement_reference"].startswith("HL-SET-")


def test_b2b_corporate_gifting_rfq_quote_conversion_and_payment(
    app_and_client, db_session, fake_razorpay, test_settings
):
    app, client = app_and_client
    env = seed_marketplace_entities(db_session)

    # 1. Buyer creates corporate gifting RFQ
    set_authenticated_principal(app, env["other_principal"])
    rfq_res = client.post(
        "/api/v1/b2b/rfqs",
        json={
            "title": "Executive Diwali Pashmina Gifting Boxes",
            "company_name": "Zoya Hospitality LLP",
            "business_city": "Mumbai",
            "business_state": "Maharashtra",
            "requirements_notes": "Include individual CraftProof QR seal on each box.",
            "items": [
                {
                    "category_id": env["category"].id,
                    "product_id": env["product"].id,
                    "product_variant_id": env["variant"].id,
                    "item_description": "Handwoven Kani Pashmina Gift Box",
                    "requested_quantity": "25.000",
                    "target_unit_price": "12000.00",
                    "requires_gi_verified": True,
                }
            ],
        },
    )
    assert rfq_res.status_code == 201, rfq_res.text
    rfq = rfq_res.json()
    rfq_id = rfq["rfq_id"]
    rfq_item_id = rfq["items"][0]["rfq_item_id"]
    assert rfq["rfq_status"] == "OPEN"

    # 2. Customer without dealer profile cannot submit a dealer quote
    assert client.post(
        f"/api/v1/b2b/rfqs/{rfq_id}/quotes",
        json={
            "items": [
                {
                    "product_variant_id": env["variant"].id,
                    "item_title_snapshot": "Gift Box",
                    "quoted_quantity": "25",
                    "unit_price": "11500",
                }
            ]
        },
    ).status_code == 403

    # 3. Verified dealer submits formal quote
    set_authenticated_principal(app, env["dealer_principal"])
    q_res = client.post(
        f"/api/v1/b2b/rfqs/{rfq_id}/quotes",
        json={
            "discount_amount": "5000.00",
            "tax_amount": "12000.00",
            "shipping_fee": "2500.00",
            "lead_time_days": 12,
            "valid_until_days": 15,
            "terms_notes": "Includes custom corporate ribbon and GST invoice.",
            "items": [
                {
                    "wholesale_rfq_item_id": rfq_item_id,
                    "dealer_wholesale_listing_id": env["ws_listing"].id,
                    "product_variant_id": env["variant"].id,
                    "item_title_snapshot": "Handwoven Kani Pashmina Gift Box",
                    "quoted_quantity": "25.000",
                    "unit_price": "11500.00",
                }
            ],
        },
    )
    assert q_res.status_code == 201, q_res.text
    rfq_after_quote = q_res.json()
    assert rfq_after_quote["rfq_status"] == "QUOTES_RECEIVED"
    quote = rfq_after_quote["quotes"][0]
    quote_id = quote["quote_id"]
    assert quote["total_amount"] == 297000.0  # 25*11500 - 5000 + 12000 + 2500

    # 4. Non-owner buyer cannot accept another buyer's RFQ quote
    set_authenticated_principal(app, env["buyer_principal"])
    assert client.post(f"/api/v1/b2b/quotes/{quote_id}/accept", json={}).status_code == 403

    # 5. RFQ buyer accepts quote -> WholesaleOrder created + RFQ marked QUOTE_ACCEPTED
    set_authenticated_principal(app, env["other_principal"])
    acc_res = client.post(
        f"/api/v1/b2b/quotes/{quote_id}/accept",
        json={"payment_method": "RAZORPAY_STANDARD"},
    )
    assert acc_res.status_code == 200, acc_res.text
    accepted = acc_res.json()
    assert accepted["rfq_status"] == "QUOTE_ACCEPTED"
    assert accepted["quote_status"] == "ACCEPTED"
    ws_order_id = accepted["wholesale_order_id"]

    # 6. Accepted quote WholesaleOrder flows cleanly through Razorpay checkout & capture!
    create_res = client.post(
        "/api/v1/payments/razorpay/create-order",
        json={
            "order_scope": "WHOLESALE",
            "order_id": ws_order_id,
            "idempotency_key": f"idem-{new_uuid()}",
        },
    )
    assert create_res.status_code == 200, create_res.text
    created = create_res.json()
    assert Decimal(str(created["amount_rupees"])) == Decimal("297000.00")

    rzp_pay_id = f"pay_{new_uuid().replace('-', '')[:16]}"
    sig = compute_checkout_signature(
        stored_razorpay_order_id=created["razorpay_order_id"],
        razorpay_payment_id=rzp_pay_id,
        key_secret=test_settings.razorpay_key_secret.get_secret_value(),
    )
    verify_res = client.post(
        "/api/v1/payments/razorpay/verify",
        json={
            "payment_id": created["payment_id"],
            "razorpay_order_id": created["razorpay_order_id"],
            "razorpay_payment_id": rzp_pay_id,
            "razorpay_signature": sig,
        },
    )
    assert verify_res.status_code == 200, verify_res.text

    # Quote status updated to CONVERTED_TO_ORDER and dealer payout created ON_HOLD
    orders_list = client.get("/api/v1/b2b/orders").json()["items"]
    assert len(orders_list) == 1
    assert orders_list[0]["payment_status"] == "CAPTURED"


def test_admin_analytics_summary_and_retention_preserves_unboxing_photos(
    app_and_client, db_session, fake_razorpay, test_settings
):
    app, client = app_and_client
    env = seed_marketplace_entities(db_session)

    # Create unboxing photo scan older than 40 days referenced by craft_unboxing_verifications
    pp_res = None
    set_authenticated_principal(app, env["seller_principal"])
    pp_res = client.post(
        f"/api/v1/seller/passports/for-listing/{env['active_listing'].id}",
        json={"materials_summary": "Walnut"},
    )
    assert pp_res.status_code == 201
    passport_code = pp_res.json()["passport_code"]

    old_scan = FileSecurityScan(
        id=new_uuid(),
        uploader_user_id=env["buyer_user"].id,
        owner_scope="UNBOXING_PROOF",
        original_filename="unbox_proof.jpg",
        claimed_content_type="image/jpeg",
        detected_mime_type="image/jpeg",
        file_size_bytes=2048,
        sha256_hash="b" * 64,
        scanner_engine="clamav",
        storage_key="private/unbox_proof.jpg",
        scan_status="CLEAN",
        created_at=utcnow() - timedelta(days=45),
    )
    db_session.add(old_scan)
    db_session.commit()

    set_authenticated_principal(app, env["buyer_principal"])
    assert client.post(
        f"/api/v1/passports/{passport_code}/unboxing-verify",
        json={
            "serial_number": make_passport_serial(passport_code, env["active_listing"].id),
            "seal_intact": True,
            "photo_scan_id": old_scan.id,
        },
    ).status_code == 201

    # Admin analytics & retention run
    set_authenticated_principal(app, env["admin_principal"])
    an_res = client.get("/api/v1/admin/analytics/summary")
    assert an_res.status_code == 200
    an = an_res.json()
    assert an["craftproof_unboxing"]["total_checks"] == 1
    assert an["craftproof_unboxing"]["authentic_checks"] == 1

    ret_res = client.post("/api/v1/admin/retention/run", json={"execute": True})
    assert ret_res.status_code == 200
    assert ret_res.json()["orphan_scans_purged"] == 0
    assert db_session.query(FileSecurityScan).filter(FileSecurityScan.id == old_scan.id).first() is not None
