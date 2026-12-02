"""Layer 7: Inventory & procurement stock-entry guardrails.

Enforces:
  - Atomic conditional updates (never negative available/reserved stock even under
    concurrent purchases).
  - Supplier-reported lots NEVER add dealer inventory.
  - Received quantity cannot exceed ordered PO quantity without explicit exception approval.
  - Accepted goods enter dealer sellable inventory ONLY after a passing quality
    inspection and at most ONCE per goods_receipt_item.
"""
from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models.base import new_uuid, utcnow
from app.models.core_models import (
    GoodsReceiptItem,
    InventoryTransaction,
    QualityInspection,
    StockReservation,
    SupplierPurchaseOrderItem,
    WarehouseStock,
)


def _normalise_reservation_scope(scope: str) -> str:
    upper = str(scope or "").strip().upper()
    if upper in {"RETAIL", "RETAIL_ORDER"}:
        return "RETAIL_ORDER"
    if upper in {"WHOLESALE", "WHOLESALE_ORDER"}:
        return "WHOLESALE_ORDER"
    return upper or "RETAIL_ORDER"


def reserve_stock_atomic(
    db: Session,
    *,
    warehouse_stock_id: str,
    quantity: Decimal,
    scope: str,
    actor_user_id: str,
    retail_order_id: str | None = None,
    wholesale_order_id: str | None = None,
    ttl_minutes: int = 15,
) -> StockReservation:
    """Atomic conditional stock reservation preventing overselling under concurrency."""
    if quantity <= Decimal("0"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Reservation quantity must be positive.",
        )

    norm_scope = _normalise_reservation_scope(scope)

    # Atomic conditional UPDATE guarantees available_quantity can never drop below 0
    # even when two transactions execute concurrently!
    result = db.execute(
        update(WarehouseStock)
        .where(
            WarehouseStock.id == warehouse_stock_id,
            WarehouseStock.available_quantity >= quantity,
        )
        .values(
            available_quantity=WarehouseStock.available_quantity - quantity,
            reserved_quantity=WarehouseStock.reserved_quantity + quantity,
            version=WarehouseStock.version + 1,
        )
    )
    if result.rowcount != 1:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Insufficient available stock; overselling prevented.",
        )

    stock = db.scalar(
        select(WarehouseStock)
        .where(WarehouseStock.id == warehouse_stock_id)
        .execution_options(populate_existing=True)
    )
    assert stock is not None

    reservation = StockReservation(
        id=new_uuid(),
        warehouse_stock_id=warehouse_stock_id,
        reservation_scope=norm_scope,
        retail_order_id=retail_order_id,
        wholesale_order_id=wholesale_order_id,
        reserved_by_user_id=actor_user_id,
        reserved_quantity=quantity,
        reservation_status="ACTIVE",
        expires_at=utcnow() + timedelta(minutes=ttl_minutes),
    )
    db.add(reservation)
    db.add(
        InventoryTransaction(
            id=new_uuid(),
            warehouse_stock_id=stock.id,
            warehouse_id=stock.warehouse_id,
            product_variant_id=stock.product_variant_id,
            movement_type="RESERVE",
            quantity_delta=-quantity,
            available_after=stock.available_quantity,
            reserved_after=stock.reserved_quantity,
            damaged_after=stock.damaged_quantity,
            reference_type=norm_scope,
            reference_id=retail_order_id or wholesale_order_id,
            actor_user_id=actor_user_id,
            reason="Atomic stock reservation for order checkout",
        )
    )
    db.flush()
    return reservation


