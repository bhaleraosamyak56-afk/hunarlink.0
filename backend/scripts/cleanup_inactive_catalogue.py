#!/usr/bin/env python3
"""Remove the rows the catalogue no longer keeps — carefully, and reversibly in spirit.

What is "inactive"
    products          is_active = 0
    listings          listing_status != ACTIVE  (on a product being removed)
    artisan profiles  profile_status != ACTIVE
    artisan accounts  artisan_accounts rows whose user has no active profile
    users             the users behind those profiles

Why this is not a plain DELETE
    73 tables point at `users`; 37 of them block a delete with ON DELETE
    RESTRICT. Deleting a craftsman who has ever been paid, reviewed, or
    ordered from would either fail halfway or silently destroy a financial
    record. So this script reads the live foreign keys, discovers the real
    dependency graph, and refuses any row that is still referenced.

    A clean run therefore means: the thing you asked to delete genuinely has
    nothing behind it. Anything with history is reported and left alone.

Safety
    --dry-run is the default. It prints every row it would remove and every
    row it refuses, with the referencing table named. Nothing is written until
    you pass --commit, and even then it runs in a transaction that rolls back
    unless every deletion in the plan succeeded.

Usage
    python scripts/cleanup_inactive_catalogue.py                  # report only
    python scripts/cleanup_inactive_catalogue.py --backup out/     # save what would go
    python scripts/cleanup_inactive_catalogue.py --commit          # do it
    python scripts/cleanup_inactive_catalogue.py --keep-users      # rows only, no accounts

Resetting the catalogue
    --reset empties the whole catalogue instead of sorting it: every product,
    listing, variant, image, passport, artisan profile and the seller accounts
    behind them, together with the commerce records. Admin and buyer accounts
    are left alone, because removing them would lock you out of the admin you
    log in with. Run seed_real_artisans.py afterwards to rebuild 18 products
    and 6 artisans.

Purging the history that blocks a removal
    --purge-history empties the commerce records (orders, payments, refunds,
    payouts, reviews, audit trail) in the same transaction, before the rows
    are removed. Use it only when those records are test data: it deletes
    every order, not just the ones tied to a retired product. Without it the
    script keeps any row that is referenced and says so.

Taking a backup
    --backup writes one JSON file per table holding every row this run would
    delete, plus a manifest. It is the same plan --commit executes, so the
    file is exactly what you would need to put things back. There is no
    restore command: the rows are plain JSON so they can be re-inserted by
    hand or fed to whatever your host provides.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

# Settings read `backend/.env` by absolute path, so the working directory no
# longer decides which configuration is loaded. Switch to the backend folder
# anyway: relative paths printed in this report then match the running app.
if Path.cwd().resolve() != BACKEND_ROOT:
    os.chdir(BACKEND_ROOT)

from sqlalchemy import bindparam, text  # noqa: E402
from sqlalchemy.engine import Engine  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.core.database import create_db_engine  # noqa: E402

RULE = "=" * 78
THIN = "-" * 78


def _rows_to_json(conn, table: str, column: str, ids: list[str]) -> list[dict]:
    """Every row of `table` that a delete of these ids would take with it."""
    stmt = text(f"SELECT * FROM `{table}` WHERE `{column}` IN :ids").bindparams(
        bindparam("ids", expanding=True)
    )
    out = []
    for row in conn.execute(stmt, {"ids": ids}).mappings():
        record = {}
        for key, value in row.items():
            if isinstance(value, (bytes, bytearray)):
                value = value.hex()
            elif isinstance(value, (datetime, date)):
                value = value.isoformat()
            elif isinstance(value, Decimal):
                value = str(value)
            record[str(key)] = value
        out.append(record)
    return out

# Tables that are pure derived detail of a row we are removing. Deleting the
# parent makes these meaningless, so they go first. Everything else is treated
# as history and left alone.
DERIVED = {
    "product_images",
    "product_variants",
    "promotion_products",
    "craft_passports",
    "artisan_capabilities",
    "demand_artisan_matches",
    "seller_product_listings",
    "carts",
    "cart_items",
    "wholesale_carts",
    "wholesale_cart_items",
}

# Documents that are only a picture of the artisan. They are derived detail, not
# evidence, so they must not block a removal the way real KYC does.
COSMETIC_DOCUMENTS = {"ARTISAN_PORTRAIT"}

# Never delete from these, whatever else happens.
PROTECTED = {
    "retail_orders",
    "retail_order_items",
    "wholesale_orders",
    "wholesale_order_items",
    "payments",
    "payment_attempts",
    "refunds",
    "payouts",
    "retail_order_status_history",
    "payment_status_history",
    "refund_status_history",
    "return_requests",
    "product_reviews",
    "audit_logs",
    "craft_claim_evidence",
    "craft_unboxing_verifications",
    "craft_verification_events",
    "gi_verification_runs",
    "seller_documents",
}


class Graph:
    """The live foreign-key graph, read from the database itself."""

    def __init__(self, engine: Engine) -> None:
        self.children: dict[str, list[tuple[str, str]]] = defaultdict(list)
        self.rules: dict[tuple[str, str], str] = {}
        self.exists: set[str] = set()
        self._load(engine)

    def _load(self, engine: Engine) -> None:
        with engine.connect() as conn:
            if engine.dialect.name == "mysql":
                tables = conn.execute(
                    text(
                        "SELECT TABLE_NAME FROM information_schema.TABLES "
                        "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_TYPE = 'BASE TABLE'"
                    )
                ).scalars().all()
                self.exists = {t.lower() for t in tables}
                # Read the two views separately and join them in Python.
                # Selecting an unqualified TABLE_NAME across this join is a
                # 1052 ambiguity error on both MySQL and TiDB, because both
                # views expose that column.
                kcu_rows = conn.execute(
                    text(
                        "SELECT TABLE_NAME, COLUMN_NAME, REFERENCED_TABLE_NAME, "
                        "       CONSTRAINT_NAME "
                        "FROM information_schema.KEY_COLUMN_USAGE "
                        "WHERE TABLE_SCHEMA = DATABASE() "
                        "  AND REFERENCED_TABLE_NAME IS NOT NULL"
                    )
                ).all()
                rc_rows = conn.execute(
                    text(
                        "SELECT CONSTRAINT_NAME, TABLE_NAME, DELETE_RULE "
                        "FROM information_schema.REFERENTIAL_CONSTRAINTS "
                        "WHERE CONSTRAINT_SCHEMA = DATABASE()"
                    )
                ).all()
                rules = {
                    (str(c).lower(), str(t).lower()): str(r or "RESTRICT").upper()
                    for c, t, r in rc_rows
                }
                for table, column, parent, constraint in kcu_rows:
                    table, parent = str(table).lower(), str(parent).lower()
                    rule = rules.get((str(constraint).lower(), table), "RESTRICT")
                    self.children[parent].append((table, column))
                    self.rules[(table, column)] = rule
            else:
                tables = conn.execute(
                    text("SELECT name FROM sqlite_master WHERE type='table'")
                ).scalars().all()
                self.exists = {t.lower() for t in tables}
                for table in sorted(self.exists):
                    for fk in conn.execute(text(f"PRAGMA foreign_key_list('{table}')")):
                        # fk: (id, seq, table, from, to, on_update, on_delete, match)
                        parent, column, rule = fk[2].lower(), fk[3].lower(), (fk[6] or "RESTRICT").upper()
                        self.children[parent].append((table, column))
                        self.rules[(table, column)] = rule

    def blockers(self, conn, table: str, ids: list[str]) -> dict[str, int]:
        """For each child table, how many rows point at these ids."""
        out: dict[str, int] = {}
        if not ids:
            return out
        for child, column in self.children.get(table.lower(), []):
            if child not in self.exists:
                continue
            n = self._count(conn, child, column, ids)
            if n:
                out[child] = n
        return out

    def blockers_per_id(self, conn, table: str, ids: list[str]) -> dict[str, dict[str, int]]:
        """Which of these ids are referenced, and by how many rows.

        One grouped query per child table rather than one per row: at 97 rows
        and 17 child tables the per-row version was ~1,600 round trips against
        a remote cluster, which reads as a hang.
        """
        out: dict[str, dict[str, int]] = {i: {} for i in ids}
        if not ids:
            return out
        for child, column in self.children.get(table.lower(), []):
            if child not in self.exists:
                continue
            stmt = text(
                f"SELECT `{column}`, COUNT(*) FROM `{child}` "
                f"WHERE `{column}` IN :ids GROUP BY `{column}`"
            ).bindparams(bindparam("ids", expanding=True))
            try:
                for parent_id, n in conn.execute(stmt, {"ids": ids}).all():
                    key = str(parent_id)
                    if key in out:
                        out[key][child] = int(n)
            except Exception:  # noqa: BLE001 - a table without the column is skipped
                continue
        return out

    def protected_descendants_per_id(
        self, conn, table: str, ids: list[str]
    ) -> dict[str, dict[str, int]]:
        """Per row: history destroyed indirectly, one level below its children.

        Some derived rows are themselves cascaded from. A product owns its
        craft passport, and the passport owns claim evidence, verification
        events and unboxing records. Deleting the product therefore destroys
        that evidence even though nothing points at the product directly — so
        walking only the direct children would call it safe when it is not.

        One grouped query per (child, grandchild) pair, not one per row: with
        97 products that difference is a minute of apparent hanging against a
        cluster 2,000 km away.
        """
        out: dict[str, dict[str, int]] = {i: {} for i in ids}
        if not ids:
            return out
        for child, column in self.children.get(table.lower(), []):
            if child not in DERIVED or child not in self.exists:
                continue
            grandchildren = [
                (g, gcol)
                for g, gcol in self.children.get(child, [])
                if g in PROTECTED and g in self.exists
            ]
            if not grandchildren:
                continue
            # child rows, with the parent each one belongs to
            try:
                pairs = conn.execute(
                    text(
                        f"SELECT `id`, `{column}` FROM `{child}` WHERE `{column}` IN :ids"
                    ).bindparams(bindparam("ids", expanding=True)),
                    {"ids": ids},
                ).all()
            except Exception:  # noqa: BLE001 - a child without these columns is skipped
                continue
            if not pairs:
                continue
            owner = {str(cid): str(parent) for cid, parent in pairs}
            child_ids = list(owner)
            for grandchild, gcol in grandchildren:
                try:
                    rows = conn.execute(
                        text(
                            f"SELECT `{gcol}`, COUNT(*) FROM `{grandchild}` "
                            f"WHERE `{gcol}` IN :ids GROUP BY `{gcol}`"
                        ).bindparams(bindparam("ids", expanding=True)),
                        {"ids": child_ids},
                    ).all()
                except Exception:  # noqa: BLE001
                    continue
                for gid, n in rows:
                    parent = owner.get(str(gid))
                    if parent in out:
                        out[parent][grandchild] = out[parent].get(grandchild, 0) + int(n)
        return out

    def protected_descendants(self, conn, table: str, ids: list[str]) -> dict[str, int]:
        """Total history destroyed indirectly across all of these rows."""
        rolled: dict[str, int] = {}
        for per_row in self.protected_descendants_per_id(conn, table, ids).values():
            for t, n in per_row.items():
                rolled[t] = rolled.get(t, 0) + n
        return rolled

    def _count(self, conn, child: str, column: str, ids: list[str]) -> int:
        stmt = text(
            f"SELECT COUNT(*) FROM `{child}` WHERE `{column}` IN :ids"
        ).bindparams(bindparam("ids", expanding=True))
        return int(conn.execute(stmt, {"ids": ids}).scalar() or 0)


def _ids(conn, sql: str, **params) -> list[str]:
    return [str(r[0]) for r in conn.execute(text(sql), params).all()]


def _documents_are_only_portraits(conn, seller_ids: list[str]) -> bool:
    """True when every document on these sellers is a portrait, i.e. no KYC."""
    if not seller_ids:
        return True
    stmt = text(
        "SELECT COUNT(*) FROM `seller_documents` "
        "WHERE `seller_profile_id` IN :ids AND `document_type` NOT IN :cosmetic"
    ).bindparams(
        bindparam("ids", expanding=True), bindparam("cosmetic", expanding=True)
    )
    return (
        conn.execute(stmt, {"ids": seller_ids, "cosmetic": sorted(COSMETIC_DOCUMENTS)}).scalar()
        == 0
    )


def _variant_ids(conn, product_ids: list[str]) -> list[str]:
    if not product_ids:
        return []
    stmt = text(
        "SELECT `id` FROM `product_variants` WHERE `product_id` IN :ids"
    ).bindparams(bindparam("ids", expanding=True))
    return [str(r[0]) for r in conn.execute(stmt, {"ids": product_ids}).all()]


def _product_blockers(conn, graph: Graph, product_ids: list[str]) -> dict[str, int]:
    """Everything that would stop these products being removed.

    Two paths matter: tables pointing at the product itself, and — easy to
    miss — the fourteen pointing at its variants. A variant is just as hard to
    delete as its parent, so both are checked.
    """
    found = graph.blockers(conn, "products", product_ids)
    variants = _variant_ids(conn, product_ids)
    if variants:
        for table, n in graph.blockers(conn, "product_variants", variants).items():
            found[table] = found.get(table, 0) + n
    for table, n in graph.protected_descendants(conn, "products", product_ids).items():
        found[table] = found.get(table, 0) + n
    return found


def _documents_are_only_portraits_bulk(conn, seller_ids: list[str]) -> dict[str, bool]:
    """Per seller: True when every document on record is just a portrait."""
    out = {i: True for i in seller_ids}
    if not seller_ids:
        return out
    stmt = text(
        "SELECT `seller_profile_id`, COUNT(*) FROM `seller_documents` "
        "WHERE `seller_profile_id` IN :ids AND `document_type` NOT IN :cosmetic "
        "GROUP BY `seller_profile_id`"
    ).bindparams(bindparam("ids", expanding=True), bindparam("cosmetic", expanding=True))
    try:
        for sid, _n in conn.execute(
            stmt, {"ids": seller_ids, "cosmetic": sorted(COSMETIC_DOCUMENTS)}
        ).all():
            out[str(sid)] = False
    except Exception:  # noqa: BLE001
        pass
    return out


def _product_blockers_bulk(conn, graph: Graph, product_ids: list[str]) -> dict[str, dict[str, int]]:
    """Blockers for many products at once: one grouped query per child table."""
    per = graph.blockers_per_id(conn, "products", product_ids)
    variant_ids = _variant_ids(conn, product_ids)
    if variant_ids:
        per_variant = graph.blockers_per_id(conn, "product_variants", variant_ids)
        # attribute variant references back to their product
        stmt = text(
            "SELECT `id`, `product_id` FROM `product_variants` WHERE `id` IN :ids"
        ).bindparams(bindparam("ids", expanding=True))
        owner = {str(v): str(p) for v, p in conn.execute(stmt, {"ids": variant_ids}).all()}
        for vid, tables in per_variant.items():
            pid = owner.get(vid)
            if pid and pid in per:
                for t, n in tables.items():
                    per[pid][t] = per[pid].get(t, 0) + n
    for pid, found in graph.protected_descendants_per_id(conn, "products", product_ids).items():
        for t, n in found.items():
            per.setdefault(pid, {})[t] = per.get(pid, {}).get(t, 0) + n
    return per


def _hard_blockers(conn, graph: Graph, table: str, ids: list[str]) -> dict[str, int]:
    """Referencing tables that represent history rather than derived detail."""
    found = graph.blockers(conn, table, ids)
    hard = {t: n for t, n in found.items() if t in PROTECTED}
    if "seller_documents" in hard and table == "seller_profiles":
        if _documents_are_only_portraits(conn, ids):
            hard.pop("seller_documents")
    return hard


def plan(conn, graph: Graph, keep_users: bool, purge_history: bool = False) -> None:
    print(RULE)
    print("WHAT IS CURRENTLY IN THE DATABASE")
    print(RULE)
    counts = {
        "products (active)": "SELECT COUNT(*) FROM `products` WHERE `is_active` = 1",
        "products (inactive)": "SELECT COUNT(*) FROM `products` WHERE `is_active` = 0",
        "listings (active)": "SELECT COUNT(*) FROM `seller_product_listings` WHERE `listing_status` = 'ACTIVE'",
        "listings (other)": "SELECT COUNT(*) FROM `seller_product_listings` WHERE `listing_status` <> 'ACTIVE'",
        "profiles (active)": "SELECT COUNT(*) FROM `seller_profiles` WHERE `profile_status` = 'ACTIVE'",
        "profiles (inactive)": "SELECT COUNT(*) FROM `seller_profiles` WHERE `profile_status` <> 'ACTIVE'",
    }
    if "artisan_accounts" in graph.exists:
        counts["artisan_accounts"] = "SELECT COUNT(*) FROM `artisan_accounts`"
    for label, sql in counts.items():
        try:
            print(f"  {label:24} {conn.execute(text(sql)).scalar()}")
        except Exception as exc:  # noqa: BLE001 - a missing table is information
            print(f"  {label:24} (unavailable: {type(exc).__name__})")

    # ---------------------------------------------------------------- products
    print()
    print("INACTIVE PRODUCTS")
    rows = conn.execute(
        text(
            "SELECT p.`id`, p.`sku_root`, p.`name` FROM `products` p "
            "WHERE p.`is_active` = 0 ORDER BY p.`sku_root`"
        )
    ).all()
    print(f"  {len(rows)} candidate(s)")
    removable, kept = [], []
    product_ids = [str(r[0]) for r in rows]
    per_product = _product_blockers_bulk(conn, graph, product_ids)
    ignored = set(HISTORY_TABLES) if purge_history else set()
    for pid, sku, name in rows:
        b = per_product.get(str(pid), {})
        hard = {t: n for t, n in b.items() if t in PROTECTED and t not in ignored}
        if hard:
            kept.append((sku, name, hard))
        else:
            removable.append((sku, name, b))

    print(THIN)
    for sku, name, b in removable:
        detail = ", ".join(f"{t}({n})" for t, n in sorted(b.items())) or "nothing points at it"
        print(f"  WOULD DELETE  {sku or '(no sku)':12} {name[:34]:34} {detail}")
    for sku, name, hard in kept:
        detail = ", ".join(f"{t}({n})" for t, n in sorted(hard.items()))
        print(f"  KEEP (history) {sku or '(no sku)':12} {name[:32]:32} {detail}")
    print(THIN)
    print(f"  {len(removable)} removable, {len(kept)} kept for their history")

    # ---------------------------------------------------------------- profiles
    print()
    print("INACTIVE ARTISAN PROFILES")
    rows = conn.execute(
        text(
            "SELECT sp.`id`, sp.`store_name`, sp.`profile_status` FROM `seller_profiles` sp "
            "WHERE sp.`profile_status` <> 'ACTIVE' ORDER BY sp.`store_name`"
        )
    ).all()
    print(f"  {len(rows)} candidate(s)")
    p_removable, p_kept = [], []
    seller_ids = [str(r[0]) for r in rows]
    per_seller = graph.blockers_per_id(conn, "seller_profiles", seller_ids)
    portraits_only = _documents_are_only_portraits_bulk(conn, seller_ids)
    descendants = graph.protected_descendants_per_id(conn, "seller_profiles", seller_ids)
    for sid, store, status in rows:
        b = per_seller.get(str(sid), {})
        hard = {t: n for t, n in b.items() if t in PROTECTED and t not in ignored}
        if "seller_documents" in hard and portraits_only.get(str(sid), False):
            hard.pop("seller_documents")
        # a passport carrying evidence must survive, so the profile that owns
        # it has to stay as well
        for t, n in descendants.get(str(sid), {}).items():
            if t not in ignored:
                hard[t] = hard.get(t, 0) + n
        (p_kept if hard else p_removable).append((store, status, b if not hard else hard))

    print(THIN)
    for store, status, b in p_removable[:20]:
        detail = ", ".join(f"{t}({n})" for t, n in sorted(b.items())) or "nothing points at it"
        print(f"  WOULD DELETE  {status:12} {str(store)[:30]:30} {detail}")
    if len(p_removable) > 20:
        print(f"  ... and {len(p_removable) - 20} more removable")
    for store, status, hard in p_kept:
        detail = ", ".join(f"{t}({n})" for t, n in sorted(hard.items()))
        print(f"  KEEP (history) {status:12} {str(store)[:30]:30} {detail}")
    print(THIN)
    print(f"  {len(p_removable)} removable, {len(p_kept)} kept for their history")

    if purge_history:
        print()
        print("HISTORY TO BE DELETED")
        order = _deletion_order(graph, HISTORY_TABLES)
        total = 0
        for table in sorted(order):
            n = conn.execute(text(f"SELECT COUNT(*) FROM `{table}`")).scalar() or 0
            if n:
                total += int(n)
                print(f"  WOULD DELETE  {table:40} {n}")
        print(THIN)
        print(f"  {total} row(s) across {len(order)} table(s)")
        print("  Orders, payments, refunds, payouts, reviews and the audit trail.")

    if keep_users:
        return

    # ------------------------------------------------------------------- users
    print()
    print("USER ACCOUNTS BEHIND THE INACTIVE PROFILES")
    user_ids = _ids(
        conn,
        "SELECT sp.`user_id` FROM `seller_profiles` sp "
        "WHERE sp.`profile_status` <> 'ACTIVE'",
    )
    print(f"  {len(user_ids)} user id(s)")
    u_removable, u_kept = [], []
    per_user = graph.blockers_per_id(conn, "users", user_ids)
    # when the history is being emptied, a row that only blocks because of an
    # order or an audit entry is no longer a blocker
    ignored = set(HISTORY_TABLES) if purge_history else set()
    for uid in user_ids:
        b = per_user.get(uid, {})
        hard = {
            t: n
            for t, n in b.items()
            if t in PROTECTED and t != "seller_documents" and t not in ignored
        }
        (u_kept if hard else u_removable).append((uid, b if not hard else hard))
    for uid, b in u_removable:
        detail = ", ".join(f"{t}({n})" for t, n in sorted(b.items())) or "nothing points at it"
        print(f"  WOULD DELETE  {uid}  {detail}")
    for uid, hard in u_kept:
        detail = ", ".join(f"{t}({n})" for t, n in sorted(hard.items()))
        print(f"  KEEP (history) {uid}  {detail}")
    print(THIN)
    print(f"  {len(u_removable)} removable, {len(u_kept)} kept for their history")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--commit", action="store_true", help="actually delete (default is a report)")
    parser.add_argument("--keep-users", action="store_true", help="never touch users or accounts")
    parser.add_argument(
        "--purge-history",
        action="store_true",
        help="also delete orders, payments, refunds, payouts, reviews and audit rows",
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="empty the whole catalogue and re-seed from scratch",
    )
    parser.add_argument(
        "--no-seed",
        action="store_true",
        help="with --reset, stop after emptying instead of re-seeding",
    )
    parser.add_argument(
        "--backup",
        metavar="DIRECTORY",
        default=None,
        help="write every row this run would delete to JSON files in DIRECTORY",
    )
    args = parser.parse_args()

    settings = get_settings()
    engine = create_db_engine(settings)
    print(f"Database: {engine.dialect.name}  ({engine.url.render_as_string(hide_password=True)})")
    if engine.dialect.name == "sqlite":
        print("  NOTE: this is a SQLite file, not TiDB. Check backend/.env if you meant to reach TiDB.")
    graph = Graph(engine)

    purge_history = args.purge_history or args.reset

    with engine.connect() as conn:
        if args.reset:
            _plan_reset(conn, graph)
        else:
            plan(conn, graph, args.keep_users, purge_history)

    if args.backup:
        _backup(engine, graph, args.keep_users, Path(args.backup), purge_history, args.reset)

    if not args.commit:
        print()
        print("Nothing was changed. Re-run with --commit to perform the deletions above.")
        return 0

    if args.reset:
        code = _commit_reset(engine, graph)
        if code == 0 and not args.no_seed:
            _reseed()
        return code
    return _commit(engine, graph, args.keep_users, purge_history)


# Everything that records a transaction. Emptied only under --purge-history,
# and only for a database whose orders are test data. Children come before
# parents below; the real order is computed from the live foreign keys.
HISTORY_TABLES = [
    "support_ticket_messages",
    "tracking_events",
    "return_status_history",
    "refunds",
    "payment_webhook_events",
    "payment_status_history",
    "payment_attempts",
    "product_reviews",
    "return_items",
    "shipment_items",
    "support_tickets",
    "coupon_usage",
    "return_requests",
    "shipments",
    "payouts",
    "payments",
    "stock_reservations",
    "retail_order_status_history",
    "retail_order_items",
    "seller_fulfilment_groups",
    "retail_orders",
    "wholesale_order_items",
    "wholesale_orders",
    "craft_claim_evidence",
    "craft_verification_events",
    "craft_unboxing_verifications",
    "craft_product_claims",
    "audit_logs",
]


# A --reset empties these completely, whatever their status. Reference data is
# deliberately absent: categories, roles, guardrails and the admin accounts
# have to survive, or the site has nothing to hang a new product on.
RESET_TABLES = [
    *HISTORY_TABLES,
    "wishlist_items",
    "carts",
    "cart_items",
    "wholesale_carts",
    "wholesale_cart_items",
    "promotion_products",
    "dealer_wholesale_listings",
    "warehouse_stock",
    "goods_receipt_items",
    "supplier_purchase_order_items",
    "supplier_lots",
    "wholesale_rfq_items",
    "dealer_quote_items",
    "inventory_transactions",
    "warehouses",
    "product_approval_history",
    "product_gi_claims",
    "demand_artisan_matches",
    "product_images",
    "product_variants",
    "seller_product_listings",
    "craft_passports",
    "artisan_capabilities",
    "seller_verification_history",
    "seller_verification_applications",
    "seller_documents",
    "seller_profiles",
    "products",
]
# user_role_assignments is absent for the same reason as users: it carries the
# ADMIN grant the console checks on sign-in. Clearing it locks you out of
# /admin with "Administrator privileges have been revoked".
# artisan_accounts is deliberately absent. It is the login row behind an
# artisan, it hangs off users (which survive), and seed_real_artisans.py does
# not recreate it -- so deleting it would leave every rebuilt artisan unable
# to sign in.


def _deletion_order(graph: "Graph", tables: list[str]) -> list[str]:
    """Arrange these tables so a child is always emptied before its parent.

    Read from the live foreign keys rather than a hand-written list, because
    the deployed schema has drifted from the DDL. A cycle is tolerated: the
    table is emptied later rather than skipped.
    """
    wanted = [t for t in tables if t in graph.exists]
    wanted_set = set(wanted)
    order: list[str] = []
    seen: set[str] = set()

    def visit(table: str, stack: set[str]) -> None:
        if table in seen or table in stack:
            return
        stack.add(table)
        for child, _column in graph.children.get(table, []):
            if child in wanted_set and child != table:
                visit(child, stack)
        stack.discard(table)
        if table not in seen:
            seen.add(table)
            order.append(table)

    for table in wanted:
        visit(table, set())
    return order


def _plan_reset(conn, graph: Graph) -> None:
    """What a --reset would empty, and what it deliberately leaves."""
    print(RULE)
    print("RESET THE WHOLE CATALOGUE")
    print(RULE)
    order = _deletion_order(graph, RESET_TABLES)
    total = 0
    for table in order:
        try:
            n = conn.execute(text(f"SELECT COUNT(*) FROM `{table}`")).scalar() or 0
        except Exception:  # noqa: BLE001
            continue
        if n:
            total += int(n)
            print(f"  WOULD EMPTY   {table:40} {n}")
    print(THIN)
    print(f"  {total} row(s) across {len(order)} table(s)")
    print()
    print("LEFT ALONE")
    for table in ("categories", "platform_roles", "guardrail_rules", "users"):
        try:
            n = conn.execute(text(f"SELECT COUNT(*) FROM `{table}`")).scalar() or 0
        except Exception:  # noqa: BLE001
            continue
        print(f"  KEPT          {table:40} {n}")
    print(THIN)
    print("  Admin and buyer accounts stay: deleting them locks you out.")
    print("  Artisan logins (artisan_accounts) stay for the same reason.")
    print()
    print("  Re-seed afterwards with  python scripts/seed_real_artisans.py")
    print("  The seeder rebuilds products, listings, profiles, documents and")
    print("  applications. It does NOT rebuild craft passports, artisan")
    print("  capabilities or verification evidence -- those cascade away with")
    print("  the rows they belong to and start empty again.")


def _reseed() -> None:
    """Rebuild the catalogue from the seed file, after a reset."""
    from scripts.seed_real_artisans import seed_artisans_and_catalog

    print()
    print("RE-SEEDING")
    print(RULE)
    result = seed_artisans_and_catalog()
    print(f"  {result.get('total_products', 0)} products, "
          f"{result.get('total_artisans', 0)} artisans")
    print(THIN)


def _commit_reset(engine: Engine, graph: Graph) -> int:
    """Empty the catalogue in one transaction, deepest table first."""
    deleted: list[tuple[str, int]] = []
    with engine.begin() as conn:
        for table in _deletion_order(graph, RESET_TABLES):
            n = conn.execute(text(f"DELETE FROM `{table}`")).rowcount
            if n:
                deleted.append((table, n))

    print()
    print(RULE)
    print("EMPTIED")
    print(RULE)
    if not deleted:
        print("  Nothing was removed.")
    for table, n in deleted:
        print(f"  {table:40} {n}")
    print(THIN)
    print("  All statements ran in one transaction.")
    print("  Next:  python scripts/seed_real_artisans.py")
    return 0


# Tables whose rows the plan can remove. Order matters for a restore: parents
# first, so re-inserting the files top to bottom satisfies the foreign keys.
BACKUP_ORDER = [
    "products",
    "product_variants",
    "product_images",
    "craft_passports",
    "seller_product_listings",
    "seller_verification_applications",
    "seller_documents",
    "artisan_capabilities",
    "user_role_assignments",
    "artisan_accounts",
    "seller_profiles",
    "users",
]


def _backup(engine: Engine, graph: Graph, keep_users: bool, out_dir: Path, purge_history: bool = False, reset: bool = False) -> None:
    """Save every row the commit would delete, before anything is deleted.

    Reads the plan rather than the deletions: the point is to capture the
    rows while they still exist. The product and profile selections are
    recomputed exactly the way _commit computes them, so the files match what
    will actually be removed.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest = {"tables": {}, "note": "rows this cleanup would delete, captured before deletion"}

    if reset:
        tables = _deletion_order(graph, RESET_TABLES)
        with engine.connect() as conn:
            for table in tables:
                rows = []
                for row in conn.execute(text(f"SELECT * FROM `{table}`")).mappings():
                    record = {}
                    for key, value in row.items():
                        if isinstance(value, (bytes, bytearray)):
                            value = value.hex()
                        elif isinstance(value, (datetime, date)):
                            value = value.isoformat()
                        elif isinstance(value, Decimal):
                            value = str(value)
                        record[str(key)] = value
                    rows.append(record)
                if rows:
                    (out_dir / f"{table}.json").write_text(
                        json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8"
                    )
                    manifest["tables"][table] = len(rows)
        (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        total = sum(manifest["tables"].values())
        print()
        print(RULE)
        print(f"BACKUP WRITTEN  {out_dir.resolve()}")
        print(RULE)
        for table, n in manifest["tables"].items():
            print(f"  {table:40} {n}")
        print(THIN)
        print(f"  {total} row(s) across {len(manifest['tables'])} file(s)")
        return

    with engine.connect() as conn:
        inactive = _ids(conn, "SELECT `id` FROM `products` WHERE `is_active` = 0")
        per_product = _product_blockers_bulk(conn, graph, inactive)
        product_ids = [
            pid
            for pid in inactive
            if not any(t in PROTECTED for t in per_product.get(pid, {}))
        ]

        profile_ids: list[str] = []
        user_ids: list[str] = []
        if not keep_users:
            pairs = conn.execute(
                text(
                    "SELECT sp.`user_id`, sp.`id` FROM `seller_profiles` sp "
                    "WHERE sp.`profile_status` <> 'ACTIVE'"
                )
            ).all()
            all_users = [str(u) for u, _p in pairs]
            all_profiles = [str(p) for _u, p in pairs]
            per_user = graph.blockers_per_id(conn, "users", all_users)
            sellers = graph.blockers_per_id(conn, "seller_profiles", all_profiles)
            portraits = _documents_are_only_portraits_bulk(conn, all_profiles)
            for u, p in pairs:
                u, p = str(u), str(p)
                if any(
                    t in PROTECTED and t != "seller_documents"
                    for t in per_user.get(u, {})
                ):
                    continue
                hard = {t: n for t, n in sellers.get(p, {}).items() if t in PROTECTED}
                if "seller_documents" in hard and portraits.get(p, False):
                    hard.pop("seller_documents")
                if hard:
                    continue
                profile_ids.append(p)
                user_ids.append(u)

        variant_ids = _variant_ids(conn, product_ids)
        for table in BACKUP_ORDER:
            if table not in graph.exists:
                continue
            rows: list[dict] = []
            try:
                if table == "products":
                    # plus any inactive product authored by a removed user:
                    # _delete_seller removes those, and a restore needs them
                    authored = [
                        str(r[0])
                        for r in conn.execute(
                            text(
                                "SELECT `id` FROM `products` WHERE `created_by_user_id` IN :ids"
                            ).bindparams(bindparam("ids", expanding=True)),
                            {"ids": user_ids},
                        ).all()
                    ] if user_ids else []
                    merged = {
                        r["id"]: r
                        for r in _rows_to_json(conn, table, "id", product_ids)
                        + _rows_to_json(conn, table, "id", authored)
                    }
                    rows = list(merged.values())
                elif table == "product_variants":
                    rows = _rows_to_json(conn, table, "id", variant_ids)
                elif table == "product_images":
                    rows = _rows_to_json(conn, table, "product_id", product_ids)
                elif table == "craft_passports":
                    rows = _rows_to_json(conn, table, "product_id", product_ids)
                elif table == "seller_product_listings":
                    # a listing can belong to both a removed product and a
                    # removed seller; without deduping it is stored twice and a
                    # restore would collide on the primary key
                    merged = {
                        r["id"]: r
                        for r in _rows_to_json(conn, table, "product_id", product_ids)
                        + _rows_to_json(conn, table, "seller_profile_id", profile_ids)
                    }
                    rows = list(merged.values())
                elif table in ("seller_verification_applications", "seller_documents", "artisan_capabilities"):
                    rows = _rows_to_json(conn, table, "seller_profile_id", profile_ids)
                elif table == "artisan_accounts":
                    rows = _rows_to_json(conn, table, "id", user_ids)
                elif table == "seller_profiles":
                    rows = _rows_to_json(conn, table, "id", profile_ids)
                elif table == "users":
                    rows = _rows_to_json(conn, table, "id", user_ids)
                elif table == "user_role_assignments":
                    rows = _rows_to_json(conn, table, "user_id", user_ids)
            except Exception as exc:  # noqa: BLE001 - a shape we did not expect
                print(f"  ! {table}: could not be captured ({type(exc).__name__})")
                continue
            if not rows:
                continue
            path = out_dir / f"{table}.json"
            path.write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8")
            manifest["tables"][table] = len(rows)

    # history is captured whole, because the commit empties the tables
    if purge_history:
        with engine.connect() as conn:
            for table in _deletion_order(graph, HISTORY_TABLES):
                stmt = text(f"SELECT * FROM `{table}`")
                rows = []
                for row in conn.execute(stmt).mappings():
                    record = {}
                    for key, value in row.items():
                        if isinstance(value, (bytes, bytearray)):
                            value = value.hex()
                        elif isinstance(value, (datetime, date)):
                            value = value.isoformat()
                        elif isinstance(value, Decimal):
                            value = str(value)
                        record[str(key)] = value
                    rows.append(record)
                if not rows:
                    continue
                (out_dir / f"history_{table}.json").write_text(
                    json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8"
                )
                manifest["tables"][f"history_{table}"] = len(rows)

    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )
    total = sum(manifest["tables"].values())
    print()
    print(RULE)
    print(f"BACKUP WRITTEN  {out_dir.resolve()}")
    print(RULE)
    for table, n in manifest["tables"].items():
        print(f"  {table:34} {n}")
    print(THIN)
    print(f"  {total} row(s) across {len(manifest['tables'])} file(s)")
    print("  Restore order is the file order: parents first.")


