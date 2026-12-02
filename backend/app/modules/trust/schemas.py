"""Strict Pydantic DTOs for Payout Escrow, Customer Returns, B2B Quotes & Ops Analytics."""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class PayoutHoldIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=5, max_length=500)


class PayoutReleaseIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    settle_immediately: bool = True
    settlement_reference: str | None = Field(default=None, max_length=128)
    force_override: bool = False
    reason: str | None = Field(default=None, max_length=500)


class ReturnItemIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    retail_order_item_id: str | None = Field(default=None, max_length=64)
    item_condition: Literal[
        "UNOPENED", "OPENED_GOOD", "DAMAGED", "DEFECTIVE", "WRONG_ITEM"
    ] = "OPENED_GOOD"
    return_quantity: Decimal = Field(default=Decimal("1.000"), gt=Decimal("0.000"))


class CreateReturnRequestIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    retail_order_id: str = Field(min_length=8, max_length=64)
    reason_code: Literal[
        "DAMAGED_ON_ARRIVAL",
        "COUNTERFEIT_CONCERN",
        "SEAL_TAMPERED",
        "SIZE_OR_SPEC_MISMATCH",
        "WRONG_ITEM",
        "QUALITY_DEFECT",
        "OTHER",
    ]
    reason_details: str = Field(min_length=10, max_length=2000)
    requested_refund_amount: Decimal | None = Field(default=None, gt=Decimal("0.00"))
    items: list[ReturnItemIn] = Field(default_factory=list, max_length=25)


class ReturnDecisionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_status: Literal[
        "APPROVED",
        "REJECTED",
        "PICKUP_SCHEDULED",
        "RECEIVED",
        "INSPECTED",
        "REFUND_INITIATED",
        "CLOSED",
        "CANCELLED",
    ]
    notes: str = Field(min_length=3, max_length=1000)
    restock_approved: bool | None = None


class RfqItemIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category_id: str | None = Field(default=None, max_length=64)
    category_slug: str | None = Field(default=None, max_length=120)
    product_id: str | None = Field(default=None, max_length=64)
    product_variant_id: str | None = Field(default=None, max_length=64)
    item_description: str = Field(min_length=3, max_length=300)
    requested_quantity: Decimal = Field(gt=Decimal("0.000"))
    unit_of_measure: str = Field(default="PCS", min_length=1, max_length=32)
    target_unit_price: Decimal | None = Field(default=None, gt=Decimal("0.00"))
    requires_gi_verified: bool = True


class CreateWholesaleRfqIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=5, max_length=220)
    requirements_notes: str | None = Field(default=None, max_length=3000)
    target_delivery_date: date | None = None
    company_name: str | None = Field(default=None, max_length=200)
    business_city: str | None = Field(default=None, max_length=100)
    business_state: str | None = Field(default=None, max_length=100)
    expires_in_days: int = Field(default=21, ge=1, le=180)
    items: list[RfqItemIn] = Field(min_length=1, max_length=25)


class QuoteItemIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    wholesale_rfq_item_id: str | None = Field(default=None, max_length=64)
    dealer_wholesale_listing_id: str | None = Field(default=None, max_length=64)
    product_variant_id: str = Field(min_length=8, max_length=64)
    item_title_snapshot: str = Field(min_length=2, max_length=220)
    quoted_quantity: Decimal = Field(gt=Decimal("0.000"))
    unit_price: Decimal = Field(gt=Decimal("0.00"))
    tax_amount: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"))


class CreateDealerQuoteIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dealer_profile_id: str | None = Field(default=None, max_length=64)
    discount_amount: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"))
    tax_amount: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"))
    shipping_fee: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"))
    lead_time_days: int = Field(default=14, ge=1, le=365)
    valid_until_days: int = Field(default=14, ge=1, le=90)
    terms_notes: str | None = Field(default=None, max_length=2000)
    items: list[QuoteItemIn] = Field(min_length=1, max_length=25)


class AcceptQuoteIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    shipping_address_id: str | None = Field(default=None, max_length=64)
    shipping_address: dict[str, Any] | None = None
    payment_method: Literal["RAZORPAY_STANDARD", "BANK_TRANSFER_VERIFIED", "COD"] = (
        "RAZORPAY_STANDARD"
    )


class RetentionRunIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    execute: bool = False
    login_log_days: int = Field(default=90, ge=1, le=3650)
    orphan_scan_days: int = Field(default=30, ge=1, le=3650)
    webhook_days: int = Field(default=90, ge=1, le=3650)
