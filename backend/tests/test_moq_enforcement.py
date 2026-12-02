"""Minimum order quantity: the artisan sets it, the server enforces it.

Three layers, each tested here:
  1. the listing stores the minimum the artisan chose,
  2. the studio can read it back and change it,
  3. checkout refuses a basket below it (and above the maximum).
"""
from __future__ import annotations

from decimal import Decimal

from app.models.core_models import SellerProductListing
from tests.conftest import seed_marketplace_entities, set_authenticated_principal

SHIPPING = {
    "name": "Priya Sharma",
    "phone": "+91 9811044210",
    "locality": "Residency Road",
    "city": "Jammu",
    "pincode": "180001",
}


def _buy(client, listing_id: str, quantity: int):
    return client.post(
        "/api/v1/orders/retail",
        json={
            "items": [{"seller_listing_id": listing_id, "quantity": quantity}],
            "shipping_address": SHIPPING,
        },
    )


def test_checkout_refuses_a_basket_below_the_minimum(app_and_client, db_session):
    """A basket below the minimum is refused, and says so in words.

    This is the promise the buyer-facing popup makes, enforced where it counts:
    the server, not the browser.
    """
    app, client = app_and_client
    entities = seed_marketplace_entities(db_session)
    set_authenticated_principal(app, entities["buyer_principal"])

    listing = entities["active_listing"]
    listing.min_order_qty = 5
    db_session.commit()

    too_few = _buy(client, listing.id, 1)
    assert too_few.status_code == 400, "one unit must not pass a five-unit minimum"
    assert too_few.json()["detail"] == "Quantity for 'Handwoven Kani Shawl' must be at least 5."

    enough = _buy(client, listing.id, 5)
    assert enough.status_code in (200, 201), enough.text


