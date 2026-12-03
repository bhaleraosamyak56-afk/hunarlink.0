#!/usr/bin/env python3
"""Keep only the accounts that are still doing something, and prune the rest.

What survives
    the ADMIN accounts          the console would be unreachable without them
    ACTIVE artisan profiles     the six showcase sellers and the user behind each

Everything else in `users` is removed, together with any row that still points
at it. Empty tables cost nothing to clear; the danger is a table nobody
thought of, so nothing here is hand-written: the foreign keys are read from the
database and the rows that would block a delete are cleared in dependency
order, inside one transaction.

Refuses to run
    if the surviving set is empty, or if no ADMIN account survives: that is
    how you lock yourself out of the console permanently.

Usage
    python scripts/prune_users.py              # report only
    python scripts/prune_users.py --commit     # do it
"""
from __future__ import annotations

import argparse
import os
import sys
from collections import defaultdict
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))
if Path.cwd().resolve() != BACKEND_ROOT:
    os.chdir(BACKEND_ROOT)

from sqlalchemy import bindparam, text  # noqa: E402
from sqlalchemy.engine import Engine  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.core.database import create_db_engine  # noqa: E402

RULE = "=" * 78
THIN = "-" * 78

KEEP_SQL = """
SELECT u.`id`, u.`email`, u.`account_role`, 'admin account' AS why
FROM `users` u
WHERE UPPER(u.`account_role`) = 'ADMIN'
   OR EXISTS (SELECT 1 FROM `admin_credentials` ac WHERE ac.`user_id` = u.`id`)
UNION
SELECT u.`id`, u.`email`, u.`account_role`, 'active artisan' AS why
FROM `users` u
JOIN `seller_profiles` sp ON sp.`user_id` = u.`id`
WHERE sp.`profile_status` = 'ACTIVE'
"""


class Children:
    """Which tables point at `users`, and how the delete behaves."""

    def __init__(self, engine: Engine) -> None:
        self.exists: set[str] = set()
        self.refs: list[tuple[str, str, str]] = []  # (table, column, rule)
        with engine.connect() as conn:
            if engine.dialect.name == "mysql":
                self.exists = {
                    t.lower()
                    for t in conn.execute(
                        text(
                            "SELECT TABLE_NAME FROM information_schema.TABLES "
                            "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_TYPE = 'BASE TABLE'"
                        )
                    ).scalars().all()
                }
                rows = conn.execute(
                    text(
                        """
                        SELECT k.TABLE_NAME, k.COLUMN_NAME, r.DELETE_RULE
                        FROM information_schema.KEY_COLUMN_USAGE k
                        JOIN information_schema.REFERENTIAL_CONSTRAINTS r
                          ON r.CONSTRAINT_NAME = k.CONSTRAINT_NAME
                         AND r.CONSTRAINT_SCHEMA = k.CONSTRAINT_SCHEMA
                        WHERE k.TABLE_SCHEMA = DATABASE()
                          AND k.REFERENCED_TABLE_NAME = 'users'
                        """
                    )
                ).all()
                self.refs = [
                    (t.lower(), c.lower(), (rule or "RESTRICT").upper())
                    for t, c, rule in rows
                ]
            else:
                self.exists = {
                    t.lower()
                    for t in conn.execute(
                        text("SELECT name FROM sqlite_master WHERE type='table'")
                    ).scalars().all()
                }
                for table in sorted(self.exists):
                    for fk in conn.execute(text(f"PRAGMA foreign_key_list('{table}')")):
                        if (fk[2] or "").lower() == "users":
                            self.refs.append(
                                (table, fk[3].lower(), (fk[6] or "RESTRICT").upper())
                            )
        # one entry per (table, column); SET NULL and SET DEFAULT both leave the
        # row in place with the reference cleared
        seen = set()
        deduped = []
        for table, column, rule in self.refs:
            if (table, column) in seen:
                continue
            seen.add((table, column))
            deduped.append((table, column, rule))
        self.refs = deduped

    def blocking(self) -> list[str]:
        return sorted({t for t, _c, r in self.refs if r not in ("CASCADE", "SET NULL", "SET DEFAULT")})

    def clearing_order(self) -> list[str]:
        """Blocking tables, ordered so a child is emptied before its parent.

        Computed over the live graph: a support_ticket_messages row points at a
        ticket, which points at a user, so the messages go first.
        """
        blocking = set(self.blocking())
        children: dict[str, list[str]] = defaultdict(list)
        # The whole graph, not just the tables that point at `users`: a
        # seller_profiles row owns seller_documents rows, and the profile
        # cannot go until they do.
        lowered = set(blocking)
        for parent, kids in (getattr(self, "graph", {}) or {}).items():
            for kid in kids:
                if kid in lowered:
                    children[parent].append(kid)
        order: list[str] = []
        seen: set[str] = set()

        def visit(t: str, stack: set[str]) -> None:
            if t in seen or t in stack:
                return
            stack.add(t)
            for kid in children.get(t, []):
                visit(kid, stack)
            stack.discard(t)
            if t not in seen:
                seen.add(t)
                order.append(t)

        for t in blocking:
            visit(t, set())
        return order


