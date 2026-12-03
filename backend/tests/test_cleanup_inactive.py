"""The cleanup script must never destroy history, only unused rows.

Run against a real seeded copy of the database, so the foreign keys and
constraints are the genuine ones rather than a hand-built approximation.
"""
from __future__ import annotations

import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

from sqlalchemy import create_engine, text

BACKEND = Path(__file__).resolve().parents[1]
SCRIPT = BACKEND / "scripts" / "cleanup_inactive_catalogue.py"


def _seeded_copy(target: Path) -> Path:
    """Build a database with one retireable and one historic inactive row."""
    from scripts.seed_real_artisans import seed_artisans_and_catalog
    from sqlalchemy.orm import Session

    from app.models.base import Base
    import app.models.core_models  # noqa: F401 - registers the tables

    if target.exists():
        target.unlink()
    engine = create_engine(f"sqlite:///{target}")
    Base.metadata.create_all(bind=engine)
    with Session(engine) as db:
        seed_artisans_and_catalog(session_override=db)
        # one product nobody bought, one product with an order against it
        db.execute(text("UPDATE products SET is_active = 0 WHERE sku_root IN ('HL-GI-17','HL-GI-18')"))
        db.commit()
        _add_one_order(db)
        # one artisan with nothing behind them, one whose product was ordered
        db.execute(
            text(
                "UPDATE seller_profiles SET profile_status = 'SUSPENDED' "
                "WHERE id = (SELECT id FROM seller_profiles "
                "            WHERE id NOT IN (SELECT seller_profile_id FROM "
                "                             seller_product_listings l "
                "                             JOIN products p ON p.id = l.product_id "
                "                             WHERE p.sku_root = 'HL-GI-17') "
                "            ORDER BY store_name LIMIT 1)"
            )
        )
        db.execute(
            text(
                "UPDATE seller_profiles SET profile_status = 'SUSPENDED' "
                "WHERE id = (SELECT seller_profile_id FROM seller_product_listings l "
                "            JOIN products p ON p.id = l.product_id "
                "            WHERE p.sku_root = 'HL-GI-17' LIMIT 1)"
            )
        )
        db.commit()
    return target


def _add_one_order(db) -> None:
    """Put a single order against HL-GI-17 so the history paths are exercised."""
    from datetime import datetime, timezone

    order_id = "order-test-1"
    group_id = "group-test-1"
    row = db.execute(
        text(
            "SELECT l.id, l.seller_profile_id, p.id, v.id, u.id "
            "FROM products p "
            "JOIN seller_product_listings l ON l.product_id = p.id "
            "JOIN product_variants v ON v.product_id = p.id "
            "JOIN seller_profiles sp ON sp.id = l.seller_profile_id "
            "JOIN users u ON u.id = sp.user_id "
            "WHERE p.sku_root = 'HL-GI-17' LIMIT 1"
        )
    ).one()
    listing_id, seller_id, product_id, variant_id, buyer_id = row

    db.execute(
        text(
            "INSERT INTO retail_orders (id, order_number, customer_user_id, "
            " shipping_address_snapshot_json, currency_code, subtotal_amount, "
            " discount_amount, tax_amount, shipping_fee, total_amount, "
            " payment_method, payment_status, fulfilment_status, created_at) "
            "VALUES (:i, 'TEST-ORDER-1', :u, '{}', 'INR', :a, 0, 0, 0, :a, "
            "        'COD', 'PENDING', 'CONFIRMED', :t)"
        ),
        {"i": order_id, "u": buyer_id, "a": 9000.0, "t": datetime.now(timezone.utc)},
    )
    db.execute(
        text(
            "INSERT INTO seller_fulfilment_groups (id, fulfilment_number, "
            " retail_order_id, seller_profile_id, currency_code, subtotal_amount, "
            " group_total_amount, fulfilment_status) "
            "VALUES (:i, 'TEST-GROUP-1', :o, :s, 'INR', :a, :a, 'PENDING')"
        ),
        {"i": group_id, "o": order_id, "s": seller_id, "a": 9000.0},
    )
    db.execute(
        text(
            "INSERT INTO retail_order_items (id, retail_order_id, "
            " seller_fulfilment_group_id, seller_listing_id, product_id, "
            " product_variant_id, product_name_snapshot, sku_snapshot, "
            " gi_status_snapshot, quantity, unit_price_snapshot, "
            " discount_amount_snapshot, tax_amount_snapshot, line_total_amount, "
            " currency_code) "
            "VALUES ('item-test-1', :o, :g, :l, :p, :v, 'Kashmir Paper Machie', "
            "        'HL-GI-17', 'GI', 5, :a, 0, 0, :a, 'INR')"
        ),
        {"o": order_id, "g": group_id, "l": listing_id, "p": product_id,
         "v": variant_id, "a": 9000.0},
    )
    db.commit()


