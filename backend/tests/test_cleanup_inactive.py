"""The cleanup script must never destroy history, only unused rows.

Run against a real seeded copy of the database, so the foreign keys and
constraints are the genuine ones rather than a hand-built approximation.
"""
from __future__ import annotations

import shutil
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
    return target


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

    with engine.connect() as c:
        before = c.execute(text("SELECT COUNT(*) FROM products")).scalar()

    result = _run(db, "--commit")
    assert result.returncode == 0, result.stderr
    assert "DELETED" in result.stdout

    with engine.connect() as c:
        after = c.execute(text("SELECT COUNT(*) FROM products")).scalar()
        active = c.execute(text("SELECT COUNT(*) FROM products WHERE is_active = 1")).scalar()
        # the live catalogue is untouched
        assert active == before - 2, "the two retired rows should be gone now"
        assert after == before - 2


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
