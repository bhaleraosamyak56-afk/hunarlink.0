#!/usr/bin/env python3
"""Re-grant the DIRECT_SELLER role to artisans whose grant was wiped.

Why the shelf is empty
    The public catalogue endpoint does not show every ACTIVE listing. It shows
    the listings whose seller holds an ACTIVE `DIRECT_SELLER` grant in
    `user_role_assignments` (see `_filter_active_direct_seller_user_ids` in the
    storefront router). That is a deliberate filter, not a bug:

        a listing is public only while the artisan behind it is still entitled
        to sell.

    So a table full of products with no role grants renders as "No Matching
    Heirloom Crafts Found" and "Showing all 0". Nothing is slow, nothing is
    down -- the endpoint answers 200 with an empty array, which is why the
    frontend never surfaced an error.

    `user_role_assignments` is exactly the table the `--reset` path emptied
    while chasing the /admin 403. That reset is what took the shelf down.

What this does
    Finds every seller profile that is ACTIVE and APPROVED, and re-grants
    DIRECT_SELLER to the user behind it if the grant is missing or not ACTIVE.
    Existing grants are left alone, and no other table is touched -- in
    particular no ids are rewritten, so every /product?id=... link keeps
    working.

    It does NOT touch profile_status, verification_status or product rows. If
    artisans are also suspended or listings are inactive, that is a different
    fault with a different fix, and this script says so instead of guessing.

Usage, from `backend/`:

    python scripts/repair_seller_roles.py            # report only
    python scripts/repair_seller_roles.py --commit   # apply
"""
from __future__ import annotations

import argparse
import os
import sys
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

ROLE_CODE = "DIRECT_SELLER"

# Sellers the catalogue endpoint is willing to show, before the role check.
ELIGIBLE_SELLERS_SQL = """
SELECT sp.`id` AS seller_id,
       sp.`user_id` AS user_id,
       sp.`store_name` AS store_name,
       u.`email` AS email,
       u.`account_status` AS account_status
FROM `seller_profiles` sp
JOIN `users` u ON u.`id` = sp.`user_id`
WHERE sp.`profile_status` = 'ACTIVE'
  AND sp.`verification_status` = 'APPROVED'
  AND u.`account_status` = 'ACTIVE'
ORDER BY sp.`store_name`
"""

GRANTS_SQL = """
SELECT ura.`user_id`, ura.`assignment_status`
FROM `user_role_assignments` ura
JOIN `platform_roles` pr ON pr.`id` = ura.`platform_role_id`
WHERE pr.`code` = :code
"""

# Everything the endpoint needs, counted so a partial fix is obvious.
DIAG_SQL = {
    "listings ACTIVE": "SELECT COUNT(*) FROM `seller_product_listings` WHERE `listing_status` = 'ACTIVE'",
    "products is_active": "SELECT COUNT(*) FROM `products` WHERE `is_active` = 1",
    "products APPROVED": "SELECT COUNT(*) FROM `products` WHERE `approval_status` = 'APPROVED'",
    "seller profiles ACTIVE": "SELECT COUNT(*) FROM `seller_profiles` WHERE `profile_status` = 'ACTIVE'",
    "profiles APPROVED": "SELECT COUNT(*) FROM `seller_profiles` WHERE `verification_status` = 'APPROVED'",
    "users ACTIVE": "SELECT COUNT(*) FROM `users` WHERE `account_status` = 'ACTIVE'",
}


def _grant_rows(conn) -> dict[str, str]:
    return {str(r[0]): str(r[1]) for r in conn.execute(text(GRANTS_SQL), {"code": ROLE_CODE}).all()}


def _role_id(conn) -> str | None:
    row = conn.execute(
        text("SELECT `id` FROM `platform_roles` WHERE `code` = :code"), {"code": ROLE_CODE}
    ).first()
    return str(row[0]) if row else None