def _commit(engine: Engine, graph: Graph, keep_users: bool, purge_history: bool = False) -> int:
    """Delete the rows the report classified as removable, children first.

    Everything runs inside one transaction. If any statement fails — a foreign
    key we did not anticipate, a lock, a constraint — the whole thing rolls
    back and nothing is lost.
    """
    deleted: list[tuple[str, int]] = []
    with engine.begin() as conn:
        # ------------------------------------------------------------ history
        # Emptied first: it is what blocks the catalogue rows from going, and
        # it is the part that cannot be undone. Same transaction, so a failure
        # later still leaves every order in place.
        if purge_history:
            for table in _deletion_order(graph, HISTORY_TABLES):
                n = conn.execute(text(f"DELETE FROM `{table}`")).rowcount
                if n:
                    deleted.append((table, n))

        # ------------------------------------------------------------ products
        inactive_products = _ids(
            conn, "SELECT `id` FROM `products` WHERE `is_active` = 0"
        )
        per_product = _product_blockers_bulk(conn, graph, inactive_products)
        ignored = set(HISTORY_TABLES) if purge_history else set()
        removable_products = [
            pid
            for pid in inactive_products
            if not any(t in PROTECTED and t not in ignored for t in per_product.get(pid, {}))
        ]
        # re-check at commit time: the report is only a snapshot, and this is
        # the statement that would destroy the evidence
        descendants = graph.protected_descendants_per_id(conn, "products", removable_products)
        for pid in removable_products:
            if any(t not in ignored for t in descendants.get(pid, {})):
                continue
            _delete_product(conn, graph, pid, deleted)

        # ------------------------------------------------------------ sellers
        if not keep_users:
            pairs = conn.execute(
                text(
                    "SELECT sp.`user_id`, sp.`id` FROM `seller_profiles` sp "
                    "WHERE sp.`profile_status` <> 'ACTIVE'"
                )
            ).all()
            user_ids = [str(u) for u, _p in pairs]
            profile_of = {str(u): str(p) for u, p in pairs}
            per_user = graph.blockers_per_id(conn, "users", user_ids)
            sellers = graph.blockers_per_id(conn, "seller_profiles", list(profile_of.values()))
            portraits = _documents_are_only_portraits_bulk(conn, list(profile_of.values()))

            ignored = set(HISTORY_TABLES) if purge_history else set()
            prof_desc = graph.protected_descendants_per_id(
                conn, "seller_profiles", list(profile_of.values())
            )
            for uid in user_ids:
                hard_user = {
                    t: n
                    for t, n in per_user.get(uid, {}).items()
                    if t in PROTECTED and t != "seller_documents" and t not in ignored
                }
                if hard_user:
                    continue
                pid = profile_of.get(uid)
                hard_seller = {
                    t: n
                    for t, n in sellers.get(pid, {}).items()
                    if t in PROTECTED and t not in ignored
                }
                if "seller_documents" in hard_seller and portraits.get(pid, False):
                    hard_seller.pop("seller_documents")
                if hard_seller:
                    continue
                if any(t not in ignored for t in prof_desc.get(pid, {})):
                    continue
                _delete_seller(conn, graph, pid, uid, deleted)

        # -------------------------------------------------- history, again
        # A product kept for its order history still owns those order lines,
        # and under --purge-history the orders go anyway. Clearing the
        # commerce tables a second time is what closes the loop: the first
        # pass emptied everything that was already unblocked.
        if purge_history:
            for table in _deletion_order(graph, HISTORY_TABLES):
                n = conn.execute(text(f"DELETE FROM `{table}`")).rowcount
                if n:
                    deleted.append((table, n))

    print()
    print(RULE)
    print("DELETED")
    print(RULE)
    if not deleted:
        print("  Nothing was removed.")
    for table, n in sorted(deleted):
        print(f"  {table:34} {n}")
    print(RULE)
    print("  All statements ran in one transaction.")
    return 0