def _run_script_at(db_path: Path, name: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(BACKEND / "scripts" / name), *args],
        cwd=BACKEND,
        capture_output=True,
        text=True,
        env={"DATABASE_URL": f"sqlite:///{db_path}", "PATH": "/usr/bin:/bin"},
    )


def _run(db_path: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        cwd=BACKEND,
        capture_output=True,
        text=True,
        env={"DATABASE_URL": f"sqlite:///{db_path}", "PATH": "/usr/bin:/bin"},
    )


def test_dry_run_reports_and_deletes_nothing(tmp_path):
    db = _seeded_copy(tmp_path / "dry.db")
    engine = create_engine(f"sqlite:///{db}")
    with engine.connect() as c:
        before = c.execute(text("SELECT COUNT(*) FROM products")).scalar()

    result = _run(db)
    assert result.returncode == 0, result.stderr
    assert "Nothing was changed" in result.stdout
    assert "WOULD DELETE" in result.stdout

    with engine.connect() as c:
        after = c.execute(text("SELECT COUNT(*) FROM products")).scalar()
    assert after == before, "a dry run must not delete anything"


def test_commit_removes_unused_rows_only(tmp_path):
    db = _seeded_copy(tmp_path / "commit.db")
    engine = create_engine(f"sqlite:///{db}")

    def skus():
        with engine.connect() as c:
            return {
                r[0]
                for r in c.execute(text("SELECT sku_root FROM products WHERE is_active = 1"))
            }

    before = skus()
    result = _run(db, "--commit")
    assert result.returncode == 0, result.stderr
    assert "DELETED" in result.stdout

    after = skus()
    # identity, not arithmetic: the live catalogue is what it was, minus
    # nothing -- commit may only remove rows that were already retired
    assert after == before, "a live product was removed or a retired one survived"

    with engine.connect() as c:
        gone = c.execute(
            text("SELECT COUNT(*) FROM products WHERE sku_root = 'HL-GI-18'")
        ).scalar()
        held = c.execute(
            text("SELECT COUNT(*) FROM products WHERE sku_root = 'HL-GI-17'")
        ).scalar()
    assert gone == 0, "the retired product with nothing behind it should be gone"
    assert held == 1, "the product with an order line must survive"


def test_protected_tables_are_never_deleted():
    """A guard on the source: history tables must be listed as protected."""
    src = SCRIPT.read_text()
    for table in ("retail_orders", "retail_order_items", "payments", "payouts", "product_reviews"):
        assert f'"{table}"' in src, f"{table} must be named in PROTECTED"
    assert '"--commit"' in src
    assert "default is a report" in src


