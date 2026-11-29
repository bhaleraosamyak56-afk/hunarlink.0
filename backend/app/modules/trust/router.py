"""FastAPI Router for Buyer Trust (Escrow Payouts, Returns, B2B Quotes & Ops Analytics)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from app.core.auth import (
    AuthenticatedPrincipal,
    get_current_principal,
    require_admin_permission,
    require_platform_role,
)
from app.core.database import get_db
from app.modules.trust import service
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

router = APIRouter(tags=["Buyer Trust, Escrow, Returns & B2B Quotes"])


def _corr_id(request: Request) -> str:
    return getattr(request.state, "correlation_id", "")


# ---------------------------------------------------------------------------
# Artisan / Dealer Escrow Payouts
# ---------------------------------------------------------------------------
@router.get("/seller/payouts")
def get_seller_payouts(
    principal: AuthenticatedPrincipal = Depends(
        require_platform_role("DIRECT_SELLER", "DEALER", "SUPPLIER", "ADMIN")
    ),
    db: Session = Depends(get_db),
) -> dict:
    items = service.list_seller_payouts(db, principal=principal)
    return {"count": len(items), "items": items}


@router.get("/admin/payouts")
def get_admin_payouts(
    payout_status: str | None = Query(default=None, max_length=32),
    principal: AuthenticatedPrincipal = Depends(require_admin_permission("payments.read")),
    db: Session = Depends(get_db),
) -> dict:
    items = service.list_admin_payouts(db, payout_status=payout_status)
    return {"count": len(items), "items": items}


@router.post("/admin/payouts/{payout_id}/hold")
def hold_payout(
    payout_id: str,
    payload: PayoutHoldIn,
    request: Request,
    principal: AuthenticatedPrincipal = Depends(require_admin_permission("payments.refund")),
    db: Session = Depends(get_db),
) -> dict:
    return service.hold_payout_escrow(
        db,
        payout_id=payout_id,
        payload=payload,
        principal=principal,
        correlation_id=_corr_id(request),
    )


@router.post("/admin/payouts/{payout_id}/release")
def release_payout(
    payout_id: str,
    payload: PayoutReleaseIn,
    request: Request,
    principal: AuthenticatedPrincipal = Depends(require_admin_permission("payments.refund")),
    db: Session = Depends(get_db),
) -> dict:
    return service.release_payout_escrow(
        db,
        payout_id=payout_id,
        payload=payload,
        principal=principal,
        correlation_id=_corr_id(request),
    )


# ---------------------------------------------------------------------------
# Customer Returns & Disputes
# ---------------------------------------------------------------------------
@router.post("/returns", status_code=status.HTTP_201_CREATED)
def submit_return_request(
    payload: CreateReturnRequestIn,
    request: Request,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> dict:
    return service.create_return_request(
        db,
        principal=principal,
        payload=payload,
        correlation_id=_corr_id(request),
    )


@router.get("/returns/my")
def get_my_returns(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> dict:
    items = service.list_my_returns(db, principal=principal)
    return {"count": len(items), "items": items}


@router.get("/seller/returns")
def get_seller_returns(
    principal: AuthenticatedPrincipal = Depends(require_platform_role("DIRECT_SELLER", "ADMIN")),
    db: Session = Depends(get_db),
) -> dict:
    items = service.list_seller_returns(db, principal=principal)
    return {"count": len(items), "items": items}


@router.get("/admin/returns")
def get_admin_returns(
    principal: AuthenticatedPrincipal = Depends(require_admin_permission("payments.read")),
    db: Session = Depends(get_db),
) -> dict:
    items = service.list_admin_returns(db)
    return {"count": len(items), "items": items}


@router.post("/returns/{return_id}/decision")
def decide_return(
    return_id: str,
    payload: ReturnDecisionIn,
    request: Request,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> dict:
    return service.decide_return_request(
        db,
        return_id=return_id,
        principal=principal,
        payload=payload,
        correlation_id=_corr_id(request),
    )


# ---------------------------------------------------------------------------
# B2B / Corporate Gifting RFQs, Quotes & Order Conversion
# ---------------------------------------------------------------------------
@router.post("/b2b/rfqs", status_code=status.HTTP_201_CREATED)
def create_b2b_rfq(
    payload: CreateWholesaleRfqIn,
    request: Request,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> dict:
    return service.create_b2b_rfq(
        db,
        principal=principal,
        payload=payload,
        correlation_id=_corr_id(request),
    )


@router.get("/b2b/rfqs")
def get_b2b_rfqs(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> dict:
    items = service.list_b2b_rfqs(db, principal=principal)
    return {"count": len(items), "items": items}


@router.post("/b2b/rfqs/{rfq_id}/quotes", status_code=status.HTTP_201_CREATED)
def submit_b2b_quote(
    rfq_id: str,
    payload: CreateDealerQuoteIn,
    request: Request,
    principal: AuthenticatedPrincipal = Depends(require_platform_role("DEALER", "ADMIN")),
    db: Session = Depends(get_db),
) -> dict:
    return service.submit_dealer_quote(
        db,
        rfq_id=rfq_id,
        principal=principal,
        payload=payload,
        correlation_id=_corr_id(request),
    )


@router.post("/b2b/quotes/{quote_id}/accept")
def accept_b2b_quote(
    quote_id: str,
    payload: AcceptQuoteIn,
    request: Request,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> dict:
    return service.accept_dealer_quote(
        db,
        quote_id=quote_id,
        principal=principal,
        payload=payload,
        correlation_id=_corr_id(request),
    )


@router.get("/b2b/orders")
def get_b2b_orders(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> dict:
    items = service.list_b2b_orders(db, principal=principal)
    return {"count": len(items), "items": items}


# ---------------------------------------------------------------------------
# BI Reporting & Automated Retention Operations
# ---------------------------------------------------------------------------
@router.get("/admin/analytics/summary")
def get_admin_analytics(
    principal: AuthenticatedPrincipal = Depends(require_admin_permission("payments.read")),
    db: Session = Depends(get_db),
) -> dict:
    return service.get_admin_analytics_summary(db)


@router.post("/admin/retention/run")
def run_admin_retention(
    payload: RetentionRunIn,
    request: Request,
    principal: AuthenticatedPrincipal = Depends(require_admin_permission("payments.read")),
    db: Session = Depends(get_db),
) -> dict:
    return service.run_admin_retention_purge(
        db,
        principal=principal,
        payload=payload,
        correlation_id=_corr_id(request),
    )
