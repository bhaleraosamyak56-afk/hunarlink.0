"""Buyer-Trust Services: Payout Escrow, Returns/Disputes, B2B Gifting Quotes & BI Ops."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
import sys
from typing import Any
import uuid

from fastapi import HTTPException, status
from sqlalchemy import func, inspect as sa_inspect, or_, select, text
from sqlalchemy.orm import Session

from app.core.audit import record_audit_log
from app.core.auth import AuthenticatedPrincipal
from app.models.base import new_uuid, utcnow
from app.models.core_models import (
    Category,
    DealerProfile,
    DealerQuote,
    DealerQuoteItem,
    Payment,
    Payout,
    Product,
    ProductVariant,
    RetailOrder,
    RetailOrderItem,
    ReturnItem,
    ReturnRequest,
    ReturnStatusHistory,
    SellerFulfilmentGroup,
    SellerProfile,
    User,
    UserAddress,
    WholesaleBuyerProfile,
    WholesaleOrder,
    WholesaleOrderItem,
    WholesaleRFQ,
    WholesaleRfqItem,
)
from app.models.craftproof_models import CraftUnboxingVerification
from app.modules.trust.schemas import (
    AcceptQuoteIn,
    CreateDealerQuoteIn,
    CreateReturnRequestIn,
    CreateWholesaleRfqIn,
    PayoutHoldIn,
    PayoutReleaseIn,
    RetentionRunIn,
    ReturnDecisionIn,
)

OPEN_RETURN_STATUSES = {
    "REQUESTED",
    "APPROVED",
    "PICKUP_SCHEDULED",
    "RECEIVED",
    "INSPECTED",
    "REFUND_INITIATED",
}

# Returns, Cancellations & Refunds Policy, clause 2: collectors may raise a
# return within 7 calendar days of delivery. This constant is the single place
# that number lives; the policy page wording is derived from the same rule, so
# changing it here without changing the page would make the published promise
# untrue.
RETURN_WINDOW_DAYS = 7

# There is deliberately no "must be delivered" gate. Nothing in this codebase
# ever writes a DELIVERED fulfilment status (the only assignments are
# PENDING_PAYMENT and CONFIRMED, both in payments/service.py), so demanding one
# before accepting a return would make returns impossible on every real order.
# The window is therefore enforced only when `_delivery_evidence_at` can point
# at genuine post-delivery evidence, and skipped when it cannot -- too generous
# to the buyer is recoverable; wrongly refusing their claim is not.

VALID_RETURN_TRANSITIONS: dict[str, set[str]] = {
    "REQUESTED": {"APPROVED", "REJECTED", "CANCELLED"},
    "APPROVED": {"PICKUP_SCHEDULED", "RECEIVED", "CANCELLED"},
    "PICKUP_SCHEDULED": {"RECEIVED", "CANCELLED"},
    "RECEIVED": {"INSPECTED"},
    "INSPECTED": {"REFUND_INITIATED", "REJECTED", "CLOSED"},
    "REFUND_INITIATED": {"CLOSED"},
    "REJECTED": set(),
    "CLOSED": set(),
    "CANCELLED": set(),
}


def _as_utc(dt):
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _serialize_payout(db: Session, payout: Payout) -> dict[str, Any]:
    order_number = None
    open_returns = 0
    unboxing_alerts = 0

    if payout.retail_order_id:
        ro = db.scalar(select(RetailOrder).where(RetailOrder.id == payout.retail_order_id))
        order_number = ro.order_number if ro else None
        open_returns = int(
            db.scalar(
                select(func.count(ReturnRequest.id)).where(
                    ReturnRequest.retail_order_id == payout.retail_order_id,
                    ReturnRequest.return_status.in_(OPEN_RETURN_STATUSES),
                )
            )
            or 0
        )
        unboxing_alerts = int(
            db.scalar(
                select(func.count(CraftUnboxingVerification.id)).where(
                    CraftUnboxingVerification.retail_order_id == payout.retail_order_id,
                    CraftUnboxingVerification.unboxing_status != "VERIFIED_AUTHENTIC",
                )
            )
            or 0
        )
    elif payout.wholesale_order_id:
        wo = db.scalar(
            select(WholesaleOrder).where(WholesaleOrder.id == payout.wholesale_order_id)
        )
        order_number = wo.order_number if wo else None
        open_returns = int(
            db.scalar(
                select(func.count(ReturnRequest.id)).where(
                    ReturnRequest.wholesale_order_id == payout.wholesale_order_id,
                    ReturnRequest.return_status.in_(OPEN_RETURN_STATUSES),
                )
            )
            or 0
        )

    seller_name = None
    if payout.seller_profile_id:
        sp = db.scalar(
            select(SellerProfile).where(SellerProfile.id == payout.seller_profile_id)
        )
        seller_name = sp.store_name if sp else None
    elif payout.dealer_profile_id:
        dp = db.scalar(
            select(DealerProfile).where(DealerProfile.id == payout.dealer_profile_id)
        )
        seller_name = dp.dealership_name if dp else None

    return {
        "payout_id": payout.id,
        "payout_reference": payout.payout_reference,
        "recipient_type": payout.recipient_type,
        "recipient_user_id": payout.recipient_user_id,
        "seller_profile_id": payout.seller_profile_id,
        "dealer_profile_id": payout.dealer_profile_id,
        "recipient_name": seller_name,
        "retail_order_id": payout.retail_order_id,
        "wholesale_order_id": payout.wholesale_order_id,
        "order_number": order_number,
        "gross_amount": float(payout.gross_amount),
        "platform_fee_amount": float(payout.platform_fee_amount),
        "tax_withheld_amount": float(payout.tax_withheld_amount),
        "net_payout_amount": float(payout.net_payout_amount),
        "currency_code": payout.currency_code,
        "payout_status": payout.payout_status,
        "settlement_reference": payout.settlement_reference,
        "settled_at": payout.settled_at.isoformat() if payout.settled_at else None,
        "open_return_count": open_returns,
        "unboxing_alert_count": unboxing_alerts,
        "escrow_blocked": open_returns > 0 or unboxing_alerts > 0,
        "created_at": payout.created_at.isoformat() if payout.created_at else None,
        "updated_at": payout.updated_at.isoformat() if payout.updated_at else None,
    }


def list_seller_payouts(db: Session, *, principal: AuthenticatedPrincipal) -> list[dict[str, Any]]:
    rows = list(
        db.scalars(
            select(Payout)
            .where(Payout.recipient_user_id == principal.user_id)
            .order_by(Payout.created_at.desc())
        ).all()
    )
    return [_serialize_payout(db, p) for p in rows]


def list_admin_payouts(
    db: Session, *, payout_status: str | None = None
) -> list[dict[str, Any]]:
    stmt = select(Payout).order_by(Payout.created_at.desc())
    if payout_status:
        stmt = stmt.where(Payout.payout_status == payout_status.strip().upper())
    rows = list(db.scalars(stmt.limit(100)).all())
    return [_serialize_payout(db, p) for p in rows]


def hold_payout_escrow(
    db: Session,
    *,
    payout_id: str,
    payload: PayoutHoldIn,
    principal: AuthenticatedPrincipal,
    correlation_id: str,
) -> dict[str, Any]:
    payout = db.scalar(select(Payout).where(Payout.id == payout_id))
    if payout is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payout not found.")
    if payout.payout_status in ("SETTLED", "CANCELLED"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot place a {payout.payout_status} payout on hold.",
        )
    prev = payout.payout_status
    payout.payout_status = "ON_HOLD"
    record_audit_log(
        db,
        actor_user_id=principal.user_id,
        actor_role="ADMIN",
        action="payout.escrow.hold",
        target_type="payouts",
        target_id=payout.id,
        reason=payload.reason,
        previous_values={"payout_status": prev},
        new_values={"payout_status": "ON_HOLD"},
        correlation_id=correlation_id or str(uuid.uuid4()),
    )
    db.commit()
    db.refresh(payout)
    return _serialize_payout(db, payout)


def release_payout_escrow(
    db: Session,
    *,
    payout_id: str,
    payload: PayoutReleaseIn,
    principal: AuthenticatedPrincipal,
    correlation_id: str,
) -> dict[str, Any]:
    payout = db.scalar(select(Payout).where(Payout.id == payout_id))
    if payout is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payout not found.")
    if payout.payout_status in ("SETTLED", "CANCELLED"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Payout is already {payout.payout_status}.",
        )

    serialized = _serialize_payout(db, payout)
    if serialized["escrow_blocked"]:
        if not payload.force_override:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "Payout is held in escrow because of an open return request or "
                    "unresolved CraftProof unboxing discrepancy."
                ),
            )
        if not payload.reason or len(payload.reason.strip()) < 10:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Admin override requires a reason of at least 10 characters.",
            )

    prev = payout.payout_status
    if payload.settle_immediately:
        payout.payout_status = "SETTLED"
        payout.settled_at = utcnow()
        payout.settlement_reference = (
            payload.settlement_reference.strip()
            if payload.settlement_reference and payload.settlement_reference.strip()
            else f"HL-SET-{uuid.uuid4().hex[:10].upper()}"
        )
    else:
        payout.payout_status = "APPROVED"

    record_audit_log(
        db,
        actor_user_id=principal.user_id,
        actor_role="ADMIN",
        action="payout.escrow.release",
        target_type="payouts",
        target_id=payout.id,
        reason=payload.reason or "Escrow release approved by admin",
        previous_values={"payout_status": prev},
        new_values={
            "payout_status": payout.payout_status,
            "settlement_reference": payout.settlement_reference,
            "force_override": bool(payload.force_override),
        },
        correlation_id=correlation_id or str(uuid.uuid4()),
    )
    db.commit()
    db.refresh(payout)
    return _serialize_payout(db, payout)


def _serialize_return_request(db: Session, req: ReturnRequest) -> dict[str, Any]:
    order = (
        db.scalar(select(RetailOrder).where(RetailOrder.id == req.retail_order_id))
        if req.retail_order_id
        else None
    )
    items = list(
        db.scalars(select(ReturnItem).where(ReturnItem.return_request_id == req.id)).all()
    )
    history = list(
        db.scalars(
            select(ReturnStatusHistory)
            .where(ReturnStatusHistory.return_request_id == req.id)
            .order_by(ReturnStatusHistory.created_at.asc())
        ).all()
    )
    return {
        "return_id": req.id,
        "return_number": req.return_number,
        "order_scope": req.order_scope,
        "retail_order_id": req.retail_order_id,
        "order_number": order.order_number if order else None,
        "seller_fulfilment_group_id": req.seller_fulfilment_group_id,
        "payment_id": req.payment_id,
        "requested_by_user_id": req.requested_by_user_id,
        "reason_code": req.reason_code,
        "reason_details": req.reason_details,
        "return_status": req.return_status,
        "requested_refund_amount": (
            float(req.requested_refund_amount) if req.requested_refund_amount is not None else None
        ),
        "currency_code": req.currency_code,
        "items": [
            {
                "return_item_id": it.id,
                "retail_order_item_id": it.retail_order_item_id,
                "return_quantity": float(it.return_quantity),
                "item_condition": it.item_condition,
                "restock_approved": bool(it.restock_approved),
            }
            for it in items
        ],
        "status_history": [
            {
                "history_id": h.id,
                "from_status": h.from_status,
                "to_status": h.to_status,
                "actor_user_id": h.actor_user_id,
                "notes": h.notes,
                "created_at": h.created_at.isoformat() if h.created_at else None,
            }
            for h in history
        ],
        "created_at": req.created_at.isoformat() if req.created_at else None,
        "updated_at": req.updated_at.isoformat() if req.updated_at else None,
    }


def _delivery_evidence_at(db: Session, *, order: RetailOrder) -> datetime | None:
    """When did this order demonstrably reach the buyer, if that is knowable?

    Returns None when there is no trustworthy delivery signal, and callers must
    read that as "do not enforce the window" rather than "delivered now". The
    distinction matters: this marketplace has no carrier integration, so most
    orders have no delivery event at all, and guessing one would close the
    window on orders that are still being woven.

    There is no `retail_orders.delivered_at` and no shipment model. The SQL
    schema sketch carries a `shipments` table with `delivered_at`, but no
    migration ever created it, so a migrated database does not have one and
    nothing writes to it. That leaves two real signals:

    1. A CraftProof unboxing scan against this order. Unboxing is post-delivery
       by definition -- the parcel is physically in the buyer's hands -- and it
       is the one buyer-driven event already migrated (0010).
    2. A `DELIVERED` fulfilment status on the order or one of its seller
       fulfilment groups. Nothing in this codebase writes that value today, but
       an admin panel or importer may, and if so it is better evidence than
       nothing. Such a row carries no per-status timestamp, so `confirmed_at`
       is used as the bound, which still under-states how recent the delivery
       was and therefore errs toward the buyer.
    """
    unboxed_at = db.scalar(
        select(func.max(CraftUnboxingVerification.verified_at)).where(
            CraftUnboxingVerification.retail_order_id == order.id
        )
    )
    if unboxed_at is not None:
        return _as_utc(unboxed_at)

    delivered_group = db.scalar(
        select(SellerFulfilmentGroup.id).where(
            SellerFulfilmentGroup.retail_order_id == order.id,
            SellerFulfilmentGroup.fulfilment_status == "DELIVERED",
        )
    )
    if order.fulfilment_status == "DELIVERED" or delivered_group is not None:
        return _as_utc(order.confirmed_at or order.created_at)

    return None


def create_return_request(
    db: Session,
    *,
    principal: AuthenticatedPrincipal,
    payload: CreateReturnRequestIn,
    correlation_id: str,
) -> dict[str, Any]:
    order = db.scalar(select(RetailOrder).where(RetailOrder.id == payload.retail_order_id))
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Retail order not found.")
    if order.customer_user_id != principal.user_id and not principal.is_active_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only request returns for your own orders.",
        )
    if order.fulfilment_status == "CANCELLED":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cancelled orders cannot be returned.",
        )

    # Policy clause 2: 7 calendar days from delivery. Admins are exempt because
    # they adjudicate claims that arrive late through support channels.
    if not principal.is_active_admin:
        delivered_at = _delivery_evidence_at(db, order=order)
        if delivered_at is not None:
            # Both sides go through the module's existing `_as_utc`, so the
            # comparison is aware-vs-aware and cannot raise on a naive
            # `utcnow()` against an aware DB timestamp.
            deadline = delivered_at + timedelta(days=RETURN_WINDOW_DAYS)
            if _as_utc(utcnow()) > deadline:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=(
                        f"The {RETURN_WINDOW_DAYS}-day return window for this order "
                        f"closed on {deadline.date().isoformat()}. Please contact "
                        "support if you believe this needs review."
                    ),
                )

    existing_open = db.scalar(
        select(ReturnRequest.id).where(
            ReturnRequest.retail_order_id == order.id,
            ReturnRequest.return_status.in_(OPEN_RETURN_STATUSES),
        )
    )
    if existing_open is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An active return request already exists for this order.",
        )

    order_items = list(
        db.scalars(
            select(RetailOrderItem).where(RetailOrderItem.retail_order_id == order.id)
        ).all()
    )
    if not order_items:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Order has no items available for return.",
        )
    items_by_id = {it.id: it for it in order_items}

    if payload.requested_refund_amount is not None and payload.requested_refund_amount > Decimal(order.total_amount):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Requested refund amount cannot exceed order total.",
        )

    payment = db.scalar(
        select(Payment)
        .where(Payment.retail_order_id == order.id)
        .order_by(Payment.created_at.desc())
    )
    sfg = db.scalar(
        select(SellerFulfilmentGroup).where(
            SellerFulfilmentGroup.retail_order_id == order.id
        )
    )

    refund_amount = (
        payload.requested_refund_amount.quantize(Decimal("0.01"))
        if payload.requested_refund_amount is not None
        else Decimal(order.total_amount).quantize(Decimal("0.01"))
    )

    ret = ReturnRequest(
        id=new_uuid(),
        return_number=f"RET-{uuid.uuid4().hex[:8].upper()}",
        order_scope="RETAIL_ORDER",
        retail_order_id=order.id,
        seller_fulfilment_group_id=sfg.id if sfg else None,
        payment_id=payment.id if payment else None,
        requested_by_user_id=principal.user_id,
        reason_code=payload.reason_code,
        reason_details=payload.reason_details.strip(),
        return_status="REQUESTED",
        requested_refund_amount=refund_amount,
        currency_code=order.currency_code or "INR",
    )
    db.add(ret)
    db.flush()

    if payload.items:
        for req_item in payload.items:
            if req_item.retail_order_item_id:
                matched = items_by_id.get(req_item.retail_order_item_id)
                if matched is None:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="Referenced order item does not belong to this order.",
                    )
                if req_item.return_quantity > Decimal(matched.quantity):
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Return quantity exceeds purchased item quantity.",
                    )
                target_item_id = matched.id
            else:
                target_item_id = order_items[0].id
            db.add(
                ReturnItem(
                    id=new_uuid(),
                    return_request_id=ret.id,
                    retail_order_item_id=target_item_id,
                    return_quantity=req_item.return_quantity,
                    item_condition=req_item.item_condition,
                    restock_approved=False,
                )
            )
    else:
        for oi in order_items:
            db.add(
                ReturnItem(
                    id=new_uuid(),
                    return_request_id=ret.id,
                    retail_order_item_id=oi.id,
                    return_quantity=Decimal(oi.quantity).quantize(Decimal("0.001")),
                    item_condition="OPENED_GOOD",
                    restock_approved=False,
                )
            )

    db.add(
        ReturnStatusHistory(
            id=new_uuid(),
            return_request_id=ret.id,
            from_status=None,
            to_status="REQUESTED",
            actor_user_id=principal.user_id,
            notes=f"Return requested ({payload.reason_code})",
        )
    )

    # Automatically freeze non-settled payouts in escrow while return is open
    for payout in db.scalars(select(Payout).where(Payout.retail_order_id == order.id)).all():
        if payout.payout_status not in ("SETTLED", "CANCELLED"):
            payout.payout_status = "ON_HOLD"

    record_audit_log(
        db,
        actor_user_id=principal.user_id,
        actor_role="ADMIN" if principal.is_active_admin else "CUSTOMER",
        action="return_request.created",
        target_type="return_requests",
        target_id=ret.id,
        new_values={
            "return_number": ret.return_number,
            "retail_order_id": order.id,
            "reason_code": payload.reason_code,
            "requested_refund_amount": str(refund_amount),
        },
        correlation_id=correlation_id or str(uuid.uuid4()),
    )

    db.commit()
    db.refresh(ret)
    return _serialize_return_request(db, ret)


def list_my_returns(db: Session, *, principal: AuthenticatedPrincipal) -> list[dict[str, Any]]:
    rows = list(
        db.scalars(
            select(ReturnRequest)
            .where(ReturnRequest.requested_by_user_id == principal.user_id)
            .order_by(ReturnRequest.created_at.desc())
        ).all()
    )
    return [_serialize_return_request(db, r) for r in rows]


def list_seller_returns(db: Session, *, principal: AuthenticatedPrincipal) -> list[dict[str, Any]]:
    seller = db.scalar(
        select(SellerProfile).where(SellerProfile.user_id == principal.user_id)
    )
    if seller is None:
        return []
    sfg_ids = list(
        db.scalars(
            select(SellerFulfilmentGroup.id).where(
                SellerFulfilmentGroup.seller_profile_id == seller.id
            )
        ).all()
    )
    if not sfg_ids:
        return []
    rows = list(
        db.scalars(
            select(ReturnRequest)
            .where(ReturnRequest.seller_fulfilment_group_id.in_(sfg_ids))
            .order_by(ReturnRequest.created_at.desc())
        ).all()
    )
    return [_serialize_return_request(db, r) for r in rows]


def list_admin_returns(db: Session) -> list[dict[str, Any]]:
    rows = list(
        db.scalars(
            select(ReturnRequest).order_by(ReturnRequest.created_at.desc()).limit(100)
        ).all()
    )
    return [_serialize_return_request(db, r) for r in rows]


def decide_return_request(
    db: Session,
    *,
    return_id: str,
    principal: AuthenticatedPrincipal,
    payload: ReturnDecisionIn,
    correlation_id: str,
) -> dict[str, Any]:
    ret = db.scalar(select(ReturnRequest).where(ReturnRequest.id == return_id))
    if ret is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Return request not found.")

    is_admin = principal.is_active_admin
    is_buyer_owner = ret.requested_by_user_id == principal.user_id
    is_assigned_seller = False
    if ret.seller_fulfilment_group_id:
        sfg = db.scalar(
            select(SellerFulfilmentGroup).where(
                SellerFulfilmentGroup.id == ret.seller_fulfilment_group_id
            )
        )
        if sfg is not None:
            seller = db.scalar(
                select(SellerProfile).where(
                    SellerProfile.id == sfg.seller_profile_id,
                    SellerProfile.user_id == principal.user_id,
                )
            )
            is_assigned_seller = seller is not None

    if not is_admin:
        if is_buyer_owner and payload.target_status == "CANCELLED" and ret.return_status == "REQUESTED":
            pass
        elif is_assigned_seller and payload.target_status in {
            "APPROVED",
            "PICKUP_SCHEDULED",
            "RECEIVED",
            "INSPECTED",
        }:
            pass
        else:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions for this return workflow transition.",
            )

    allowed_next = VALID_RETURN_TRANSITIONS.get(ret.return_status, set())
    if payload.target_status not in allowed_next:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Invalid return transition from {ret.return_status} to {payload.target_status}.",
        )

    prev = ret.return_status
    ret.return_status = payload.target_status
    if payload.restock_approved is not None:
        for ri in db.scalars(
            select(ReturnItem).where(ReturnItem.return_request_id == ret.id)
        ).all():
            ri.restock_approved = bool(payload.restock_approved)

    db.add(
        ReturnStatusHistory(
            id=new_uuid(),
            return_request_id=ret.id,
            from_status=prev,
            to_status=payload.target_status,
            actor_user_id=principal.user_id,
            notes=payload.notes.strip()[:1000],
        )
    )
    record_audit_log(
        db,
        actor_user_id=principal.user_id,
        actor_role="ADMIN" if is_admin else ("DIRECT_SELLER" if is_assigned_seller else "CUSTOMER"),
        action="return_request.transition",
        target_type="return_requests",
        target_id=ret.id,
        reason=payload.notes,
        previous_values={"return_status": prev},
        new_values={"return_status": payload.target_status},
        correlation_id=correlation_id or str(uuid.uuid4()),
    )
    db.commit()
    db.refresh(ret)
    return _serialize_return_request(db, ret)


def _resolve_rfq_category_id(db: Session, item_in) -> str:
    if item_in.category_id:
        cat = db.scalar(select(Category).where(Category.id == item_in.category_id))
        if cat is not None:
            return cat.id
    if item_in.category_slug:
        cat = db.scalar(select(Category).where(Category.slug == item_in.category_slug.strip()))
        if cat is not None:
            return cat.id
    if item_in.product_id:
        prod = db.scalar(select(Product).where(Product.id == item_in.product_id))
        if prod is not None:
            return prod.category_id
    if item_in.product_variant_id:
        pv = db.scalar(select(ProductVariant).where(ProductVariant.id == item_in.product_variant_id))
        if pv is not None:
            prod = db.scalar(select(Product).where(Product.id == pv.product_id))
            if prod is not None:
                return prod.category_id
    fallback_cat = db.scalar(select(Category).where(Category.is_active == True).limit(1))  # noqa: E712
    if fallback_cat is not None:
        return fallback_cat.id
    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="No active product category found for RFQ item.",
    )


def _serialize_rfq(db: Session, rfq: WholesaleRFQ) -> dict[str, Any]:
    items = list(
        db.scalars(
            select(WholesaleRfqItem).where(WholesaleRfqItem.wholesale_rfq_id == rfq.id)
        ).all()
    )
    quotes = list(
        db.scalars(
            select(DealerQuote)
            .where(DealerQuote.wholesale_rfq_id == rfq.id)
            .order_by(DealerQuote.created_at.desc())
        ).all()
    )
    serialized_quotes = []
    for q in quotes:
        dealer = db.scalar(select(DealerProfile).where(DealerProfile.id == q.dealer_profile_id))
        q_items = list(
            db.scalars(select(DealerQuoteItem).where(DealerQuoteItem.dealer_quote_id == q.id)).all()
        )
        linked_order = db.scalar(
            select(WholesaleOrder).where(WholesaleOrder.dealer_quote_id == q.id)
        )
        serialized_quotes.append(
            {
                "quote_id": q.id,
                "quote_number": q.quote_number,
                "dealer_profile_id": q.dealer_profile_id,
                "dealership_name": dealer.dealership_name if dealer else None,
                "currency_code": q.currency_code,
                "subtotal_amount": float(q.subtotal_amount),
                "discount_amount": float(q.discount_amount),
                "tax_amount": float(q.tax_amount),
                "shipping_fee": float(q.shipping_fee),
                "total_amount": float(q.total_amount),
                "lead_time_days": int(q.lead_time_days),
                "valid_until": q.valid_until.isoformat() if q.valid_until else None,
                "quote_status": q.quote_status,
                "terms_notes": q.terms_notes,
                "accepted_at": q.accepted_at.isoformat() if q.accepted_at else None,
                "wholesale_order_id": linked_order.id if linked_order else None,
                "wholesale_order_number": linked_order.order_number if linked_order else None,
                "items": [
                    {
                        "quote_item_id": qi.id,
                        "wholesale_rfq_item_id": qi.wholesale_rfq_item_id,
                        "product_variant_id": qi.product_variant_id,
                        "item_title_snapshot": qi.item_title_snapshot,
                        "quoted_quantity": float(qi.quoted_quantity),
                        "unit_price": float(qi.unit_price),
                        "tax_amount": float(qi.tax_amount),
                        "line_total": float(qi.line_total),
                    }
                    for qi in q_items
                ],
            }
        )

    return {
        "rfq_id": rfq.id,
        "rfq_number": rfq.rfq_number,
        "buyer_user_id": rfq.buyer_user_id,
        "wholesale_buyer_profile_id": rfq.wholesale_buyer_profile_id,
        "title": rfq.title,
        "requirements_notes": rfq.requirements_notes,
        "target_delivery_date": (
            rfq.target_delivery_date.isoformat() if rfq.target_delivery_date else None
        ),
        "currency_code": rfq.currency_code,
        "rfq_status": rfq.rfq_status,
        "expires_at": rfq.expires_at.isoformat() if rfq.expires_at else None,
        "created_at": rfq.created_at.isoformat() if rfq.created_at else None,
        "items": [
            {
                "rfq_item_id": ri.id,
                "category_id": ri.category_id,
                "product_id": ri.product_id,
                "product_variant_id": ri.product_variant_id,
                "item_description": ri.item_description,
                "requested_quantity": float(ri.requested_quantity),
                "unit_of_measure": ri.unit_of_measure,
                "target_unit_price": (
                    float(ri.target_unit_price) if ri.target_unit_price is not None else None
                ),
                "requires_gi_verified": bool(ri.requires_gi_verified),
            }
            for ri in items
        ],
        "quotes": serialized_quotes,
    }


def create_b2b_rfq(
    db: Session,
    *,
    principal: AuthenticatedPrincipal,
    payload: CreateWholesaleRfqIn,
    correlation_id: str,
) -> dict[str, Any]:
    buyer_profile = db.scalar(
        select(WholesaleBuyerProfile).where(WholesaleBuyerProfile.user_id == principal.user_id)
    )
    if buyer_profile is None:
        user = db.scalar(select(User).where(User.id == principal.user_id))
        company_name = (
            (payload.company_name or "").strip()
            or (f"{user.display_name} Procurement" if user and user.display_name else "Corporate Gifting Buyer")
        )
        buyer_profile = WholesaleBuyerProfile(
            id=new_uuid(),
            user_id=principal.user_id,
            company_name=company_name[:200],
            business_city=(payload.business_city or "New Delhi").strip()[:100],
            business_state=(payload.business_state or "Delhi").strip()[:100],
            profile_status="ACTIVE",
            verification_status="APPROVED",
        )
        db.add(buyer_profile)
        db.flush()

    now = utcnow()
    rfq = WholesaleRFQ(
        id=new_uuid(),
        rfq_number=f"RFQ-{uuid.uuid4().hex[:8].upper()}",
        wholesale_buyer_profile_id=buyer_profile.id,
        buyer_user_id=principal.user_id,
        title=payload.title.strip(),
        requirements_notes=payload.requirements_notes.strip() if payload.requirements_notes else None,
        target_delivery_date=payload.target_delivery_date,
        currency_code="INR",
        rfq_status="OPEN",
        expires_at=now + timedelta(days=payload.expires_in_days),
    )
    db.add(rfq)
    db.flush()

    for line in payload.items:
        cat_id = _resolve_rfq_category_id(db, line)
        db.add(
            WholesaleRfqItem(
                id=new_uuid(),
                wholesale_rfq_id=rfq.id,
                category_id=cat_id,
                product_id=line.product_id,
                product_variant_id=line.product_variant_id,
                item_description=line.item_description.strip(),
                requested_quantity=line.requested_quantity.quantize(Decimal("0.001")),
                unit_of_measure=line.unit_of_measure.strip().upper(),
                target_unit_price=(
                    line.target_unit_price.quantize(Decimal("0.01"))
                    if line.target_unit_price is not None
                    else None
                ),
                requires_gi_verified=bool(line.requires_gi_verified),
            )
        )

    record_audit_log(
        db,
        actor_user_id=principal.user_id,
        actor_role="ADMIN" if principal.is_active_admin else "CUSTOMER",
        action="b2b.rfq.created",
        target_type="wholesale_rfqs",
        target_id=rfq.id,
        new_values={"rfq_number": rfq.rfq_number, "item_count": len(payload.items)},
        correlation_id=correlation_id or str(uuid.uuid4()),
    )
    db.commit()
    db.refresh(rfq)
    return _serialize_rfq(db, rfq)


def list_b2b_rfqs(db: Session, *, principal: AuthenticatedPrincipal) -> list[dict[str, Any]]:
    is_dealer = principal.has_role("DEALER")
    stmt = select(WholesaleRFQ).order_by(WholesaleRFQ.created_at.desc())
    if not principal.is_active_admin:
        if is_dealer:
            stmt = stmt.where(
                or_(
                    WholesaleRFQ.buyer_user_id == principal.user_id,
                    WholesaleRFQ.rfq_status.in_(("OPEN", "QUOTES_RECEIVED")),
                )
            )
        else:
            stmt = stmt.where(WholesaleRFQ.buyer_user_id == principal.user_id)
    rows = list(db.scalars(stmt.limit(100)).all())
    return [_serialize_rfq(db, r) for r in rows]


def submit_dealer_quote(
    db: Session,
    *,
    rfq_id: str,
    principal: AuthenticatedPrincipal,
    payload: CreateDealerQuoteIn,
    correlation_id: str,
) -> dict[str, Any]:
    rfq = db.scalar(select(WholesaleRFQ).where(WholesaleRFQ.id == rfq_id))
    if rfq is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Wholesale RFQ not found.")
    if rfq.rfq_status not in ("DRAFT", "OPEN", "QUOTES_RECEIVED"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot submit a quote for RFQ in status {rfq.rfq_status}.",
        )

    dealer: DealerProfile | None = None
    if payload.dealer_profile_id and principal.is_active_admin:
        dealer = db.scalar(
            select(DealerProfile).where(DealerProfile.id == payload.dealer_profile_id)
        )
    else:
        dealer = db.scalar(
            select(DealerProfile).where(DealerProfile.user_id == principal.user_id)
        )
    if dealer is None or dealer.profile_status != "ACTIVE" or dealer.verification_status != "APPROVED":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="An active, approved Dealer profile is required to submit B2B quotes.",
        )

    subtotal = Decimal("0.00")
    line_records: list[DealerQuoteItem] = []
    quote_id = new_uuid()
    for line in payload.items:
        variant = db.scalar(
            select(ProductVariant).where(ProductVariant.id == line.product_variant_id)
        )
        if variant is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Product variant {line.product_variant_id} not found.",
            )
        line_total = (line.quoted_quantity * line.unit_price + line.tax_amount).quantize(
            Decimal("0.01")
        )
        subtotal += (line.quoted_quantity * line.unit_price).quantize(Decimal("0.01"))
        line_records.append(
            DealerQuoteItem(
                id=new_uuid(),
                dealer_quote_id=quote_id,
                wholesale_rfq_item_id=line.wholesale_rfq_item_id,
                dealer_wholesale_listing_id=line.dealer_wholesale_listing_id,
                product_variant_id=variant.id,
                item_title_snapshot=line.item_title_snapshot.strip(),
                quoted_quantity=line.quoted_quantity.quantize(Decimal("0.001")),
                unit_price=line.unit_price.quantize(Decimal("0.01")),
                tax_amount=line.tax_amount.quantize(Decimal("0.01")),
                line_total=line_total,
                currency_code="INR",
            )
        )

    total = (
        subtotal - payload.discount_amount + payload.tax_amount + payload.shipping_fee
    ).quantize(Decimal("0.01"))
    if total <= Decimal("0.00"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Quoted total amount must be greater than zero.",
        )

    quote = DealerQuote(
        id=quote_id,
        quote_number=f"QT-{uuid.uuid4().hex[:8].upper()}",
        wholesale_rfq_id=rfq.id,
        dealer_profile_id=dealer.id,
        submitted_by_user_id=principal.user_id,
        currency_code="INR",
        subtotal_amount=subtotal,
        discount_amount=payload.discount_amount.quantize(Decimal("0.01")),
        tax_amount=payload.tax_amount.quantize(Decimal("0.01")),
        shipping_fee=payload.shipping_fee.quantize(Decimal("0.01")),
        total_amount=total,
        lead_time_days=payload.lead_time_days,
        valid_until=utcnow() + timedelta(days=payload.valid_until_days),
        quote_status="SUBMITTED",
        terms_notes=payload.terms_notes.strip() if payload.terms_notes else None,
    )
    db.add(quote)
    db.flush()
    for qi in line_records:
        db.add(qi)

    if rfq.rfq_status in ("DRAFT", "OPEN"):
        rfq.rfq_status = "QUOTES_RECEIVED"

    record_audit_log(
        db,
        actor_user_id=principal.user_id,
        actor_role="ADMIN" if principal.is_active_admin else "DEALER",
        action="b2b.quote.submitted",
        target_type="dealer_quotes",
        target_id=quote.id,
        new_values={
            "quote_number": quote.quote_number,
            "wholesale_rfq_id": rfq.id,
            "total_amount": str(total),
        },
        correlation_id=correlation_id or str(uuid.uuid4()),
    )
    db.commit()
    return _serialize_rfq(db, rfq)


def accept_dealer_quote(
    db: Session,
    *,
    quote_id: str,
    principal: AuthenticatedPrincipal,
    payload: AcceptQuoteIn,
    correlation_id: str,
) -> dict[str, Any]:
    quote = db.scalar(select(DealerQuote).where(DealerQuote.id == quote_id))
    if quote is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dealer quote not found.")
    rfq = db.scalar(select(WholesaleRFQ).where(WholesaleRFQ.id == quote.wholesale_rfq_id))
    if rfq is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Linked RFQ not found.")
    if rfq.buyer_user_id != principal.user_id and not principal.is_active_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the RFQ owner buyer can accept this quote.",
        )
    if quote.quote_status != "SUBMITTED":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Quote cannot be accepted from status {quote.quote_status}.",
        )
    if _as_utc(quote.valid_until) <= _as_utc(utcnow()):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Dealer quote has expired.",
        )

    existing_order = db.scalar(
        select(WholesaleOrder).where(WholesaleOrder.dealer_quote_id == quote.id)
    )
    if existing_order is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A wholesale order has already been created for this quote.",
        )

    address_snapshot = payload.shipping_address
    if not address_snapshot and payload.shipping_address_id:
        addr = db.scalar(
            select(UserAddress).where(
                UserAddress.id == payload.shipping_address_id,
                UserAddress.user_id == rfq.buyer_user_id,
            )
        )
        if addr is not None:
            address_snapshot = {
                "recipient_name": addr.recipient_name,
                "phone": addr.phone,
                "line1": addr.line1,
                "city": addr.city,
                "state_province": addr.state_province,
                "postal_code": addr.postal_code,
            }
    if not address_snapshot:
        address_snapshot = {"city": "New Delhi", "state_province": "Delhi", "postal_code": "110001"}

    # Step 1: Transition quote_status -> ACCEPTED before inserting WholesaleOrder
    # (required by MySQL 8.4 trigger trg_wholesale_orders_validate_quote!)
    now = utcnow()
    quote.quote_status = "ACCEPTED"
    quote.accepted_at = now
    db.flush()

    quote_items = list(
        db.scalars(select(DealerQuoteItem).where(DealerQuoteItem.dealer_quote_id == quote.id)).all()
    )
    if not quote_items:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot convert a quote with no line items into a wholesale order.",
        )

    ws_order = WholesaleOrder(
        id=new_uuid(),
        order_number=f"HL-WS-{uuid.uuid4().hex[:8].upper()}",
        wholesale_buyer_profile_id=rfq.wholesale_buyer_profile_id,
        buyer_user_id=rfq.buyer_user_id,
        dealer_profile_id=quote.dealer_profile_id,
        order_source="ACCEPTED_RFQ_QUOTE",
        wholesale_rfq_id=rfq.id,
        dealer_quote_id=quote.id,
        shipping_address_snapshot_json=address_snapshot,
        currency_code=quote.currency_code,
        subtotal_amount=quote.subtotal_amount,
        discount_amount=quote.discount_amount,
        tax_amount=quote.tax_amount,
        shipping_fee=quote.shipping_fee,
        total_amount=quote.total_amount,
        payment_method=payload.payment_method,
        payment_status="PENDING" if payload.payment_method != "COD" else "COD_PENDING",
        fulfilment_status="PENDING_PAYMENT" if payload.payment_method != "COD" else "CONFIRMED",
    )
    db.add(ws_order)
    db.flush()

    for qi in quote_items:
        variant = db.scalar(select(ProductVariant).where(ProductVariant.id == qi.product_variant_id))
        if variant is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quoted variant missing.")
        db.add(
            WholesaleOrderItem(
                id=new_uuid(),
                wholesale_order_id=ws_order.id,
                dealer_wholesale_listing_id=qi.dealer_wholesale_listing_id,
                product_id=variant.product_id,
                product_variant_id=variant.id,
                product_name_snapshot=qi.item_title_snapshot,
                sku_snapshot=variant.variant_sku,
                quantity=qi.quoted_quantity,
                unit_price_snapshot=qi.unit_price,
                line_total_amount=qi.line_total,
                currency_code=quote.currency_code,
            )
        )

    rfq.rfq_status = "QUOTE_ACCEPTED"
    for other in db.scalars(
        select(DealerQuote).where(
            DealerQuote.wholesale_rfq_id == rfq.id,
            DealerQuote.id != quote.id,
            DealerQuote.quote_status == "SUBMITTED",
        )
    ).all():
        other.quote_status = "REJECTED"

    record_audit_log(
        db,
        actor_user_id=principal.user_id,
        actor_role="ADMIN" if principal.is_active_admin else "CUSTOMER",
        action="b2b.quote.accepted",
        target_type="wholesale_orders",
        target_id=ws_order.id,
        new_values={
            "quote_id": quote.id,
            "wholesale_rfq_id": rfq.id,
            "order_number": ws_order.order_number,
            "total_amount": str(ws_order.total_amount),
        },
        correlation_id=correlation_id or str(uuid.uuid4()),
    )
    db.commit()
    db.refresh(ws_order)
    return {
        "wholesale_order_id": ws_order.id,
        "order_number": ws_order.order_number,
        "quote_id": quote.id,
        "quote_status": quote.quote_status,
        "wholesale_rfq_id": rfq.id,
        "rfq_status": rfq.rfq_status,
        "total_amount": float(ws_order.total_amount),
        "currency_code": ws_order.currency_code,
        "payment_status": ws_order.payment_status,
        "fulfilment_status": ws_order.fulfilment_status,
    }


def list_b2b_orders(db: Session, *, principal: AuthenticatedPrincipal) -> list[dict[str, Any]]:
    stmt = select(WholesaleOrder).order_by(WholesaleOrder.created_at.desc())
    if not principal.is_active_admin:
        dealer = db.scalar(
            select(DealerProfile).where(DealerProfile.user_id == principal.user_id)
        )
        if dealer is not None:
            stmt = stmt.where(
                or_(
                    WholesaleOrder.buyer_user_id == principal.user_id,
                    WholesaleOrder.dealer_profile_id == dealer.id,
                )
            )
        else:
            stmt = stmt.where(WholesaleOrder.buyer_user_id == principal.user_id)
    orders = list(db.scalars(stmt.limit(100)).all())
    return [
        {
            "wholesale_order_id": o.id,
            "order_number": o.order_number,
            "order_source": o.order_source,
            "wholesale_rfq_id": o.wholesale_rfq_id,
            "dealer_quote_id": o.dealer_quote_id,
            "total_amount": float(o.total_amount),
            "currency_code": o.currency_code,
            "payment_method": o.payment_method,
            "payment_status": o.payment_status,
            "fulfilment_status": o.fulfilment_status,
            "created_at": o.created_at.isoformat() if o.created_at else None,
        }
        for o in orders
    ]


def get_admin_analytics_summary(db: Session) -> dict[str, Any]:
    retail_orders_total = int(db.scalar(select(func.count(RetailOrder.id))) or 0)
    wholesale_orders_total = int(db.scalar(select(func.count(WholesaleOrder.id))) or 0)
    captured_gmv = db.scalar(
        select(func.coalesce(func.sum(Payment.captured_amount), 0)).where(
            Payment.payment_status.in_(("CAPTURED", "PARTIALLY_REFUNDED", "REFUNDED"))
        )
    )
    payout_held_amount = db.scalar(
        select(func.coalesce(func.sum(Payout.net_payout_amount), 0)).where(
            Payout.payout_status == "ON_HOLD"
        )
    )
    payout_settled_amount = db.scalar(
        select(func.coalesce(func.sum(Payout.net_payout_amount), 0)).where(
            Payout.payout_status == "SETTLED"
        )
    )
    open_returns_count = int(
        db.scalar(
            select(func.count(ReturnRequest.id)).where(
                ReturnRequest.return_status.in_(OPEN_RETURN_STATUSES)
            )
        )
        or 0
    )
    unboxing_total = int(db.scalar(select(func.count(CraftUnboxingVerification.id))) or 0)
    unboxing_authentic = int(
        db.scalar(
            select(func.count(CraftUnboxingVerification.id)).where(
                CraftUnboxingVerification.unboxing_status == "VERIFIED_AUTHENTIC"
            )
        )
        or 0
    )
    rfqs_total = int(db.scalar(select(func.count(WholesaleRFQ.id))) or 0)
    quotes_accepted = int(
        db.scalar(
            select(func.count(DealerQuote.id)).where(
                DealerQuote.quote_status.in_(("ACCEPTED", "CONVERTED_TO_ORDER"))
            )
        )
        or 0
    )

    view_rows_count = None
    try:
        insp = sa_inspect(db.connection())
        if "vw_order_payments_summary" in insp.get_view_names():
            view_rows_count = int(
                db.scalar(text("SELECT COUNT(*) FROM vw_order_payments_summary")) or 0
            )
    except Exception:
        view_rows_count = None

    return {
        "retail_orders_total": retail_orders_total,
        "wholesale_orders_total": wholesale_orders_total,
        "captured_gmv_inr": float(captured_gmv or 0),
        "escrow_held_inr": float(payout_held_amount or 0),
        "escrow_settled_inr": float(payout_settled_amount or 0),
        "open_returns_count": open_returns_count,
        "craftproof_unboxing": {
            "total_checks": unboxing_total,
            "authentic_checks": unboxing_authentic,
            "flagged_checks": unboxing_total - unboxing_authentic,
        },
        "b2b_quotes": {
            "rfqs_total": rfqs_total,
            "quotes_accepted_or_converted": quotes_accepted,
        },
        "bi_view_order_payment_rows": view_rows_count,
    }


def run_admin_retention_purge(
    db: Session,
    *,
    principal: AuthenticatedPrincipal,
    payload: RetentionRunIn,
    correlation_id: str,
) -> dict[str, Any]:
    backend_root = Path(__file__).resolve().parents[3]
    if str(backend_root) not in sys.path:
        sys.path.insert(0, str(backend_root))
    from scripts.retention_purge import run_retention_purge

    summary = run_retention_purge(
        db,
        execute=payload.execute,
        login_log_days=payload.login_log_days,
        orphan_scan_days=payload.orphan_scan_days,
        webhook_days=payload.webhook_days,
    )
    record_audit_log(
        db,
        actor_user_id=principal.user_id,
        actor_role="ADMIN",
        action="privacy.retention_purge.run",
        target_type="system",
        target_id="retention_policy",
        new_values=summary,
        correlation_id=correlation_id or str(uuid.uuid4()),
    )
    db.commit()
    return summary