def test_passport_evidence_protects_its_product(tmp_path):
    """A passport carrying verification evidence makes its product undeletable.

    The passport hangs off the product and the evidence hangs off the passport,
    both ON DELETE CASCADE. Nothing points at the product directly, so a check
    that only looks one level down calls it safe and the delete then destroys
    the evidence silently.
    """
    db = _seeded_copy(tmp_path / "evidence.db")
    engine = create_engine(f"sqlite:///{db}")

    report = _run(db).stdout
    assert "WOULD DELETE  HL-GI-18" in report
    assert "KEEP (history) HL-GI-18" not in report

    # the seeder makes listings, not passports, so build one the way the app does
    with engine.begin() as c:
        row = c.execute(
            text(
                "SELECT p.id, l.id, l.seller_profile_id FROM products p "
                "JOIN seller_product_listings l ON l.product_id = p.id "
                "WHERE p.sku_root = 'HL-GI-18' LIMIT 1"
            )
        ).one()
        product_id, listing_id, seller_id = row
        c.execute(
            text(
                "INSERT INTO craft_passports "
                "(id, passport_code, listing_id, product_id, seller_profile_id, "
                " public_slug, overall_trust_level, scan_count, is_public, "
                " created_at, updated_at) "
                "VALUES ('pp-1', 'HL-PP-1', :l, :p, :s, 'hl-pp-1', "
                "        'HUMAN_VERIFIED', 0, 1, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
            ),
            {"l": listing_id, "p": product_id, "s": seller_id},
        )
        c.execute(
            text(
                "INSERT INTO craft_verification_events "
                "(id, passport_id, event_type, actor_type, summary, "
                " is_legal_proof, created_at) "
                "VALUES ('evt-1', 'pp-1', 'STATUS_CHANGED', 'HUMAN_REVIEWER', "
                "        'verified by hand', 1, CURRENT_TIMESTAMP)"
            )
        )

    report = _run(db).stdout
    assert "KEEP (history) HL-GI-18" in report, (
        "a product whose passport carries evidence must not be offered for deletion"
    )
    assert "craft_verification_events(1)" in report

    # and the commit path must agree with the report
    with engine.begin() as c:
        before = c.execute(text("SELECT COUNT(*) FROM craft_verification_events")).scalar()
    result = _run(db, "--commit")
    assert result.returncode == 0, result.stderr
    with engine.begin() as c:
        after = c.execute(text("SELECT COUNT(*) FROM craft_verification_events")).scalar()
        still_there = c.execute(
            text("SELECT COUNT(*) FROM products WHERE sku_root = 'HL-GI-18'")
        ).scalar()
    assert before == 1 and after == 1, "the evidence must survive the commit"
    assert still_there == 1, "the product that owns the evidence must survive too"


def test_backup_captures_exactly_what_commit_deletes(tmp_path):
    """The backup must describe the same plan the commit executes.

    If it drifted, a restore would be missing rows -- and the whole point of
    taking it is to be able to put things back.
    """
    import json

    db = _seeded_copy(tmp_path / "backup.db")
    out = tmp_path / "backup-out"

    result = _run(db, "--backup", str(out))
    assert result.returncode == 0, result.stderr
    assert "BACKUP WRITTEN" in result.stdout

    manifest = json.loads((out / "manifest.json").read_text())
    assert manifest["tables"], "a seeded copy should have something to remove"

    # no duplicate primary keys: a listing can belong to both a removed
    # product and a removed seller, and storing it twice would break a restore
    for path in out.glob("*.json"):
        if path.name == "manifest.json":
            continue
        rows = json.loads(path.read_text())
        assert len(rows) == len({r["id"] for r in rows}), f"{path.name} has duplicates"

    # the run must not have changed anything
    engine = create_engine(f"sqlite:///{db}")
    with engine.connect() as c:
        before = c.execute(text("SELECT COUNT(*) FROM products")).scalar()

    result = _run(db, "--commit")
    assert result.returncode == 0, result.stderr

    with engine.connect() as c:
        after = c.execute(text("SELECT COUNT(*) FROM products")).scalar()

    # products.json also captures rows that are only unlinked, not deleted,
    # so the file may be larger than the number of deletions
    removed = before - after
    assert removed >= 1
    assert manifest["tables"]["products"] >= removed
    captured_listings = manifest["tables"].get("seller_product_listings", 0)
    assert captured_listings >= 1


