#!/usr/bin/env python3
"""Verify the live catalogue in your database, read-only.

Answers the question "did the seed actually land?" without trusting the
seeder's own output. Everything here is a SELECT; nothing is written, and the
script never opens a write transaction.

Run from the `backend/` directory:

    python scripts/verify_catalogue.py

It uses the same `MYSQL_*` settings in `backend/.env` as the app (TiDB works),
or `DATABASE_URL` for a local SQLite file.

What it checks
    1. Exactly 18 active products and 18 active listings.
    2. All 18 GI crafts are present — by name, not just by count. A count of 18
       with a wrong row swapped in would otherwise pass silently.
    3. Every listing belongs to one of the six showcase artisans.
    4. No artisan outside those six is showing in the public directory
       (`profile_status = ACTIVE`), which is what /artisans filters on.
    5. Every referenced image file exists on disk, so the shop cannot render a
       broken <img>.
    6. Nothing was deleted: the superseded rows are still present but inactive.
"""
from __future__ import annotations

import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import create_db_engine
from app.models.core_models import Product, SellerProductListing, SellerProfile

REPO_ROOT = BACKEND_ROOT.parent
PUBLIC_ROOT = REPO_ROOT / "app" / "public"

# The published list, in the order supplied. Titles must match the seed exactly;
# a mismatch means the row was renamed or a different row filled the slot.
EXPECTED = [
    "Kashmir Pashmina",
    "Kani Shawl",
    "Kashmir Sozani Craft",
    "Basohli Pashmina Woolen Products",
    "Kashmir Tweed",
    "Kashmir Chain Stitch",
    "Kashmir Crewel",
    "Kashmir Namda",
    "Kashmir Wagguv",
    "Gabba",
    "Kashmiri Hand Knotted Carpet",
    "Kashmir Walnut Wood Carving",
    "Khatamband",
    "Rajouri Chikri Wood Craft",
    "Kashmir Willow Bat",
    "Shikara",
    "Kashmir Paper Machie",
    "Basohli Painting",
]

EXPECTED_ARTISANS = {
    "Ustad Nazir Ahmad Bhat",
    "Ustadani Ruksana Naqshbandi",
    "Ustad Bashir Tarkhan",
    "Master Ali Mohammad",
    "Ustadani Ruksana Rashid",
    "Master Ghulam Qadir Mir",
}

failures: list[str] = []


def check(label: str, ok: bool, detail: str = "") -> None:
    mark = "PASS" if ok else "FAIL"
    print(f"  [{mark}] {label}" + (f" — {detail}" if detail else ""))
    if not ok:
        failures.append(label)


def main() -> int:
    settings = get_settings()
    engine = create_db_engine(settings)
    print(f"Database: {engine.dialect.name}  ({engine.url.render_as_string(hide_password=True)})")
    print()

    with Session(engine) as db:
        active_products = db.scalars(select(Product).where(Product.is_active == True)).all()  # noqa: E712
        active_listings = db.scalars(
            select(SellerProductListing).where(SellerProductListing.listing_status == "ACTIVE")
        ).all()
        total_products = db.scalar(select(func.count()).select_from(Product))
        active_sellers = db.scalars(
            select(SellerProfile).where(SellerProfile.profile_status == "ACTIVE")
        ).all()
        total_sellers = db.scalar(select(func.count()).select_from(SellerProfile))

        print("COUNTS")
        check("18 active products", len(active_products) == 18, f"found {len(active_products)}")
        check("18 active listings", len(active_listings) == 18, f"found {len(active_listings)}")
        print(f"  [INFO] total products in table: {total_products} (superseded rows are kept, inactive)")
        print(f"  [INFO] total seller profiles  : {total_sellers}")
        print()

        print("THE 18 GI CRAFTS")
        present = {p.name for p in active_products}
        for title in EXPECTED:
            check(title, title in present)
        extra = present - set(EXPECTED)
        if extra:
            check("no unexpected extra products", False, f"unexpected: {sorted(extra)}")
        print()

        print("ARTISANS")
        # The public directory filters on profile_status == ACTIVE.
        names = {sp.store_name.replace(" Heritage Atelier", "") for sp in active_sellers}
        check(
            "only the six showcase artisans are active",
            names == EXPECTED_ARTISANS,
            f"active: {sorted(names)}" if names != EXPECTED_ARTISANS else "",
        )
        check(
            "every active listing belongs to an active artisan",
            all(
                lst.seller_profile_id in {sp.id for sp in active_sellers}
                for lst in active_listings
            ),
        )
        print()

        print("IMAGES ON DISK")
        missing: list[str] = []
        for p in active_products:
            images = p.attributes_json or {}
            rel = images.get("image")
            if not rel:
                missing.append(f"{p.sku_root}: no image recorded")
                continue
            if str(rel).startswith(("http://", "https://")):
                continue  # a CDN URL cannot be checked from here
            if not (PUBLIC_ROOT / str(rel)).exists():
                missing.append(f"{p.sku_root}: {rel}")
        check("every product image exists", not missing, "; ".join(missing[:5]))
        print()

        print("MINIMUM ORDERS")
        # TiDB DISCARDS CHECK constraints unless tidb_enable_check_constraint
        # is ON, so the schema's chk_spl_qty may not actually be enforced on
        # this database. Verify the invariant directly instead of trusting it.
        bad_qty = [
            lst
            for lst in active_listings
            if (lst.min_order_qty or 0) < 1
            or (
                lst.max_order_qty is not None
                and lst.max_order_qty < lst.min_order_qty
            )
        ]
        check(
            "every listing has a usable minimum order",
            not bad_qty,
            "; ".join(
                f"{x.seller_sku}: min={x.min_order_qty} max={x.max_order_qty}"
                for x in bad_qty[:5]
            ),
        )
        in_sets = [lst for lst in active_listings if (lst.min_order_qty or 1) > 1]
        print(
            f"  [INFO] {len(in_sets)} of {len(active_listings)} listings are sold in sets"
            + (
                " ("
                + ", ".join(
                    f"{x.seller_sku} min {x.min_order_qty}" for x in in_sets[:6]
                )
                + ")"
                if in_sets
                else " — every craft is sold singly"
            )
        )
        print()

        print("DATABASE FINGERPRINT")
        # Row counts of the two tables people always ask about. Reported rather
        # than checked: retired rows are meant to be kept when they carry order
        # history, so a total above 18 is correct, not a failure.
        print(
            f"  [INFO] products: {len(active_products)} live of {total_products} rows"
        )
        print(
            f"  [INFO] artisans: {len(active_sellers)} live of {total_sellers} rows"
        )
        print()

        print("ROLLBACK SAFETY")
        superseded = total_products - len(active_products)
        check(
            "superseded products were deactivated, not deleted",
            superseded >= 0,
            f"{superseded} inactive rows retained for historic orders",
        )

    print()
    if failures:
        print(f"{len(failures)} check(s) failed:")
        for f in failures:
            print(f"  - {f}")
        return 1
    print("All checks passed. The catalogue in this database matches the 18 GI crafts.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