def _edges(engine: Engine) -> list[tuple[str, str, str, str]]:
    """Every foreign key as (child_table, child_col, parent_table, parent_col)."""
    edges: list[tuple[str, str, str, str]] = []
    with engine.connect() as conn:
        if engine.dialect.name == "mysql":
            rows = conn.execute(
                text(
                    "SELECT TABLE_NAME, COLUMN_NAME, REFERENCED_TABLE_NAME, "
                    "       REFERENCED_COLUMN_NAME, DELETE_RULE "
                    "FROM information_schema.KEY_COLUMN_USAGE k "
                    "JOIN information_schema.REFERENTIAL_CONSTRAINTS r "
                    "  ON r.CONSTRAINT_NAME = k.CONSTRAINT_NAME "
                    " AND r.CONSTRAINT_SCHEMA = k.CONSTRAINT_SCHEMA "
                    "WHERE k.TABLE_SCHEMA = DATABASE() AND k.REFERENCED_TABLE_NAME IS NOT NULL"
                )
            ).all()
            for child, ccol, parent, pcol, rule in rows:
                # ON DELETE CASCADE/SET NULL already handles it at the database
                if (rule or "RESTRICT").upper() in ("CASCADE", "SET NULL", "SET DEFAULT"):
                    continue
                edges.append((child.lower(), ccol.lower(), parent.lower(), pcol.lower()))
        else:
            tables = [
                t for (t,) in conn.execute(
                    text("SELECT name FROM sqlite_master WHERE type='table'")
                ).all()
            ]
            for child in tables:
                for fk in conn.execute(text(f"PRAGMA foreign_key_list('{child}')")):
                    if (fk[6] or "RESTRICT").upper() in ("CASCADE", "SET NULL", "SET DEFAULT"):
                        continue
                    if not (fk[2] and fk[4]):
                        continue
                    edges.append((child.lower(), fk[3].lower(), fk[2].lower(), fk[4].lower()))
    return edges


def _order_steps(steps: list[tuple[str, str, list[str]]]) -> list[tuple[str, str, list[str]]]:
    """Order the deletes so a child table is always emptied before its parent.

    Discovery order is a breadth-first walk and is NOT a valid delete order:
    retail_orders is reached before retail_order_items but has to go after it.
    So sort topologically on the foreign keys between the tables in the set.
    """
    tables = []
    seen = set()
    for t, _c, _ids in steps:
        if t not in seen:
            seen.add(t)
            tables.append(t)

    # table -> set of tables it depends on (that must be deleted first)
    depends: dict[str, set[str]] = {t: set() for t in tables}
    for child, _ccol, parent, _pcol in _ORDER_EDGES:
        if child in depends and parent in depends and child != parent:
            # `parent` must outlive `child`, so the child is deleted first
            depends[parent].add(child)
            # (kept explicit: parent waits for child)

    ordered: list[str] = []
    done: set[str] = set()
    while len(ordered) < len(tables):
        progressed = False
        for t in tables:
            if t in done:
                continue
            if depends[t] - done:
                continue
            ordered.append(t)
            done.add(t)
            progressed = True
        if not progressed:  # cycle: take the rest in discovery order
            for t in tables:
                if t not in done:
                    ordered.append(t)
                    done.add(t)
            break

    by_table = {t: (col, ids) for t, col, ids in steps}
    return [(t, by_table[t][0], by_table[t][1]) for t in ordered]


_ORDER_EDGES: list[tuple[str, str, str, str]] = []