def test_purge_history_removes_every_retired_row_and_nothing_live(tmp_path):
    """--purge-history is for databases whose orders are test data.

    It should take every inactive row and every order, and it must not touch a
    single live product or artisan. Orders are what the fixture has, so the
    count assertions below are the guard: live rows in, the same live rows out.
    """
    db = _seeded_copy(tmp_path / "purge.db")
    engine = create_engine(f"sqlite:///{db}")

    def counts():
        with engine.connect() as c:
            return {
                "products_live": c.execute(
                    text("SELECT COUNT(*) FROM products WHERE is_active = 1")
                ).scalar(),
                "products_dead": c.execute(
                    text("SELECT COUNT(*) FROM products WHERE is_active = 0")
                ).scalar(),
                "profiles_live": c.execute(
                    text("SELECT COUNT(*) FROM seller_profiles WHERE profile_status = 'ACTIVE'")
                ).scalar(),
                "profiles_dead": c.execute(
                    text("SELECT COUNT(*) FROM seller_profiles WHERE profile_status <> 'ACTIVE'")
                ).scalar(),
                "orders": c.execute(text("SELECT COUNT(*) FROM retail_orders")).scalar(),
                "order_items": c.execute(text("SELECT COUNT(*) FROM retail_order_items")).scalar(),
            }

    before = counts()
    assert before["products_dead"] > 0 and before["profiles_dead"] > 0
    assert before["orders"] > 0, "the fixture needs an order for this to mean anything"

    result = _run(db, "--purge-history", "--commit")
    assert result.returncode == 0, result.stderr
    assert "All statements ran in one transaction" in result.stdout

    after = counts()
    assert after["products_dead"] == 0, "every retired product should be gone"
    assert after["profiles_dead"] == 0, "every retired profile should be gone"
    assert after["orders"] == 0 and after["order_items"] == 0, "the history should be emptied"

    # the part that matters: nothing live was caught in the blast
    assert after["products_live"] == before["products_live"], "a live product was deleted"
    assert after["profiles_live"] == before["profiles_live"], "a live artisan was deleted"


def test_without_the_flag_history_is_still_kept(tmp_path):
    """The default must stay safe: no flag, no order deletion."""
    db = _seeded_copy(tmp_path / "noflag.db")
    engine = create_engine(f"sqlite:///{db}")

    with engine.connect() as c:
        before = c.execute(text("SELECT COUNT(*) FROM retail_orders")).scalar()
    assert before > 0

    result = _run(db, "--commit")
    assert result.returncode == 0, result.stderr

    with engine.connect() as c:
        after = c.execute(text("SELECT COUNT(*) FROM retail_orders")).scalar()
        kept = c.execute(
            text("SELECT COUNT(*) FROM products WHERE sku_root = 'HL-GI-17'")
        ).scalar()
    assert after == before, "orders must survive a run without --purge-history"
    assert kept == 1, "the product held by its order history must survive"


def test_passport_evidence_no_longer_blocks_when_purging(tmp_path):
    """The live database keeps every retired product behind a verification event.

    Without --purge-history that is the correct, safe answer and the run must
    say so. With it, the evidence goes and the products are releasable. This
    pins both halves, because getting the first wrong silently destroys
    evidence and getting the second wrong leaves the purge undone.
    """
    db = _seeded_copy(tmp_path / "evidence_purge.db")
    engine = create_engine(f"sqlite:///{db}")

    # give the retired products a passport carrying a verification event
    with engine.begin() as c:
        rows = c.execute(
            text(
                "SELECT p.id, l.id, l.seller_profile_id FROM products p "
                "JOIN seller_product_listings l ON l.product_id = p.id "
                "WHERE p.is_active = 0"
            )
        ).all()
        assert rows, "the fixture should have a retired product"
        for n, (pid, lid, sid) in enumerate(rows):
            c.execute(
                text(
                    "INSERT INTO craft_passports (id, passport_code, listing_id, "
                    " product_id, seller_profile_id, public_slug, overall_trust_level, "
                    " scan_count, is_public, created_at, updated_at) "
                    "VALUES (:i, :code, :l, :p, :s, :slug, 'HUMAN_VERIFIED', 0, 1, "
                    "        CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
                ),
                {"i": f"pp{n}", "code": f"PP{n}", "l": lid, "p": pid,
                 "s": sid, "slug": f"pp-{n}"},
            )
            c.execute(
                text(
                    "INSERT INTO craft_verification_events (id, passport_id, "
                    " event_type, actor_type, summary, is_legal_proof, created_at) "
                    "VALUES (:i, :p, 'STATUS_CHANGED', 'HUMAN_REVIEWER', "
                    "        'checked by hand', 1, CURRENT_TIMESTAMP)"
                ),
                {"i": f"ev{n}", "p": f"pp{n}"},
            )

    # safe mode: every retired product is held back
    safe = _run(db).stdout
    assert "0 removable" in safe, "evidence must block the retired products"
    assert "craft_verification_events" in safe

    # purge mode: none are held back
    purged = _run(db, "--purge-history").stdout
    assert "kept for their history" in purged
    for section in purged.split("INACTIVE PRODUCTS")[1:2]:
        assert "0 kept for their history" in section, (
            "with --purge-history the evidence goes too, so nothing should be held"
        )

    # and the commit must actually clear them
    result = _run(db, "--purge-history", "--commit")
    assert result.returncode == 0, result.stderr
    with engine.begin() as c:
        left = c.execute(
            text("SELECT COUNT(*) FROM products WHERE is_active = 0")
        ).scalar()
    assert left == 0, "every retired product should be gone after a purge"