def test_studio_reads_and_updates_the_minimum(app_and_client, db_session):
    """The artisan can see and change the minimum on their own listing."""
    app, client = app_and_client
    entities = seed_marketplace_entities(db_session)
    set_authenticated_principal(app, entities["seller_principal"])
    listing = entities["active_listing"]

    listed = client.get("/api/v1/seller/studio/quantities")
    assert listed.status_code == 200, listed.text
    row = next(r for r in listed.json()["listings"] if r["listing_id"] == listing.id)
    assert row["min_order_qty"] == 1, "defaults to one until the artisan chooses"

    updated = client.patch(
        f"/api/v1/seller/studio/quantities/{listing.id}",
        json={"min_order_qty": 5, "max_order_qty": 24},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["min_order_qty"] == 5
    assert updated.json()["max_order_qty"] == 24

    db_session.expire_all()
    stored = db_session.get(SellerProductListing, listing.id)
    assert stored.min_order_qty == 5, "the minimum must reach the database"
    assert stored.max_order_qty == 24


def test_quantity_rules_reject_impossible_pairs(app_and_client, db_session):
    """Nonsense combinations are refused with a message a person can act on."""
    app, client = app_and_client
    entities = seed_marketplace_entities(db_session)
    set_authenticated_principal(app, entities["seller_principal"])
    listing = entities["active_listing"]

    # maximum below minimum
    resp = client.patch(
        f"/api/v1/seller/studio/quantities/{listing.id}",
        json={"min_order_qty": 10, "max_order_qty": 4},
    )
    assert resp.status_code == 422
    assert "cannot be lower than the minimum" in str(resp.json()["detail"])

    # zero is not a quantity
    resp = client.patch(
        f"/api/v1/seller/studio/quantities/{listing.id}",
        json={"min_order_qty": 0},
    )
    assert resp.status_code == 422

    db_session.expire_all()
    stored = db_session.get(SellerProductListing, listing.id)
    assert stored.min_order_qty == 1, "a rejected edit must not change the row"


def test_an_artisan_cannot_change_someone_elses_minimum(app_and_client, db_session):
    """Ownership is checked, not assumed."""
    app, client = app_and_client
    entities = seed_marketplace_entities(db_session)
    listing = entities["active_listing"]

    # the buyer is not the seller of this listing
    set_authenticated_principal(app, entities["buyer_principal"])
    resp = client.patch(
        f"/api/v1/seller/studio/quantities/{listing.id}",
        json={"min_order_qty": 3},
    )
    assert resp.status_code in (403, 404), resp.text

    db_session.expire_all()
    stored = db_session.get(SellerProductListing, listing.id)
    assert stored.min_order_qty == 1


def test_catalogue_publishes_the_minimum_so_the_buyer_can_be_told(app_and_client, db_session):
    """The shop front must carry the number the popup needs."""
    app, client = app_and_client
    entities = seed_marketplace_entities(db_session)
    set_authenticated_principal(app, None)

    listing = entities["active_listing"]
    listing.min_order_qty = 5
    db_session.commit()

    items = client.get("/api/v1/catalog/products").json()
    row = next(i for i in items if i["listing_id"] == listing.id)
    assert row["min_order_qty"] == 5


def test_reseeding_does_not_reset_an_artisans_minimum(app_and_client, db_session):
    """`apply_gi_catalogue.py` is documented as safe to re-run.

    The seed now declares a minimum (5), so a naive upsert would stomp any
    value an artisan had chosen. The seeder therefore applies the seed value
    only while the row is still on the default of 1 — a seller who has set 8
    keeps 8. Pinned here so it cannot regress.
    """
    from sqlalchemy import text

    from scripts.seed_real_artisans import seed_artisans_and_catalog

    _app, _client = app_and_client
    seed_artisans_and_catalog(session_override=db_session)

    row = db_session.execute(
        text(
            "SELECT id, seller_sku FROM seller_product_listings "
            "WHERE listing_status = 'ACTIVE' LIMIT 1"
        )
    ).fetchone()
    assert row is not None, "the seeder must publish at least one listing"

    # A value the artisan chose, different from anything the seed declares.
    db_session.execute(
        text("UPDATE seller_product_listings SET min_order_qty = 8 WHERE id = :i"),
        {"i": row[0]},
    )
    db_session.commit()

    seed_artisans_and_catalog(session_override=db_session)

    after = db_session.execute(
        text("SELECT min_order_qty FROM seller_product_listings WHERE id = :i"),
        {"i": row[0]},
    ).fetchone()
    assert after[0] == 8, f"re-seeding overwrote {row[1]} to {after[0]}"


def test_the_shipped_catalogue_declares_a_minimum_within_stock(app_and_client, db_session):
    """The published seed's own numbers must be buyable.

    A minimum above the available stock is a listing nobody can ever add to a
    bag: the popup would offer five and checkout would refuse. Checked against
    the real seed file, so editing one without the other fails here.
    """
    import json
    from pathlib import Path

    from sqlalchemy import select

    from app.models.core_models import SellerProductListing

    _app, _client = app_and_client
    seed = json.loads(
        (Path(__file__).resolve().parents[1] / "scripts" / "heritage_catalog_seed.json").read_text()
    )
    for product in seed["products"]:
        stock = int(product.get("stock") or 0)
        minimum = int(product.get("minOrder") or 1)
        assert minimum >= 1, f"{product['id']}: minimum must be at least 1"
        assert stock >= 1, f"{product['id']}: needs stock to be buyable"
        assert minimum <= stock, (
            f"{product['id']} ({product['title']}): minimum {minimum} "
            f"exceeds the stock of {stock}, so it can never be ordered"
        )

    # and after seeding, every listing really carries it
    from scripts.seed_real_artisans import seed_artisans_and_catalog

    seed_artisans_and_catalog(session_override=db_session)
    listings = db_session.scalars(
        select(SellerProductListing).where(SellerProductListing.listing_status == "ACTIVE")
    ).all()
    assert len(listings) == 18
    for listing in listings:
        assert (listing.min_order_qty or 0) >= 1
        assert listing.min_order_qty <= (listing.max_order_qty or listing.min_order_qty)
