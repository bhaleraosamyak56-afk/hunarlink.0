#!/usr/bin/env python3
"""Apply the 18-product / 6-artisan catalogue to your database.

Run this once, from the `backend/` directory, after pulling:

    python scripts/apply_gi_catalogue.py --dry-run     # preview, changes nothing
    python scripts/apply_gi_catalogue.py              # apply

It reads the same connection settings as the API — `MYSQL_*` in `backend/.env`
(TiDB works; set `MYSQL_SSL_CA` if your cluster needs TLS) or `DATABASE_URL`
for a local SQLite file.

What it does
    1. Seeds the 18 GI-tagged non-edible J&K crafts and the 6 showcase artisans
       that carry them, with deterministic UUIDs so `/product?id=` links stay
       stable across runs.
    2. Deactivates everything outside that catalogue:
           products.is_active            = 0   (old 96)
           seller_product_listings.status = PAUSED
           seller_profiles.profile_status = SUSPENDED
       Nothing is deleted. Historic orders, payouts, passports and reviews keep
       pointing at real rows; the rows simply stop appearing in the shop.

Why deactivate instead of delete
    Seventeen tables carry a foreign key to `products.id` or
    `seller_product_listings.id`. Deleting a product that any past order
    references either fails the constraint or orphans the customer's purchase
    history. The public queries already filter on exactly the three flags above.

Safety
    `--dry-run` prints the exact counts that would change and rolls the whole
    transaction back. Run it first.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import create_db_engine
from app.models.base import Base
from app.models.core_models import Product, SellerProductListing, SellerProfile
from scripts.seed_real_artisans import seed_artisans_and_catalog


def _counts(db: Session) -> dict[str, int]:
    one = lambda stmt: int(db.scalar(stmt) or 0)  # noqa: E731
    return {
        "products_active": one(select(func.count()).select_from(Product).where(Product.is_active == True)),  # noqa: E712
        "products_total": one(select(func.count()).select_from(Product)),
        "listings_active": one(
            select(func.count())
            .select_from(SellerProductListing)
            .where(SellerProductListing.listing_status == "ACTIVE")
        ),
        "listings_total": one(select(func.count()).select_from(SellerProductListing)),
        "artisans_active": one(
            select(func.count()).select_from(SellerProfile).where(SellerProfile.profile_status == "ACTIVE")
        ),
        "artisans_total": one(select(func.count()).select_from(SellerProfile)),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="run everything inside a transaction and roll it back, so nothing is written",
    )
    args = parser.parse_args()

    settings = get_settings()
    engine = create_db_engine(settings)
    print(f"Target database: {engine.dialect.name}  ({engine.url.render_as_string(hide_password=True)})")
    print()

    # A brand-new SQLite file has no tables at all; the seeder creates them when
    # it owns the engine, but here the session is supplied by the caller. Doing
    # it explicitly keeps `--dry-run` working on a fresh database too.
    if engine.dialect.name == "sqlite":
        Base.metadata.create_all(bind=engine)

    with Session(engine) as db:
        before = _counts(db)
        print("BEFORE")
        for k, v in before.items():
            print(f"  {k:18s} {v}")
        print()

        result = seed_artisans_and_catalog(session_override=db)
        print()
        after = _counts(db)
        print("AFTER")
        for k, v in after.items():
            print(f"  {k:18s} {v}")
        print()

        if args.dry_run:
            db.rollback()
            print("DRY RUN — every change above was rolled back. Nothing was written.")
            print("Re-run without --dry-run to apply.")
            return 0

        db.commit()
        print("Committed.")
        print(
            f"Catalogue is now {result['total_products']} products "
            f"across {result['total_artisans']} artisans."
        )
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