def test_reset_never_removes_access():
    """A reset must not take away the ability to sign in.

    artisan_accounts is the login behind an artisan and the seeder does not
    recreate it. user_role_assignments carries the ADMIN grant, and the admin
    console refuses sign-in with "privileges have been revoked" when the ADMIN
    assignment is missing. users holds both accounts.
    """
    from scripts.cleanup_inactive_catalogue import RESET_TABLES

    for table in ("artisan_accounts", "user_role_assignments", "users"):
        assert table not in RESET_TABLES, f"--reset must never empty {table}"


def test_reset_empties_the_catalogue_and_can_be_re_seeded(tmp_path):
    """--reset is the blunt path: everything goes, then the seeder rebuilds.

    It must leave the reference data the site depends on -- categories, roles,
    the admin account -- or the re-seed has nothing to attach to.
    """
    db = _seeded_copy(tmp_path / "reset.db")
    engine = create_engine(f"sqlite:///{db}")

    with engine.connect() as c:
        before = {
            "users": c.execute(text("SELECT COUNT(*) FROM users")).scalar(),
            "categories": c.execute(text("SELECT COUNT(*) FROM categories")).scalar(),
            "roles": c.execute(text("SELECT COUNT(*) FROM platform_roles")).scalar(),
        }

    report = _run(db, "--reset").stdout
    assert "RESET THE WHOLE CATALOGUE" in report
    assert "Nothing was changed" in report
    assert "LEFT ALONE" in report

    # --no-seed stops after emptying, so the empty state can be inspected;
    # without it --reset re-seeds in the same command
    result = _run(db, "--reset", "--commit", "--no-seed")
    assert result.returncode == 0, result.stderr

    with engine.connect() as c:
        assert c.execute(text("SELECT COUNT(*) FROM products")).scalar() == 0
        assert c.execute(text("SELECT COUNT(*) FROM seller_profiles")).scalar() == 0
        assert c.execute(text("SELECT COUNT(*) FROM seller_product_listings")).scalar() == 0
        assert c.execute(text("SELECT COUNT(*) FROM craft_passports")).scalar() == 0
        # what has to survive
        assert c.execute(text("SELECT COUNT(*) FROM categories")).scalar() == before["categories"]
        assert c.execute(text("SELECT COUNT(*) FROM platform_roles")).scalar() == before["roles"]
        assert c.execute(text("SELECT COUNT(*) FROM users")).scalar() == before["users"]

    # and the seeder puts the catalogue back
    from scripts.seed_real_artisans import seed_artisans_and_catalog
    from sqlalchemy.orm import Session

    with Session(engine) as session:
        seed_artisans_and_catalog(session_override=session)
        session.commit()

    with engine.connect() as c:
        assert c.execute(text("SELECT COUNT(*) FROM products")).scalar() == 18
        assert c.execute(
            text("SELECT COUNT(*) FROM seller_profiles WHERE profile_status = 'ACTIVE'")
        ).scalar() == 6


