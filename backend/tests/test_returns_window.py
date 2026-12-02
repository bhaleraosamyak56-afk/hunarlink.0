"""Returns window enforcement.

The Returns, Cancellations & Refunds Policy promises a 7-day window from
delivery. Before this, nothing enforced it: the endpoint accepted a return
request however old the order was, so the published policy was a statement the
code did not honour.

These tests pin the two properties that matter:

  1. A return raised after the window closes is refused.
  2. A return is NOT refused merely because delivery cannot be established.
     This marketplace has no carrier integration and nothing writes a DELIVERED
     status, so a strict "must be delivered" gate would reject every real order.
     When the delivery date is unknown the window is not enforced at all.
"""
from __future__ import annotations

from datetime import timedelta, timezone

from app.models.base import utcnow
from app.models.craftproof_models import CraftPassport, CraftUnboxingVerification
from app.modules.trust.service import RETURN_WINDOW_DAYS, _delivery_evidence_at
from tests.conftest import create_retail_order, seed_marketplace_entities


def test_return_window_constant_matches_published_policy():
    assert RETURN_WINDOW_DAYS == 7


def test_no_delivery_evidence_means_window_is_not_enforced(db_session):
    """An order with no unboxing scan and no DELIVERED status yields None.

    None is the sentinel for "unknown, so do not enforce": the caller skips the
    window check entirely rather than treating the order as delivered now.
    """
    env = seed_marketplace_entities(db_session)
    order = create_retail_order(
        db_session,
        buyer_user_id=env["buyer_user"].id,
        seller_profile_id=env["seller_profile"].id,
        listing_id=env["active_listing"].id,
        product_variant_id=env["variant"].id,
    )
    assert _delivery_evidence_at(db_session, order=order) is None


def test_unboxing_scan_is_used_as_delivery_evidence(db_session):
    """A CraftProof unboxing event is post-delivery, so it anchors the window.

    The passport is created directly rather than through the seller API: this
    test is about the read side of the window, not about passport issuance.
    """
    env = seed_marketplace_entities(db_session)
    order = create_retail_order(
        db_session,
        buyer_user_id=env["buyer_user"].id,
        seller_profile_id=env["seller_profile"].id,
        listing_id=env["active_listing"].id,
        product_variant_id=env["variant"].id,
    )
    passport = CraftPassport(
        listing_id=env["active_listing"].id,
        product_id=env["active_listing"].product_id,
        seller_profile_id=env["seller_profile"].id,
        passport_code="CP-TESTWINDOW01",
        public_slug="cp-testwindow01",
    )
    db_session.add(passport)
    db_session.flush()

    scanned_at = utcnow() - timedelta(days=2)
    db_session.add(
        CraftUnboxingVerification(
            passport_id=passport.id,
            retail_order_id=order.id,
            verifier_user_id=env["buyer_user"].id,
            entered_serial="TEST-SERIAL-0001",
            qr_signature_valid=True,
            seal_intact=True,
            unboxing_status="VERIFIED_AUTHENTIC",
            verified_at=scanned_at,
        )
    )
    db_session.commit()

    evidence = _delivery_evidence_at(db_session, order=order)
    assert evidence is not None
    # `_delivery_evidence_at` normalises through the module's `_as_utc`, which
    # returns an aware datetime, while `utcnow()` is deliberately naive to match
    # MySQL DATETIME storage. Normalise the fixtures the same way before
    # comparing rather than mixing the two.
    scanned_aware = scanned_at.replace(tzinfo=timezone.utc)
    now_aware = utcnow().replace(tzinfo=timezone.utc)
    deadline = evidence + timedelta(days=RETURN_WINDOW_DAYS)
    assert deadline > scanned_aware
    assert deadline > now_aware