def _diagnose(conn) -> None:
    print("WHERE THE FILTER CURRENTLY STANDS")
    print(THIN)
    for label, sql in DIAG_SQL.items():
        try:
            n = conn.execute(text(sql)).scalar() or 0
        except Exception as exc:  # noqa: BLE001 - a table may not exist on this schema
            print(f"  {label:28} (skipped: {type(exc).__name__})")
            continue
        print(f"  {label:28} {n}")
    print(THIN)


def plan_or_commit(engine: Engine, commit: bool) -> int:
    with engine.connect() as conn:
        _diagnose(conn)

        eligible = conn.execute(text(ELIGIBLE_SELLERS_SQL)).all()
        grants = _grant_rows(conn)
        role_id = _role_id(conn)

        missing = [row for row in eligible if grants.get(str(row[1])) != "ACTIVE"]
        suspended = [row for row in eligible if grants.get(str(row[1])) == "SUSPENDED"]

        print()
        print(RULE)
        print("REPAIR SELLER ROLES")
        print(RULE)
        print(f"  eligible sellers       {len(eligible)}   (ACTIVE + APPROVED + ACTIVE user)")
        print(f"  holding {ROLE_CODE:<15} {len(eligible) - len(missing)}")
        print(f"  needing a grant        {len(missing)}")
        if suspended:
            print(f"     of which SUSPENDED  {len(suspended)}   (will be reactivated)")
        print(THIN)

        for row in missing:
            current = grants.get(str(row[1]), "MISSING")
            print(f"  GRANT  {str(row[2])[:44]:44} {current}")

        if not missing:
            print()
            print("  Nothing to repair: every eligible seller already holds the role.")
            if not eligible:
                print("  But NO seller is eligible either — that points at a different")
                print("  fault (profiles suspended, or no profiles at all). Re-run the")
                print("  diagnostics above before assuming this script can help.")
            return 0

        if role_id is None:
            print()
            print(f"  REFUSING: no `platform_roles` row with code {ROLE_CODE} exists.")
            print("  Creating role rows is the seeder's job, not this script's; granting")
            print("  against a missing role id would write a dangling assignment.")
            return 1

        if not commit:
            print()
            print("Nothing was changed. Re-run with --commit to grant the roles above.")
            return 0

        with engine.begin() as tx:
            reactivated = 0
            inserted = 0
            for row in missing:
                user_id = str(row[1])
                if grants.get(user_id) == "SUSPENDED":
                    tx.execute(
                        text(
                            "UPDATE `user_role_assignments` SET `assignment_status` = 'ACTIVE' "
                            "WHERE `user_id` = :uid AND `platform_role_id` = :rid"
                        ),
                        {"uid": user_id, "rid": role_id},
                    )
                    reactivated += 1
                else:
                    # The id is derived from the user and the role, so re-running
                    # this after a partial failure cannot create a second grant.
                    tx.execute(
                        text(
                            "INSERT INTO `user_role_assignments` "
                            "(`id`, `user_id`, `platform_role_id`, `assignment_status`, `granted_at`, `created_at`) "
                            "VALUES (:id, :uid, :rid, 'ACTIVE', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
                        ),
                        {"id": f"repair-{user_id}-{role_id}"[:64], "uid": user_id, "rid": role_id},
                    )
                    inserted += 1

        print()
        print(RULE)
        print("REPAIRED")
        print(RULE)
        print(f"  grants inserted        {inserted}")
        print(f"  grants reactivated     {reactivated}")
        print(THIN)
        print("  Reload the storefront. The shelf reads from this table on every load.")

    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--commit", action="store_true", help="actually grant (default is a report)")
    args = parser.parse_args()

    engine = create_db_engine(get_settings())
    print(f"Database: {engine.dialect.name}  ({engine.url.render_as_string(hide_password=True)})")
    if engine.dialect.name != "mysql":
        print("  NOTE: not MySQL. Check backend/.env if you meant to reach TiDB.")
    return plan_or_commit(engine, args.commit)


if __name__ == "__main__":
    sys.exit(main())