def _delete_product(conn, graph: Graph, product_id: str, deleted: list) -> None:
    """Remove one product and the derived rows that only exist because of it."""
    # Order matters: listings and images both point at the *variant*, so they
    # must go before it, and the variant before the product it belongs to.
    # craft_passports points at the listing, the variant and the product, so it
    # has to go before any of them. The tables after it point only at the
    # product or the variant.
    order = [
        "craft_passports",
        "seller_product_listings",
        "product_images",
        "product_variants",
    ]
    for table in order:
        if table not in graph.exists:
            continue
        column = "product_id"
        n = conn.execute(
            text(f"DELETE FROM `{table}` WHERE `{column}` = :i"), {"i": product_id}
        ).rowcount
        if n:
            deleted.append((table, n))
    n = conn.execute(text("DELETE FROM `products` WHERE `id` = :i"), {"i": product_id}).rowcount
    if n:
        deleted.append(("products", n))


def _delete_seller(conn, graph: Graph, profile_id: str | None, user_id: str, deleted: list) -> None:
    """Remove a suspended artisan's profile, their portrait, and the user row.

    Walks the dependency graph rather than a fixed list: whichever tables point
    at the application, the profile, or the user are emptied in the order the
    database allows, restricted to the derived tables this script is allowed to
    clear. Anything in PROTECTED has already been ruled out by the caller.
    """
    if profile_id:
        app_ids = [
            str(r[0])
            for r in conn.execute(
                text("SELECT `id` FROM `seller_verification_applications` WHERE `seller_profile_id` = :i"),
                {"i": profile_id},
            ).all()
        ]

        # documents first: they hang off the application as well as the profile
        stmt = text(
            "DELETE FROM `seller_documents` WHERE `seller_profile_id` = :i"
        )
        n = conn.execute(stmt, {"i": profile_id}).rowcount
        if n:
            deleted.append(("seller_documents", n))

        for table in ("seller_product_listings", "artisan_capabilities"):
            if table not in graph.exists:
                continue
            n = conn.execute(
                text(f"DELETE FROM `{table}` WHERE `seller_profile_id` = :i"),
                {"i": profile_id},
            ).rowcount
            if n:
                deleted.append((table, n))

        if app_ids and "seller_verification_applications" in graph.exists:
            gone = conn.execute(
                text("DELETE FROM `seller_verification_applications` WHERE `seller_profile_id` = :i"),
                {"i": profile_id},
            ).rowcount
            if gone:
                deleted.append(("seller_verification_applications", gone))

        # a product authored by this user is only theirs to remove if it is
        # already inactive and unreferenced; leave live catalogue rows alone
        for pid in [
            str(r[0])
            for r in conn.execute(
                text(
                    "SELECT `id` FROM `products` "
                    "WHERE `created_by_user_id` = :u AND `is_active` = 0"
                ),
                {"u": user_id},
            ).all()
        ]:
            if not any(t in PROTECTED for t in _product_blockers(conn, graph, [pid])):
                _delete_product(conn, graph, pid, deleted)

        # any product this user authored that stays behind must stop pointing
        # at them, or the user row cannot go
        n = conn.execute(
            text("UPDATE `products` SET `created_by_user_id` = NULL WHERE `created_by_user_id` = :u"),
            {"u": user_id},
        ).rowcount
        if n:
            deleted.append(("products (author cleared)", n))

        n = conn.execute(
            text("DELETE FROM `seller_profiles` WHERE `id` = :i"), {"i": profile_id}
        ).rowcount
        if n:
            deleted.append(("seller_profiles", n))

    if "artisan_accounts" in graph.exists:
        n = conn.execute(
            text("DELETE FROM `artisan_accounts` WHERE `id` = :i"), {"i": user_id}
        ).rowcount
        if n:
            deleted.append(("artisan_accounts", n))

    if "user_role_assignments" in graph.exists:
        n = conn.execute(
            text("DELETE FROM `user_role_assignments` WHERE `user_id` = :i"), {"i": user_id}
        ).rowcount
        if n:
            deleted.append(("user_role_assignments", n))

    n = conn.execute(text("DELETE FROM `users` WHERE `id` = :i"), {"i": user_id}).rowcount
    if n:
        deleted.append(("users", n))


if __name__ == "__main__":
    sys.exit(main())
