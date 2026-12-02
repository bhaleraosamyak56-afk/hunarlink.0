#!/usr/bin/env python3
"""Find (and optionally restore) real artisans suspended by the buggy prune.

Background
    The first version of the catalogue prune suspended *every* ACTIVE seller
    profile outside the seed file. Seeded profiles are UUIDv5; anything created
    at runtime — a genuine artisan who registered on the site and was approved
    by an administrator — is UUIDv4. So the buggy run took real workshops
    offline along with the 47 obsolete seeded ones.

    That version is fixed: the prune now touches only UUIDv5 rows. But a profile
    it already suspended stays suspended until something puts it back, and
    nothing in the shop does that automatically.

Why a UUIDv4 SUSPENDED profile is safe to restore
    The buggy prune only ever wrote `profile_status = "SUSPENDED"` to rows that
    were already `"ACTIVE"` at that moment. A row that is UUIDv4 *and* currently
    SUSPENDED was therefore a live, approved workshop — not an applicant (those
    sit at DRAFT) and not a seeded row (those are UUIDv5, and the 47 we meant to
    retire should stay retired).

Usage, from the `backend/` directory:

    python scripts/restore_real_artisans.py            # list, change nothing
    python scripts/restore_real_artisans.py --restore  # put them back

Read the list before you pass --restore: an administrator who suspended a real
artisan by hand for misconduct would look identical to the bug's victims, and
this script cannot tell the two apart.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import create_db_engine
from app.models.core_models import SellerProfile, User


def _uuid_version(value: str | None) -> str:
    """Version nibble of a UUID string: '4' for runtime rows, '5' for seeded."""
    text = str(value or "")
    return text[14:15] if len(text) > 15 else "?"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument(
        "--restore",
        action="store_true",
        help="set the listed profiles back to ACTIVE (default is to only list them)",
    )
    args = parser.parse_args()

    settings = get_settings()
    engine = create_db_engine(settings)
    print(f"Target database: {engine.dialect.name}  ({engine.url.render_as_string(hide_password=True)})")
    print()

    with Session(engine) as db:
        rows = db.execute(
            select(SellerProfile, User)
            .join(User, User.id == SellerProfile.user_id)
            .where(SellerProfile.profile_status == "SUSPENDED")
        ).all()

        candidates = [(sp, u) for sp, u in rows if _uuid_version(sp.id) == "4"]
        seeded = [sp for sp, _ in rows if _uuid_version(sp.id) == "5"]

        print(f"Suspended profiles: {len(rows)}")
        print(f"  seeded (UUIDv5, the obsolete catalogue): {len(seeded)}  -> stays retired")
        print(f"  runtime (UUIDv4, real registrations)   : {len(candidates)}")
        print()

        if not candidates:
            print("Nothing to restore. Every suspended profile looks like a seeded row.")
            return 0

        print("These were live workshops before the buggy prune:")
        for sp, user in candidates:
            print(f"  {sp.store_name}")
            print(f"    id            {sp.id}")
            print(f"    email         {user.email}")
            print(f"    craft         {sp.craft_specialty}  ·  {sp.workshop_district}")
            print(f"    verification  {sp.verification_status}")
            print(f"    created       {sp.created_at}")
            print()

        if not args.restore:
            print("Nothing was changed. Re-run with --restore to set these back to ACTIVE.")
            print("Check the list first: a profile an admin suspended deliberately looks the same.")
            return 0

        for sp, _user in candidates:
            sp.profile_status = "ACTIVE"
        db.commit()
        print(f"Restored {len(candidates)} profile(s) to ACTIVE.")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
