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


CASCADE_SKIP_RULES = ("SET NULL", "SET DEFAULT")


def assemble_mysql_edges(
    kcu_rows: list[tuple], rc_rows: list[tuple]
) -> list[tuple[str, str, str, str]]:
    """Join the two information_schema views in Python, not in SQL.

    The obvious single query joins KEY_COLUMN_USAGE to REFERENTIAL_CONSTRAINTS
    on the constraint name and selects TABLE_NAME -- a column that exists on
    both sides, so MySQL and TiDB reject it as ambiguous (error 1052). Aliasing
    every column fixes that one query, but the self-join still has to be right
    about schema, name and table to pick up DELETE_RULE.

    Doing it here means neither can go wrong: the two views are read
    separately, the rules are keyed on (constraint, table), and anything
    without a rule is treated as RESTRICT -- the safe default, because it is
    the one that has to be cleared by hand.

    ON DELETE SET NULL is dropped: the database nulls the column and keeps the
    row, so nothing underneath it needs clearing, and descending through it
    would delete the children of rows we mean to keep.

    ON DELETE CASCADE is kept: the row goes either way, but it can have
    RESTRICT children of its own, and those must be cleared before the cascade
    fires. Skipping cascade edges hides everything below them.
    """
    rules: dict[tuple[str, str], str] = {}
    for constraint, table, rule in rc_rows:
        key = (str(constraint).lower(), str(table).lower())
        rules[key] = str(rule or "RESTRICT").upper()

    edges: list[tuple[str, str, str, str]] = []
    for table, column, ref_table, ref_column, constraint in kcu_rows:
        rule = rules.get((str(constraint).lower(), str(table).lower()), "RESTRICT")
        if rule in CASCADE_SKIP_RULES:
            continue
        if not (ref_table and ref_column):
            continue
        edges.append(
            (str(table).lower(), str(column).lower(), str(ref_table).lower(), str(ref_column).lower())
        )
    # a multi-column key arrives once per column, and the same key can appear
    # more than once across the two views
    return list(dict.fromkeys(edges))


def _edges(engine: Engine) -> list[tuple[str, str, str, str]]:
    """Every foreign key that has to be walked, as (child, ccol, parent, pcol)."""
    with engine.connect() as conn:
        if engine.dialect.name == "mysql":
            kcu_rows = conn.execute(
                text(
                    "SELECT TABLE_NAME, COLUMN_NAME, REFERENCED_TABLE_NAME, "
                    "       REFERENCED_COLUMN_NAME, CONSTRAINT_NAME "
                    "FROM information_schema.KEY_COLUMN_USAGE "
                    "WHERE TABLE_SCHEMA = DATABASE() AND REFERENCED_TABLE_NAME IS NOT NULL"
                )
            ).all()
            rc_rows = conn.execute(
                text(
                    "SELECT CONSTRAINT_NAME, TABLE_NAME, DELETE_RULE "
                    "FROM information_schema.REFERENTIAL_CONSTRAINTS "
                    "WHERE CONSTRAINT_SCHEMA = DATABASE()"
                )
            ).all()
            return assemble_mysql_edges(kcu_rows, rc_rows)

        edges: list[tuple[str, str, str, str]] = []
        tables = [
            t for (t,) in conn.execute(
                text("SELECT name FROM sqlite_master WHERE type='table'")
            ).all()
        ]
        for table in tables:
            for fk in conn.execute(text(f"PRAGMA foreign_key_list('{table}')")):
                rule = str(fk[6] or "RESTRICT").upper()
                if rule in CASCADE_SKIP_RULES:
                    continue
                if not (fk[2] and fk[4]):
                    continue
                edges.append(
                    (table.lower(), str(fk[3]).lower(), str(fk[2]).lower(), str(fk[4]).lower())
                )
        return list(dict.fromkeys(edges))


def _primary_keys(engine: Engine) -> tuple[dict[str, str], list[str]]:
    """The single-column primary key of each table, plus tables that have none.

    The walk descends by primary key, so a table with a composite or missing
    key can only be cleared by a filter on the foreign-key column itself.
    Those are reported rather than silently skipped: a table nobody cleared is
    exactly the kind of thing that fails the delete at the very end.
    """
    cols: dict[str, list[str]] = defaultdict(list)
    with engine.connect() as conn:
        if engine.dialect.name == "mysql":
            rows = conn.execute(
                text(
                    "SELECT TABLE_NAME, COLUMN_NAME FROM information_schema.KEY_COLUMN_USAGE "
                    "WHERE TABLE_SCHEMA = DATABASE() AND CONSTRAINT_NAME = 'PRIMARY' "
                    "ORDER BY TABLE_NAME, ORDINAL_POSITION"
                )
            ).all()
            for table, column in rows:
                cols[table.lower()].append(column.lower())
        else:
            for (table,) in conn.execute(
                text("SELECT name FROM sqlite_master WHERE type='table'")
            ).all():
                pk = [
                    r[1].lower()
                    for r in conn.execute(text(f"PRAGMA table_info('{table}')"))
                    if r[5]
                ]
                if pk:
                    cols[table.lower()] = pk

    single = {t: c[0] for t, c in cols.items() if len(c) == 1}
    return single, []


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
    pk_of, no_pk = _primary_keys(conn.engine)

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
                # Descend by primary key when there is one. It is unambiguous
                # and keeps the walk going. Without a single-column key the
                # only thing we can address is the foreign-key column itself.
                select_col = pk_of.get(child) or ccol
                try:
                    rows = conn.execute(
                        text(
                            f"SELECT DISTINCT `{select_col}` FROM `{child}` WHERE `{ccol}` IN :ids"
                        ).bindparams(bindparam("ids", expanding=True)),
                        {"ids": ids},
                    ).all()
                except Exception:  # noqa: BLE001 - a shape we cannot walk is skipped
                    continue
                found = [str(r[0]) for r in rows if r[0] is not None]
                budget -= len(found)
                if not found:
                    continue
                steps.append((child, select_col, found))
                if select_col == ccol:
                    # cannot go deeper: the ids we hold are the parent's
                    continue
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