def test_prune_users_keeps_the_admin_and_the_artisans(tmp_path):
    """The two classes of account that must survive a user prune.

    An admin account with no ADMIN grant is unreachable, and an artisan whose
    user row is gone cannot sign in -- so the prune has to keep both, and the
    rows that point at them (credentials, profiles, roles) with them.
    """
    db = _seeded_copy(tmp_path / "prune.db")

    from scripts.create_admin_account import upsert_admin
    from sqlalchemy.orm import Session

    engine = create_engine(f"sqlite:///{db}")
    with Session(engine) as session:
        upsert_admin(session, "admin@example.com", "adminpass123", "Test Admin", "sqlite")
        session.commit()

    with engine.connect() as c:
        before_users = c.execute(text("SELECT COUNT(*) FROM users")).scalar()
        before_profiles = c.execute(
            text("SELECT COUNT(*) FROM seller_profiles WHERE profile_status = 'ACTIVE'")
        ).scalar()
        assert before_users > before_profiles, "the fixture needs an account to prune"

    result = _run_script(db, "prune_users.py", "--commit")
    assert result.returncode == 0, result.stderr
    assert "All statements ran in one transaction" in result.stdout

    with engine.connect() as c:
        users = c.execute(text("SELECT COUNT(*) FROM users")).scalar()
        admins = c.execute(
            text("SELECT COUNT(*) FROM users WHERE account_role = 'ADMIN'")
        ).scalar()
        profiles = c.execute(
            text("SELECT COUNT(*) FROM seller_profiles WHERE profile_status = 'ACTIVE'")
        ).scalar()
        creds = c.execute(text("SELECT COUNT(*) FROM admin_credentials")).scalar()
        roles = c.execute(text("SELECT COUNT(*) FROM user_role_assignments")).scalar()

    assert admins == 1, "the admin account must survive"
    assert profiles == before_profiles, "no active artisan may be removed"
    assert users == before_profiles + 1, "only the admin and the artisans should remain"
    assert creds == 1, "the admin's password row must survive"
    assert roles >= 1, "the ADMIN grant must survive"


def _run_script(db_path, name, *args):
    return _run_script_at(db_path, name, *args)


# --------------------------------------------------------------------------
# The MySQL foreign-key reader. This path used to be wrong in a way no
# SQLite test could see: it joined the two information_schema views in one
# SQL statement and selected an unqualified TABLE_NAME, which both views
# have, so MySQL and TiDB rejected the whole script with error 1052. The
# join now happens in Python, so it can be tested without a MySQL server --
# which matters, because the integration job that would otherwise cover it
# is failing for unrelated reasons and cannot be relied on.
# --------------------------------------------------------------------------
def test_mysql_edges_join_does_not_send_an_ambiguous_table_name():
    import ast

    source = Path(__file__).resolve().parents[1] / "scripts" / "prune_users.py"
    tree = ast.parse(source.read_text(encoding="utf-8"))

    # Only the SQL actually handed to the driver counts; the docstrings talk
    # about the old query deliberately.
    statements = [
        node.args[0].value
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "text"
        and node.args
        and isinstance(node.args[0], ast.Constant)
        and isinstance(node.args[0].value, str)
    ]
    assert statements, "expected the script to build its SQL with text(...)"

    joined = [q for q in statements if "information_schema.KEY_COLUMN_USAGE" in q]
    assert joined, "expected the MySQL foreign-key query"
    for query in joined:
        # joining the two views in SQL is what produced the 1052 ambiguity
        assert "information_schema.REFERENTIAL_CONSTRAINTS" not in query, query

    # the reader still needs both views, just not in one statement
    assert any("REFERENTIAL_CONSTRAINTS" in q for q in statements)


def test_no_script_joins_the_two_information_schema_views():
    """The 1052 bug was copy-pasted into the catalogue script too.

    Reading foreign keys by joining KEY_COLUMN_USAGE to
    REFERENTIAL_CONSTRAINTS and selecting TABLE_NAME fails on MySQL and TiDB
    alike. Every script that needs both views has to read them separately.
    """
    import ast

    scripts = Path(__file__).resolve().parents[1] / "scripts"
    offenders = []
    for path in sorted(scripts.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "text"
                and node.args
                and isinstance(node.args[0], ast.Constant)
                and isinstance(node.args[0].value, str)
            ):
                continue
            query = " ".join(node.args[0].value.split())
            if "KEY_COLUMN_USAGE" in query and "REFERENTIAL_CONSTRAINTS" in query:
                offenders.append(f"{path.name}: {query[:80]}")

    assert not offenders, "ambiguous information_schema join:\n" + "\n".join(offenders)