def release_stock_reservation_atomic(
    db: Session,
    reservation: StockReservation,
    *,
    target_status: str = "RELEASED",
    actor_user_id: str | None = None,
    reason: str = "Released reserved stock back to available inventory",
) -> bool:
    """Atomically transition an ACTIVE reservation to RELEASED/EXPIRED once and restore stock."""
    if target_status not in {"RELEASED", "EXPIRED"}:
        raise ValueError(f"Unsupported reservation release status: {target_status}")

    now = utcnow()
    marked = db.execute(
        update(StockReservation)
        .where(
            StockReservation.id == reservation.id,
            StockReservation.reservation_status == "ACTIVE",
        )
        .values(reservation_status=target_status, resolved_at=now)
    )
    if marked.rowcount != 1:
        return False

    qty = Decimal(reservation.reserved_quantity)
    restored = db.execute(
        update(WarehouseStock)
        .where(
            WarehouseStock.id == reservation.warehouse_stock_id,
            WarehouseStock.reserved_quantity >= qty,
        )
        .values(
            available_quantity=WarehouseStock.available_quantity + qty,
            reserved_quantity=WarehouseStock.reserved_quantity - qty,
            version=WarehouseStock.version + 1,
        )
    )
    if restored.rowcount != 1:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Warehouse reserved balance mismatch while releasing reservation.",
        )

    stock = db.scalar(
        select(WarehouseStock)
        .where(WarehouseStock.id == reservation.warehouse_stock_id)
        .execution_options(populate_existing=True)
    )
    assert stock is not None
    db.add(
        InventoryTransaction(
            id=new_uuid(),
            warehouse_stock_id=stock.id,
            warehouse_id=stock.warehouse_id,
            product_variant_id=stock.product_variant_id,
            movement_type="RELEASE_RESERVATION",
            quantity_delta=qty,
            available_after=stock.available_quantity,
            reserved_after=stock.reserved_quantity,
            damaged_after=stock.damaged_quantity,
            reference_type=reservation.reservation_scope,
            reference_id=reservation.retail_order_id or reservation.wholesale_order_id,
            actor_user_id=actor_user_id,
            reason=reason,
        )
    )
    return True


def release_expired_stock_reservations(
    db: Session,
    *,
    warehouse_stock_id: str | None = None,
    actor_user_id: str | None = None,
) -> int:
    """Reclaim ACTIVE checkout holds past `expires_at` back to available inventory.

    Confirmed/captured orders are never expired by a stale checkout TTL.
    """
    from app.models.core_models import RetailOrder, WholesaleOrder

    now = utcnow()
    stmt = select(StockReservation).where(
        StockReservation.reservation_status == "ACTIVE",
        StockReservation.expires_at <= now,
    )
    if warehouse_stock_id:
        stmt = stmt.where(StockReservation.warehouse_stock_id == warehouse_stock_id)

    expired_rows = list(db.scalars(stmt).all())
    released = 0
    for row in expired_rows:
        if row.retail_order_id:
            ro = db.scalar(select(RetailOrder).where(RetailOrder.id == row.retail_order_id))
            if ro is not None and (
                ro.payment_status in {"CAPTURED", "AUTHORIZED"}
                or ro.fulfilment_status not in {"PENDING_PAYMENT", "CANCELLED"}
            ):
                continue
        if row.wholesale_order_id:
            wo = db.scalar(select(WholesaleOrder).where(WholesaleOrder.id == row.wholesale_order_id))
            if wo is not None and (
                wo.payment_status in {"CAPTURED", "AUTHORIZED"}
                or wo.fulfilment_status not in {"PENDING_PAYMENT", "CANCELLED"}
            ):
                continue

        if release_stock_reservation_atomic(
            db,
            row,
            target_status="EXPIRED",
            actor_user_id=actor_user_id,
            reason="Expired checkout reservation automatically released",
        ):
            released += 1
    return released


def release_order_stock_reservations(
    db: Session,
    *,
    retail_order_id: str | None = None,
    wholesale_order_id: str | None = None,
    actor_user_id: str | None = None,
    reason: str = "Order cancelled or payment failed; reservation released",
) -> int:
    """Release all ACTIVE reservations for a specific retail or wholesale order."""
    if not retail_order_id and not wholesale_order_id:
        return 0
    stmt = select(StockReservation).where(StockReservation.reservation_status == "ACTIVE")
    if retail_order_id:
        stmt = stmt.where(StockReservation.retail_order_id == retail_order_id)
    else:
        stmt = stmt.where(StockReservation.wholesale_order_id == wholesale_order_id)

    rows = list(db.scalars(stmt).all())
    released = 0
    for row in rows:
        if release_stock_reservation_atomic(
            db,
            row,
            target_status="RELEASED",
            actor_user_id=actor_user_id,
            reason=reason,
        ):
            released += 1
    return released


