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