def test_mysql_edges_are_assembled_with_their_delete_rules():
    from scripts.prune_users import assemble_mysql_edges

    kcu = [
        ("users", "id", None, None, "PRIMARY"),                   # not a foreign key
        ("seller_profiles", "user_id", "users", "id", "fk_prof"), # restrict
        ("wishlists", "user_id", "users", "id", "fk_wish"),       # cascade
        ("audit_log", "actor_id", "users", "id", "fk_audit"),     # set null
        ("orders", "buyer_id", "users", "id", "fk_ord"),          # no rule row
    ]
    rc = [
        ("fk_prof", "seller_profiles", "RESTRICT"),
        ("fk_wish", "wishlists", "CASCADE"),
        ("fk_audit", "audit_log", "SET NULL"),
    ]

    edges = assemble_mysql_edges(kcu, rc)

    assert ("seller_profiles", "user_id", "users", "id") in edges
    # a cascade row still has to be walked: it can carry RESTRICT children
    assert ("wishlists", "user_id", "users", "id") in edges
    # set null keeps the row, so nothing beneath it may be deleted
    assert ("audit_log", "actor_id", "users", "id") not in edges
    # a key with no rule row is treated as RESTRICT, the safe default
    assert ("orders", "buyer_id", "users", "id") in edges
    assert len(edges) == 3


def test_mysql_edges_tolerate_view_case_and_duplicates():
    from scripts.prune_users import assemble_mysql_edges

    kcu = [
        ("Users", "id", "Users", "id", "fk_self"),
        ("wishlists", "user_id", "users", "id", "fk_wish"),
        ("wishlists", "user_id", "users", "id", "fk_wish"),
    ]
    rc = [("FK_WISH", "WISHLISTS", "cascade")]

    edges = assemble_mysql_edges(kcu, rc)

    # matched case-insensitively, and the repeated column collapsed
    assert edges.count(("wishlists", "user_id", "users", "id")) == 1
    assert ("users", "id", "users", "id") in edges


# --------------------------------------------------------------------------
# The empty shelf.
#
# The public catalogue endpoint only shows listings whose seller holds an
# ACTIVE DIRECT_SELLER grant. A `--reset` that emptied user_role_assignments
# therefore took the whole storefront down while leaving all 18 products, all 6
# seller profiles and all 18 listings perfectly intact -- the endpoint answered
# 200 with an empty array, so nothing errored and it looked like an empty shop.
#
# These tests pin both halves: that the repair restores what the endpoint shows,
# and that the endpoint really does filter on that table. Without the second
# one, a future change could stop filtering and the first test would still pass
# while proving nothing.
# --------------------------------------------------------------------------
def _direct_seller_grant_count(db_path: Path) -> int:
    con = sqlite3.connect(db_path)
    try:
        return con.execute(
            "SELECT COUNT(*) FROM user_role_assignments ura "
            "JOIN platform_roles p ON p.id = ura.platform_role_id "
            "WHERE p.code = 'DIRECT_SELLER' AND ura.assignment_status = 'ACTIVE'"
        ).fetchone()[0]
    finally:
        con.close()


def _wipe_seller_grants(db_path: Path) -> None:
    """Reproduce the reset: keep the role rows, empty the assignments."""
    con = sqlite3.connect(db_path)
    try:
        con.execute(
            "DELETE FROM user_role_assignments WHERE platform_role_id IN "
            "(SELECT id FROM platform_roles WHERE code = 'DIRECT_SELLER')"
        )
        con.commit()
    finally:
        con.close()