def consume_order_stock_reservations(
    db: Session,
    *,
    retail_order_id: str | None = None,
    wholesale_order_id: str | None = None,
    actor_user_id: str | None = None,
    reason: str = "Order payment captured/confirmed; reserved stock consumed",
) -> int:
    """Atomically finalize ACTIVE reservations to CONSUMED upon order confirmation/capture."""
    if not retail_order_id and not wholesale_order_id:
        return 0
    stmt = select(StockReservation).where(StockReservation.reservation_status == "ACTIVE")
    if retail_order_id:
        stmt = stmt.where(StockReservation.retail_order_id == retail_order_id)
    else:
        stmt = stmt.where(StockReservation.wholesale_order_id == wholesale_order_id)

    rows = list(db.scalars(stmt).all())
    consumed = 0
    now = utcnow()
    for row in rows:
        marked = db.execute(
            update(StockReservation)
            .where(
                StockReservation.id == row.id,
                StockReservation.reservation_status == "ACTIVE",
            )
            .values(reservation_status="CONSUMED", resolved_at=now)
        )
        if marked.rowcount != 1:
            continue
        qty = Decimal(row.reserved_quantity)
        updated = db.execute(
            update(WarehouseStock)
            .where(
                WarehouseStock.id == row.warehouse_stock_id,
                WarehouseStock.reserved_quantity >= qty,
            )
            .values(
                reserved_quantity=WarehouseStock.reserved_quantity - qty,
                version=WarehouseStock.version + 1,
            )
        )
        if updated.rowcount != 1:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Warehouse reserved balance mismatch while consuming reservation.",
            )
        stock = db.scalar(
            select(WarehouseStock)
            .where(WarehouseStock.id == row.warehouse_stock_id)
            .execution_options(populate_existing=True)
        )
        assert stock is not None
        db.add(
            InventoryTransaction(
                id=new_uuid(),
                warehouse_stock_id=stock.id,
                warehouse_id=stock.warehouse_id,
                product_variant_id=stock.product_variant_id,
                movement_type="CONSUME_RESERVATION",
                quantity_delta=-qty,
                available_after=stock.available_quantity,
                reserved_after=stock.reserved_quantity,
                damaged_after=stock.damaged_quantity,
                reference_type=row.reservation_scope,
                reference_id=row.retail_order_id or row.wholesale_order_id,
                actor_user_id=actor_user_id,
                reason=reason,
            )
        )
        consumed += 1
    return consumed


def post_goods_receipt_to_dealer_inventory(
    db: Session,
    *,
    goods_receipt_item_id: str,
    warehouse_stock_id: str,
    actor_user_id: str,
    overage_exception_approved: bool = False,
) -> InventoryTransaction:
    """Move inspected, accepted goods into dealer inventory strictly ONCE."""
    gri = db.scalar(select(GoodsReceiptItem).where(GoodsReceiptItem.id == goods_receipt_item_id))
    if gri is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Goods receipt item not found.")
    if gri.inventory_posted:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Goods receipt item has already been posted to dealer inventory.",
        )

    po_item = db.scalar(
        select(SupplierPurchaseOrderItem).where(
            SupplierPurchaseOrderItem.id == gri.supplier_po_item_id
        )
    )
    if po_item is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Referenced PO item missing.")

    if gri.received_quantity > po_item.ordered_quantity and not overage_exception_approved:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Received quantity ({gri.received_quantity}) exceeds ordered PO quantity "
                f"({po_item.ordered_quantity}) without explicit exception approval."
            ),
        )

    inspection = db.scalar(
        select(QualityInspection).where(
            QualityInspection.goods_receipt_id == gri.goods_receipt_id,
            QualityInspection.inspection_outcome.in_(["PASSED", "PARTIALLY_PASSED"]),
        )
    )
    if inspection is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Passing quality inspection is required before posting stock into dealer inventory.",
        )

    stock = db.scalar(select(WarehouseStock).where(WarehouseStock.id == warehouse_stock_id))
    if stock is None or stock.owner_type != "DEALER":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Target warehouse stock must belong to an approved DEALER warehouse.",
        )

    # Conditional guard prevents double-posting even under concurrent requests
    marked = db.execute(
        update(GoodsReceiptItem)
        .where(
            GoodsReceiptItem.id == gri.id,
            GoodsReceiptItem.inventory_posted == False,  # noqa: E712
        )
        .values(inventory_posted=True)
    )
    if marked.rowcount != 1:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Goods receipt item already posted by a concurrent request.",
        )

    stock.available_quantity = stock.available_quantity + gri.accepted_quantity
    stock.damaged_quantity = stock.damaged_quantity + gri.damaged_quantity
    stock.version += 1

    tx = InventoryTransaction(
        id=new_uuid(),
        warehouse_stock_id=stock.id,
        warehouse_id=stock.warehouse_id,
        product_variant_id=stock.product_variant_id,
        goods_receipt_item_id=gri.id,
        movement_type="GOODS_RECEIPT_ACCEPT",
        quantity_delta=gri.accepted_quantity,
        available_after=stock.available_quantity,
        reserved_after=stock.reserved_quantity,
        damaged_after=stock.damaged_quantity,
        reference_type="GOODS_RECEIPT_ITEM",
        reference_id=gri.id,
        actor_user_id=actor_user_id,
        reason="Inspected accepted goods posted into dealer sellable stock",
    )
    db.add(tx)
    return tx
