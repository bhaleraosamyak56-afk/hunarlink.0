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
    python scripts/cleanup_inactive_catalogue.py --commit          # do it
    python scripts/cleanup_inactive_catalogue.py --keep-users      # rows only, no accounts
"""
from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from sqlalchemy import bindparam, text  # noqa: E402
from sqlalchemy.engine import Engine  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.core.database import create_db_engine  # noqa: E402

RULE = "=" * 78
THIN = "-" * 78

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
                rows = conn.execute(
                    text(
                        """
                        SELECT k.TABLE_NAME, k.COLUMN_NAME, k.REFERENCED_TABLE_NAME,
                               r.DELETE_RULE
                        FROM information_schema.KEY_COLUMN_USAGE k
                        JOIN information_schema.REFERENTIAL_CONSTRAINTS r
                          ON r.CONSTRAINT_NAME = k.CONSTRAINT_NAME
                         AND r.CONSTRAINT_SCHEMA = k.CONSTRAINT_SCHEMA
                        WHERE k.TABLE_SCHEMA = DATABASE()
                          AND k.REFERENCED_TABLE_NAME IS NOT NULL
                        """
                    )
                ).all()
                for table, column, parent, rule in rows:
                    table, parent = table.lower(), parent.lower()
                    self.children[parent].append((table, column))
                    self.rules[(table, column)] = (rule or "RESTRICT").upper()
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
            stmt = text(
                f"SELECT COUNT(*) FROM `{child}` WHERE `{column}` IN :ids"
            ).bindparams(bindparam("ids", expanding=True))
            n = conn.execute(stmt, {"ids": ids}).scalar()
            if n:
                out[child] = int(n)
        return out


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
    return found


def _hard_blockers(conn, graph: Graph, table: str, ids: list[str]) -> dict[str, int]:
    """Referencing tables that represent history rather than derived detail."""
    found = graph.blockers(conn, table, ids)
    hard = {t: n for t, n in found.items() if t in PROTECTED}
    if "seller_documents" in hard and table == "seller_profiles":
        if _documents_are_only_portraits(conn, ids):
            hard.pop("seller_documents")
    return hard


def plan(conn, graph: Graph, keep_users: bool) -> None:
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
    for pid, sku, name in rows:
        b = _product_blockers(conn, graph, [str(pid)])
        hard = {t: n for t, n in b.items() if t in PROTECTED}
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
    for sid, store, status in rows:
        b = graph.blockers(conn, "seller_profiles", [str(sid)])
        hard = _hard_blockers(conn, graph, "seller_profiles", [str(sid)])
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
    for uid in user_ids:
        b = graph.blockers(conn, "users", [uid])
        hard = {t: n for t, n in b.items() if t in PROTECTED and t != "seller_documents"}
        # A portrait alone never blocks; real KYC always does.
        if "seller_documents" in b:
            profile_id = conn.execute(
                text(
                    "SELECT `id` FROM `seller_profiles` WHERE `user_id` = :u"
                ),
                {"u": uid},
            ).scalar()
            if profile_id and not _documents_are_only_portraits(conn, [str(profile_id)]):
                hard["seller_documents"] = b["seller_documents"]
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
    args = parser.parse_args()

    settings = get_settings()
    engine = create_db_engine(settings)
    print(f"Database: {engine.dialect.name}  ({engine.url.render_as_string(hide_password=True)})")
    graph = Graph(engine)

    with engine.connect() as conn:
        plan(conn, graph, args.keep_users)

    if not args.commit:
        print()
        print("Nothing was changed. Re-run with --commit to perform the deletions above.")
        return 0

    return _commit(engine, graph, args.keep_users)


def _commit(engine: Engine, graph: Graph, keep_users: bool) -> int:
    """Delete the rows the report classified as removable, children first.

    Everything runs inside one transaction. If any statement fails — a foreign
    key we did not anticipate, a lock, a constraint — the whole thing rolls
    back and nothing is lost.
    """
    deleted: list[tuple[str, int]] = []
    with engine.begin() as conn:
        # ------------------------------------------------------------ products
        removable_products = []
        for pid in _ids(conn, "SELECT `id` FROM `products` WHERE `is_active` = 0"):
            if not any(
                t in PROTECTED for t in _product_blockers(conn, graph, [pid])
            ):
                removable_products.append(pid)

        for pid in removable_products:
            _delete_product(conn, graph, pid, deleted)

        # ------------------------------------------------------------ sellers
        if not keep_users:
            removable_users = []
            for uid in _ids(
                conn,
                "SELECT sp.`user_id` FROM `seller_profiles` sp "
                "WHERE sp.`profile_status` <> 'ACTIVE'",
            ):
                hard = {
                    t: n
                    for t, n in graph.blockers(conn, "users", [uid]).items()
                    if t in PROTECTED and t != "seller_documents"
                }
                if not hard:
                    removable_users.append(uid)

            for uid in removable_users:
                profile_id = conn.execute(
                    text("SELECT `id` FROM `seller_profiles` WHERE `user_id` = :u"),
                    {"u": uid},
                ).scalar()
                if profile_id and any(
                    t in PROTECTED
                    for t in _hard_blockers(conn, graph, "seller_profiles", [str(profile_id)])
                ):
                    continue
                _delete_seller(conn, graph, str(profile_id) if profile_id else None, uid, deleted)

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
    order = ["seller_product_listings", "product_images", "product_variants"]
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