def test_repaired_roles_restore_the_public_catalogue(tmp_path):
    db = _seeded_copy(tmp_path / "repair_catalogue.db")
    _wipe_seller_grants(db)
    assert _direct_seller_grant_count(db) == 0, "the fixture must start with no seller grants"

    report = _run_script_at(db, "repair_seller_roles.py")
    assert report.returncode == 0, report.stderr
    assert "Nothing was changed" in report.stdout
    # the report must not have written anything
    assert _direct_seller_grant_count(db) == 0

    applied = _run_script_at(db, "repair_seller_roles.py", "--commit")
    assert applied.returncode == 0, applied.stderr
    assert "REPAIRED" in applied.stdout
    assert _direct_seller_grant_count(db) > 0

    # And the endpoint's own filter now returns the listings it was hiding.
    # Bind the session to the fixture explicitly: importing the app's settings
    # would read backend/.env and point this at the live database, which a test
    # must never touch.
    from sqlalchemy import select
    from sqlalchemy.orm import Session

    from app.models.core_models import (
        Category,
        Product,
        SellerProductListing,
        SellerProfile,
        User,
    )
    from app.modules.storefront.router import (
        _filter_active_direct_seller_user_ids,
        _verified_seller_conditions,
    )

    engine = create_engine(f"sqlite:///{db}")
    session = Session(engine)
    try:
        stmt = (
            select(SellerProductListing, Product, Category, SellerProfile, User)
            .join(Product, Product.id == SellerProductListing.product_id)
            .join(Category, Category.id == Product.category_id)
            .join(SellerProfile, SellerProfile.id == SellerProductListing.seller_profile_id)
            .join(User, User.id == SellerProfile.user_id)
            .where(
                SellerProductListing.listing_status == "ACTIVE",
                Product.is_active == True,  # noqa: E712
                Product.approval_status == "APPROVED",
                *_verified_seller_conditions(),
            )
        )
        raw = session.execute(stmt).all()
        allowed = _filter_active_direct_seller_user_ids(session, [r[4].id for r in raw])
        visible = [r for r in raw if r[4].id in allowed]
    finally:
        session.close()

    assert raw, "the fixture must contain sellable listings"
    assert len(visible) == len(raw), (
        "every eligible listing should be public once the grants exist; "
        f"{len(raw)} matched the join but only {len(visible)} survived the role gate"
    )


def test_repair_is_idempotent_and_leaves_the_admin_alone(tmp_path):
    db = _seeded_copy(tmp_path / "repair_idempotent.db")
    _wipe_seller_grants(db)
    con = sqlite3.connect(db)
    admin_before = con.execute(
        "SELECT COUNT(*) FROM user_role_assignments ura JOIN platform_roles p "
        "ON p.id = ura.platform_role_id WHERE p.code = 'ADMIN'"
    ).fetchone()[0]
    product_before = con.execute("SELECT COUNT(*) FROM products").fetchone()[0]
    con.close()

    first = _run_script_at(db, "repair_seller_roles.py", "--commit")
    assert first.returncode == 0, first.stderr
    after_first = _direct_seller_grant_count(db)

    second = _run_script_at(db, "repair_seller_roles.py", "--commit")
    assert second.returncode == 0, second.stderr
    assert "Nothing to repair" in second.stdout
    assert _direct_seller_grant_count(db) == after_first, "a second run must not duplicate grants"

    con = sqlite3.connect(db)
    try:
        admin_after = con.execute(
            "SELECT COUNT(*) FROM user_role_assignments ura JOIN platform_roles p "
            "ON p.id = ura.platform_role_id WHERE p.code = 'ADMIN'"
        ).fetchone()[0]
        product_after = con.execute("SELECT COUNT(*) FROM products").fetchone()[0]
    finally:
        con.close()

    assert admin_after == admin_before, "the repair must not touch identity rows"
    assert product_after == product_before, "the repair must not touch the catalogue"


def test_repair_reactivates_a_suspended_grant_rather_than_duplicating_it(tmp_path):
    db = _seeded_copy(tmp_path / "repair_suspended.db")
    _wipe_seller_grants(db)
    assert _run_script_at(db, "repair_seller_roles.py", "--commit").returncode == 0
    total = _direct_seller_grant_count(db)

    con = sqlite3.connect(db)
    try:
        con.execute(
            "UPDATE user_role_assignments SET assignment_status = 'SUSPENDED' "
            "WHERE platform_role_id IN "
            "(SELECT id FROM platform_roles WHERE code = 'DIRECT_SELLER')"
        )
        con.commit()
    finally:
        con.close()
    assert _direct_seller_grant_count(db) == 0

    out = _run_script_at(db, "repair_seller_roles.py", "--commit")
    assert out.returncode == 0, out.stderr
    assert "reactivated" in out.stdout
    # reactivated in place: the same number of rows, not twice as many
    assert _direct_seller_grant_count(db) == total
    con = sqlite3.connect(db)
    try:
        rows = con.execute(
            "SELECT COUNT(*) FROM user_role_assignments ura JOIN platform_roles p "
            "ON p.id = ura.platform_role_id WHERE p.code = 'DIRECT_SELLER'"
        ).fetchone()[0]
    finally:
        con.close()
    assert rows == total, "reactivation must reuse the existing row"
