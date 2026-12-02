#!/usr/bin/env python3
"""Print what is actually in the database, in a shape you can read.

`verify_catalogue.py` answers "is it correct?" with PASS/FAIL lines. This one
answers "what is in there?" — the 18 products with their prices and artisans,
the six artisans with their craft and district, and what is sitting inactive.
Read-only: every statement is a SELECT and nothing is committed.

Run from the `backend/` directory, same credentials as the app (`backend/.env`):

    python scripts/inspect_gi_catalogue.py

Add `--all` to also list the superseded (inactive) rows, or `--sku HL-GI-07`
to print one product in full, including its description and attributes.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import create_db_engine
from app.models.core_models import (
    Category,
    Product,
    SellerProductListing,
    SellerProfile,
)

RULE = "=" * 78
THIN = "-" * 78


def _clip(text, width: int) -> str:
    """Trim to `width`, marking the cut so it cannot be mistaken for the name."""
    text = str(text or "-")
    return text if len(text) <= width else text[: width - 1] + "\u2026"


def money(amount) -> str:
    """Indian grouping: 190000 -> 1,90,000."""
    if amount is None:
        return "-"
    n = int(round(float(amount)))
    s = str(abs(n))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        s = ",".join(parts) + "," + tail
    return ("-" if n < 0 else "") + s


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--all",
        action="store_true",
        help="also list inactive (superseded) products and artisans",
    )
    parser.add_argument(
        "--sku",
        metavar="SKU_ROOT",
        help="print one product in full, e.g. HL-GI-07",
    )
    args = parser.parse_args()

    settings = get_settings()
    engine = create_db_engine(settings)
    print(RULE)
    print(f"Database : {engine.dialect.name}")
    print(f"Address  : {engine.url.render_as_string(hide_password=True)}")
    print(RULE)

    with Session(engine) as db:
        # ---------------------------------------------------------------- one
        if args.sku:
            return _one_product(db, args.sku)

        # -------------------------------------------------------------- counts
        active_products = db.scalar(
            select(func.count())
            .select_from(Product)
            .where(Product.is_active.is_(True))
        )
        all_products = db.scalar(select(func.count()).select_from(Product))
        active_listings = db.scalar(
            select(func.count())
            .select_from(SellerProductListing)
            .where(SellerProductListing.listing_status == "ACTIVE")
        )
        all_listings = db.scalar(
            select(func.count()).select_from(SellerProductListing)
        )
        active_artisans = db.scalar(
            select(func.count())
            .select_from(SellerProfile)
            .where(SellerProfile.profile_status == "ACTIVE")
        )
        all_artisans = db.scalar(select(func.count()).select_from(SellerProfile))

        print()
        print("HEADLINE")
        print(f"  products   {active_products:>4} live   of {all_products:>4} in table")
        print(f"  listings   {active_listings:>4} live   of {all_listings:>4} in table")
        print(f"  artisans   {active_artisans:>4} live   of {all_artisans:>4} in table")

        # ------------------------------------------------------------ products
        rows = db.execute(
            select(Product, Category, SellerProfile, SellerProductListing)
            .join(Category, Category.id == Product.category_id)
            .join(
                SellerProductListing,
                SellerProductListing.product_id == Product.id,
            )
            .join(
                SellerProfile,
                SellerProfile.id == SellerProductListing.seller_profile_id,
            )
            .where(
                Product.is_active.is_(True),
                SellerProductListing.listing_status == "ACTIVE",
            )
            .order_by(Product.sku_root)
        ).all()

        print()
        print(f"THE {len(rows)} LIVE PRODUCTS")
        print(THIN)
        print(
            f"  {'SKU':<11} {'CRAFT':<38} {'ARTISAN':<22} {'PRICE':>9}"
        )
        print(THIN)
        for product, category, profile, listing in rows:
            name = product.name if len(product.name) <= 37 else product.name[:34] + "..."
            print(
                f"  {product.sku_root:<11} {name:<38} "
                f"{_clip(profile.store_name, 21):<22} {money(listing.selling_price):>9}"
            )
        print(THIN)
        print(
            f"  {len(rows)} products, "
            f"{len({r[2].id for r in rows})} distinct artisans, "
            f"{len({r[1].code for r in rows})} categories"
        )

        # ------------------------------------------------------------ artisans
        artisan_rows = db.execute(
            select(
                SellerProfile,
                func.count(SellerProductListing.id).label("n"),
                func.min(SellerProductListing.selling_price).label("low"),
                func.max(SellerProductListing.selling_price).label("high"),
            )
            .join(
                SellerProductListing,
                SellerProductListing.seller_profile_id == SellerProfile.id,
            )
            .where(
                SellerProfile.profile_status == "ACTIVE",
                SellerProductListing.listing_status == "ACTIVE",
            )
            .group_by(SellerProfile.id)
            .order_by(func.count(SellerProductListing.id).desc(), SellerProfile.store_name)
        ).all()

        print()
        print(f"THE {len(artisan_rows)} LIVE ARTISANS")
        print(THIN)
        print(
            f"  {'ARTISAN':<25} {'CRAFT':<21} {'DISTRICT':<13} {'ITEMS':>5}  {'FROM':>8} {'TO':>9}"
        )
        print(THIN)
        for profile, count, low, high in artisan_rows:
            print(
                f"  {_clip(profile.store_name, 24):<25} {_clip(profile.craft_specialty, 20):<21} "
                f"{(profile.workshop_district or '-')[:12]:<13} {count:>5}  "
                f"{money(low):>8} {money(high):>9}"
            )
        print(THIN)

        # ------------------------------------------------------------- inactive
        inactive_products = db.execute(
            select(Product.sku_root, Product.name, Product.approval_status)
            .where(Product.is_active.is_(False))
            .order_by(Product.sku_root)
        ).all()
        inactive_sellers = db.execute(
            select(SellerProfile.store_name, SellerProfile.profile_status)
            .where(SellerProfile.profile_status != "ACTIVE")
            .order_by(SellerProfile.store_name)
        ).all()

        print()
        print("NOT LIVE (kept, not deleted)")
        print(
            f"  {len(inactive_products)} inactive products, "
            f"{len(inactive_sellers)} inactive artisans"
        )
        if args.all:
            for sku, name, status in inactive_products:
                print(f"    {sku or '(no SKU)':<12} {status:<12} {name}")
            for store, status in inactive_sellers:
                print(f"    {'':<12} {status:<12} {store}")
        else:
            print("  (run with --all to list them)")

    print()
    return 0


def _one_product(db: Session, sku_root: str) -> int:
    """Everything about a single product, so nothing needs a second query."""
    product = db.scalar(
        select(Product).where(func.upper(Product.sku_root) == sku_root.upper())
    )
    if product is None:
        print(f"\nNo product with SKU {sku_root!r}.")
        matches = db.scalars(
            select(Product.sku_root).where(
                Product.sku_root.ilike(f"%{sku_root}%")
            )
        ).all()
        if matches:
            print("Did you mean: " + ", ".join(sorted(matches)))
        return 1

    category = db.get(Category, product.category_id)
    print()
    print(f"{product.sku_root}  —  {product.name}")
    print(THIN)
    print(f"  active          {product.is_active}")
    print(f"  approval        {product.approval_status}")
    print(f"  category        {category.name if category else '-'} ({category.code if category else '-'})")
    print(f"  craft technique {product.craft_technique or '-'}")
    print(f"  origin          {product.origin_district or '-'}")
    print(f"  GI status       {product.gi_status or '-'}")
    print(f"  materials       {product.material_composition or '-'}")
    print(f"  slug            {product.slug}")
    print()
    print("  short description:")
    print(f"    {product.short_description or '-'}")
    print()
    print("  description:")
    for line in (product.description or "-").splitlines():
        print(f"    {line}")
    print()
    print("  attributes:")
    raw = product.attributes_json
    if isinstance(raw, dict):
        attrs = raw
    else:
        try:
            attrs = json.loads(raw or "{}")
        except (ValueError, TypeError):
            attrs = {"(unparseable)": raw}
    for key in sorted(attrs):
        print(f"    {key:<14} {attrs[key]}")
    print()
    print("  listings:")
    listings = db.scalars(
        select(SellerProductListing)
        .where(SellerProductListing.product_id == product.id)
        .order_by(SellerProductListing.listing_status)
    ).all()
    if not listings:
        print("    none")
    for listing in listings:
        profile = db.get(SellerProfile, listing.seller_profile_id)
        print(
            f"    {listing.listing_status:<10} {money(listing.selling_price):>9} "
            f"{listing.currency_code}  {listing.seller_sku:<14} "
            f"{profile.store_name if profile else '-'}"
        )
    print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
