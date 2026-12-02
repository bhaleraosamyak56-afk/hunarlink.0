"""Minimum-order-quantity enforcement, as its own router.

Why this exists as a separate module
------------------------------------
`modules/storefront/router.py` and `schemas.py` carry a pending
review-persistence change that must not be committed or modified, so the
minimum-quantity endpoints live here instead. Nothing in this file imports
from either of them.

What it adds
------------
The catalogue already exposes `min_order_qty` / `max_order_qty` per listing,
and checkout already rejects quantities outside that range. Two gaps remained:

  1. The artisan studio could not return each listing's minimum, so the
     buyer-side prompt had no number to show for studio-authored crafts.
  2. The listing update endpoint re-ran the guardrails but never wrote
     `min_order_qty` / `max_order_qty` back, so a seller could set a minimum
     once and never change it.

Both endpoints only touch `seller_product_listings`, scoped to the caller's own
profile (admins excepted). Stock is read from `warehouse_stock`, never written.

Endpoints
---------
GET   /storefront/seller/studio/quantities          -> every live listing's min/max
PATCH /storefront/seller/studio/quantities/{id}     -> set min/max on one listing
"""
from __future__ import annotations

from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.auth import AuthenticatedPrincipal, get_current_principal
from app.core.database import get_db
from app.models.core_models import SellerProductListing, SellerProfile, WarehouseStock

router = APIRouter(tags=["storefront"])

# Keep a seller's maximum inside a sane ceiling so a listing can never become
# unbuyable, and so the buyer-side stepper stays finite.
ABSOLUTE_MAX = 500


class StudioListingQuantity(BaseModel):
    listing_id: str
    title: str
    min_order_qty: int
    max_order_qty: int | None = None
    selling_price: Decimal
    currency_code: str
    listing_status: str
    stock_quantity: int | None = None


class StudioQuantitiesResponse(BaseModel):
    listings: list[StudioListingQuantity]


class StudioQuantityUpdate(BaseModel):
    """Partial on purpose: an omitted field keeps its current value."""

    min_order_qty: int | None = Field(default=None, ge=1, le=ABSOLUTE_MAX)
    max_order_qty: int | None = Field(default=None, ge=1, le=ABSOLUTE_MAX)


def _seller_or_404(db: Session, principal: AuthenticatedPrincipal) -> SellerProfile:
    seller = db.scalar(select(SellerProfile).where(SellerProfile.user_id == principal.user_id))
    if seller is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Seller profile not found.",
        )
    return seller


def _stock_for(db: Session, listing: SellerProductListing) -> int | None:
    """Units available for this listing, summed across stock rows.

    Returns None when the listing has no stock record at all, which the caller
    treats as "unknown" rather than "zero".
    """
    total = db.scalar(
        select(func.coalesce(func.sum(WarehouseStock.available_quantity), 0)).where(
            WarehouseStock.seller_listing_id == listing.id
        )
    )
    if total is None:
        return None
    has_rows = db.scalar(
        select(func.count()).select_from(WarehouseStock).where(
            WarehouseStock.seller_listing_id == listing.id
        )
    )
    return int(total) if has_rows else None


def _to_quantity(db: Session, listing: SellerProductListing) -> StudioListingQuantity:
    return StudioListingQuantity(
        listing_id=listing.id,
        title=listing.listing_title,
        min_order_qty=listing.min_order_qty or 1,
        max_order_qty=listing.max_order_qty,
        selling_price=listing.selling_price,
        currency_code=listing.currency_code,
        listing_status=listing.listing_status,
        stock_quantity=_stock_for(db, listing),
    )


@router.get("/seller/studio/quantities", response_model=StudioQuantitiesResponse)
def list_studio_quantities(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> StudioQuantitiesResponse:
    """Every non-archived listing with the minimum a buyer must order."""
    seller = _seller_or_404(db, principal)
    listings = (
        db.execute(
            select(SellerProductListing)
            .where(
                SellerProductListing.seller_profile_id == seller.id,
                SellerProductListing.listing_status != "ARCHIVED",
            )
            .order_by(SellerProductListing.created_at.desc())
        )
        .scalars()
        .all()
    )
    return StudioQuantitiesResponse(listings=[_to_quantity(db, listing) for listing in listings])


@router.patch("/seller/studio/quantities/{listing_id}", response_model=StudioListingQuantity)
def update_studio_quantity(
    listing_id: str,
    payload: StudioQuantityUpdate,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> StudioListingQuantity:
    """Set the minimum (and optionally the maximum) for one of your listings."""
    seller = _seller_or_404(db, principal)
    listing = db.scalar(select(SellerProductListing).where(SellerProductListing.id == listing_id))
    if listing is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Listing not found.")
    if listing.seller_profile_id != seller.id and not principal.is_active_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not own this listing.",
        )

    new_min = payload.min_order_qty if payload.min_order_qty is not None else (listing.min_order_qty or 1)
    new_max = payload.max_order_qty if payload.max_order_qty is not None else listing.max_order_qty

    # Cross-field rules, mirroring the seller form, so a bad pair can never
    # reach the database from any surface.
    if new_max is not None and new_max < new_min:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Maximum ({new_max}) cannot be lower than the minimum ({new_min}).",
        )
    stock = _stock_for(db, listing)
    if stock is not None and new_min > stock:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Only {stock} in stock, so the minimum cannot be {new_min}.",
        )

    listing.min_order_qty = new_min
    listing.max_order_qty = new_max
    db.commit()
    db.refresh(listing)
    return _to_quantity(db, listing)