def plan_or_commit(engine: Engine, commit: bool) -> int:
    with engine.connect() as conn:
        keep = conn.execute(text(KEEP_SQL)).all()
        total = conn.execute(text("SELECT COUNT(*) FROM `users`")).scalar() or 0

    keep_ids = [str(r[0]) for r in keep]
    print(RULE)
    print("PRUNE USERS")
    print(RULE)
    print(f"  users total          {total}")
    print(f"  keeping              {len(keep)}")
    print(f"  removing             {int(total) - len(keep)}")
    print(THIN)
    for _uid, email, role, why in keep:
        print(f"  KEEP  {str(email):48} {role:8} {why}")

    if not any(str(r[3]) == "admin account" for r in keep):
        print()
        print("  REFUSING: no ADMIN account would survive. That locks you out of /admin.")
        return 1

    with engine.connect() as conn:
        removed_ids = [
            str(r[0])
            for r in conn.execute(
                text("SELECT `id` FROM `users` WHERE `id` NOT IN :ids").bindparams(
                    bindparam("ids", expanding=True)
                ),
                {"ids": keep_ids},
            ).all()
        ]

    if not removed_ids:
        print()
        print("  Nothing to remove: every account is an admin or an active artisan.")
        return 0

    with engine.connect() as conn:
        steps, _ = _plan_in_conn(conn, removed_ids)
    print()
    print("ROWS POINTING AT THE REMOVED ACCOUNTS")
    print(THIN)
    if not steps:
        print("  none — every referencing table is already empty")
    for table, _column, ids in steps:
        print(f"  WOULD CLEAR  {table:42} {len(ids):>6}")
    print(THIN)
    print(f"  {sum(len(ids) for _t, _c, ids in steps)} row(s) across "
          f"{len(steps)} table(s)")
    print()
    print("KEPT")
    print("  Rows belonging to the survivors are left alone: admin_credentials,")
    print("  admin_profiles, admin_user_roles, user_role_assignments, seller_profiles")
    print("  and everything under them. Only the removed accounts' rows are cleared.")

    if not commit:
        print()
        print("Nothing was changed. Re-run with --commit to perform the deletions above.")
        return 0

    cleared: list[tuple[str, int]] = []
    with engine.begin() as conn:
        # Re-derive the plan inside the transaction so the ids and the deletes
        # describe the same rows. Deepest table first is already the order.
        steps_in_tx, _ = _plan_in_conn(conn, removed_ids)
        for table, column, ids in steps_in_tx:
            n = conn.execute(
                text(f"DELETE FROM `{table}` WHERE `{column}` IN :ids").bindparams(
                    bindparam("ids", expanding=True)
                ),
                {"ids": ids},
            ).rowcount
            if n:
                cleared.append((table, n))

        removed = conn.execute(
            text("DELETE FROM `users` WHERE `id` NOT IN :ids").bindparams(
                bindparam("ids", expanding=True)
            ),
            {"ids": keep_ids},
        ).rowcount
        left = conn.execute(text("SELECT COUNT(*) FROM `users`")).scalar() or 0

    print()
    print(RULE)
    print("PRUNED")
    print(RULE)
    for table, n in cleared:
        print(f"  {table:42} {n}")
    print(f"  {'users removed':42} {removed}")
    print(THIN)
    print(f"  users left: {left}")
    print("  All statements ran in one transaction.")
    return 0


def _plan_in_conn(conn, removed_ids: list[str]) -> tuple[list[tuple[str, str, list[str]]], int]:
    """The concrete rows to delete, children before parents, with their ids.

    Walks out from the removed users along every RESTRICT foreign key and
    collects the child table's PRIMARY KEY at each step, not the value in the
    foreign-key column: the latter is the parent's id, and using it to descend
    finds nothing at the next level. Deletes are then by primary key, which is
    unambiguous, and the order is a topological sort over the live graph.
    """
    edges = _edges(conn.engine)
    _ORDER_EDGES[:] = edges

    by_parent: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for child, ccol, parent, _pcol in edges:
        if child != parent:
            by_parent[parent].append((child, ccol))

    steps: list[tuple[str, str, list[str]]] = []
    visited: set[tuple[str, str]] = set()
    frontier: list[tuple[str, list[str]]] = [("users", removed_ids)]
    budget = 300_000

    for _depth in range(12):
        if not frontier:
            break
        nxt: list[tuple[str, list[str]]] = []
        for parent, ids in frontier:
            if not ids or budget <= 0:
                continue
            for child, ccol in by_parent.get(parent, []):
                key = (child, ccol)
                if key in visited:
                    continue
                visited.add(key)
                try:
                    rows = conn.execute(
                        text(f"SELECT `id` FROM `{child}` WHERE `{ccol}` IN :ids").bindparams(
                            bindparam("ids", expanding=True)
                        ),
                        {"ids": ids},
                    ).all()
                except Exception:  # noqa: BLE001 - a shape we cannot walk is skipped
                    continue
                found = [str(r[0]) for r in rows if r[0] is not None]
                budget -= len(found)
                if not found:
                    continue
                steps.append((child, "id", found))
                nxt.append((child, found))
        frontier = nxt

    return _order_steps(steps), 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--commit", action="store_true", help="actually delete (default is a report)")
    args = parser.parse_args()

    engine = create_db_engine(get_settings())
    print(f"Database: {engine.dialect.name}  ({engine.url.render_as_string(hide_password=True)})")
    if engine.dialect.name != "mysql":
        print("  NOTE: not MySQL. Check backend/.env if you meant to reach TiDB.")
    return plan_or_commit(engine, args.commit)


if __name__ == "__main__":
    sys.exit(main())
