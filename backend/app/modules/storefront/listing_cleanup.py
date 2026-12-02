"""Shared FK-safe craft listing deletion / archival helper.

When a listing has zero retail order items (`retail_order_items`), it is
physically removed from `seller_product_listings` (plus dependent non-order
passport/cart/approval rows, and its parent `products`/`product_variants` when
no other records reference them). When historical orders already reference the
listing, it falls back cleanly to `listing_status = 'ARCHIVED'` so immutable
order receipts and FK constraints remain intact.
"""
from __future__ import annotations

from sqlalchemy import delete, func, inspect as sa_inspect, select, text
from sqlalchemy.orm import Session

from app.models.core_models import (
    Product,
    ProductImage,
    ProductVariant,
    RetailOrderItem,
    SellerProductListing,
)


def _table_count(db: Session, insp, table: str, col: str, val: str) -> int:
    if not insp.has_table(table):
        return 0
    cnt = db.execute(
        text(f"SELECT COUNT(*) FROM `{table}` WHERE `{col}` = :val"),
        {"val": val},
    ).scalar()
    return int(cnt or 0)


def delete_or_archive_listing(db: Session, listing: SellerProductListing) -> dict:
    """Physically delete an unordered listing from DB, or archive if ordered."""
    listing_id = listing.id
    product_id = listing.product_id
    insp = sa_inspect(db.connection())

    order_refs = int(
        db.scalar(
            select(func.count(RetailOrderItem.id)).where(
                RetailOrderItem.seller_listing_id == listing_id
            )
        )
        or 0
    )
    if order_refs > 0:
        listing.listing_status = "ARCHIVED"
        db.flush()
        return {
            "listing_id": listing_id,
            "product_id": product_id,
            "deleted_from_db": False,
            "archived": True,
            "product_deleted": False,
            "listing_status": "ARCHIVED",
        }

    # 1. Remove CraftProof passport & child evidence rows linked to this listing
    if insp.has_table("craft_passports"):
        passport_ids = [
            row[0]
            for row in db.execute(
                text("SELECT id FROM craft_passports WHERE listing_id = :lid"),
                {"lid": listing_id},
            ).fetchall()
        ]
        for pid in passport_ids:
            for tbl in (
                "craft_unboxing_verifications",
                "craft_verification_events",
                "craft_claim_evidence",
                "craft_product_claims",
            ):
                if insp.has_table(tbl):
                    db.execute(
                        text(f"DELETE FROM `{tbl}` WHERE `passport_id` = :pid"),
                        {"pid": pid},
                    )
            db.execute(text("DELETE FROM craft_passports WHERE id = :pid"), {"pid": pid})

    # 2. Remove active cart / wishlist / approval history links for this listing
    if insp.has_table("cart_items"):
        db.execute(
            text("DELETE FROM cart_items WHERE seller_listing_id = :lid"),
            {"lid": listing_id},
        )
    if insp.has_table("wishlist_items"):
        db.execute(
            text("UPDATE wishlist_items SET seller_listing_id = NULL WHERE seller_listing_id = :lid"),
            {"lid": listing_id},
        )
    if insp.has_table("product_approval_history"):
        db.execute(
            text("DELETE FROM product_approval_history WHERE seller_listing_id = :lid"),
            {"lid": listing_id},
        )
    if insp.has_table("warehouse_stock"):
        db.execute(
            text("UPDATE warehouse_stock SET seller_listing_id = NULL WHERE seller_listing_id = :lid"),
            {"lid": listing_id},
        )

    # 3. Physically delete the listing row
    db.delete(listing)
    db.flush()

    # 4. If parent product has zero other listings or commerce refs, delete it + variants too
    variant_ids = [
        v_id
        for v_id in db.scalars(
            select(ProductVariant.id).where(ProductVariant.product_id == product_id)
        ).all()
    ]
    variant_blocking_refs = 0
    for vid in variant_ids:
        variant_blocking_refs += (
            _table_count(db, insp, "dealer_quote_items", "product_variant_id", vid)
            + _table_count(db, insp, "inventory_transactions", "product_variant_id", vid)
        )

    product_blocking_refs = (
        variant_blocking_refs
        + _table_count(db, insp, "seller_product_listings", "product_id", product_id)
        + _table_count(db, insp, "retail_order_items", "product_id", product_id)
        + _table_count(db, insp, "wholesale_order_items", "product_id", product_id)
        + _table_count(db, insp, "dealer_wholesale_listings", "product_id", product_id)
        + _table_count(db, insp, "supplier_purchase_order_items", "product_id", product_id)
        + _table_count(db, insp, "goods_receipt_items", "product_id", product_id)
        + _table_count(db, insp, "warehouse_stock", "product_id", product_id)
        + _table_count(db, insp, "product_reviews", "product_id", product_id)
        + _table_count(db, insp, "wholesale_rfq_items", "product_id", product_id)
        + _table_count(db, insp, "supplier_lots", "product_id", product_id)
    )

    product_deleted = False
    if product_blocking_refs == 0:
        if insp.has_table("wishlist_items"):
            db.execute(text("DELETE FROM wishlist_items WHERE product_id = :pid"), {"pid": product_id})
        if insp.has_table("promotion_products"):
            db.execute(text("DELETE FROM promotion_products WHERE product_id = :pid"), {"pid": product_id})
        if insp.has_table("product_approval_history"):
            db.execute(
                text("DELETE FROM product_approval_history WHERE product_id = :pid"),
                {"pid": product_id},
            )
        if insp.has_table("gi_claim_documents") and insp.has_table("product_gi_claims"):
            db.execute(
                text(
                    "DELETE FROM gi_claim_documents WHERE product_gi_claim_id IN "
                    "(SELECT id FROM product_gi_claims WHERE product_id = :pid)"
                ),
                {"pid": product_id},
            )
        if insp.has_table("product_gi_claims"):
            db.execute(text("DELETE FROM product_gi_claims WHERE product_id = :pid"), {"pid": product_id})
        if insp.has_table("craft_passports"):
            prod_pids = [
                row[0]
                for row in db.execute(
                    text("SELECT id FROM craft_passports WHERE product_id = :pid"),
                    {"pid": product_id},
                ).fetchall()
            ]
            for pid in prod_pids:
                for tbl in (
                    "craft_unboxing_verifications",
                    "craft_verification_events",
                    "craft_claim_evidence",
                    "craft_product_claims",
                ):
                    if insp.has_table(tbl):
                        db.execute(text(f"DELETE FROM `{tbl}` WHERE `passport_id` = :pid"), {"pid": pid})
                db.execute(text("DELETE FROM craft_passports WHERE id = :pid"), {"pid": pid})
        if insp.has_table("product_images"):
            db.execute(delete(ProductImage).where(ProductImage.product_id == product_id))

        if variant_ids:
            for vid in variant_ids:
                if insp.has_table("cart_items"):
                    db.execute(text("DELETE FROM cart_items WHERE product_variant_id = :vid"), {"vid": vid})
                if insp.has_table("wholesale_cart_items"):
                    db.execute(
                        text("DELETE FROM wholesale_cart_items WHERE product_variant_id = :vid"),
                        {"vid": vid},
                    )
            db.execute(delete(ProductVariant).where(ProductVariant.product_id == product_id))

        prod = db.scalar(select(Product).where(Product.id == product_id))
        if prod is not None:
            db.delete(prod)
            db.flush()
            product_deleted = True

    return {
        "listing_id": listing_id,
        "product_id": product_id,
        "deleted_from_db": True,
        "archived": False,
        "product_deleted": product_deleted,
        "listing_status": "DELETED",
    }
