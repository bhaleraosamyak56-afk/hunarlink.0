"""Guards for the two "started from the wrong place" traps.

1. ``uvicorn app.main:app`` from the repository root used to die with only
   ``Error loading ASGI app. Could not import module "app.main"``, because the
   root ``app/`` folder is the Vite frontend, not the FastAPI package.
2. ``backend/.env`` was read relative to the working directory, so starting the
   API anywhere but ``backend/`` silently fell back to localhost/TiDB defaults.

Both are cheap to regress, so they are pinned here.
"""
from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

from app.core.config import BACKEND_DIR, Settings

REPO_ROOT = BACKEND_DIR.parent
FRONTEND_DIR = REPO_ROOT / "app"


def test_backend_and_frontend_both_contain_an_app_folder() -> None:
    """The duplicate name is what makes the wrong-directory start confusing."""
    assert (BACKEND_DIR / "app" / "main.py").is_file()
    assert (FRONTEND_DIR / "src").is_dir()


def test_wrong_directory_start_names_the_correct_command() -> None:
    """`uvicorn app.main:app` from the repo root must explain how to fix it."""
    probe = (
        "import uvicorn.importer as i\n"
        "i.import_from_string('app.main:app')\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", probe],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode != 0
    combined = result.stdout + result.stderr
    assert "backend/app" in combined
    assert "--app-dir backend" in combined
    assert "cd backend" in combined


def test_backend_package_is_importable_from_its_own_directory() -> None:
    """The documented start (`cd backend`) must keep resolving to the real app."""
    result = subprocess.run(
        [sys.executable, "-c", "import app.main as m; print(m.__file__)"],
        cwd=BACKEND_DIR,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stderr
    assert str(BACKEND_DIR / "app" / "main.py") in result.stdout


def test_settings_env_files_are_anchored_to_backend_dir() -> None:
    """`backend/.env` is read by absolute path, not from the cwd."""
    env_files = Settings.model_config.get("env_file")
    assert env_files is not None
    resolved = [Path(str(p)).resolve() for p in env_files]
    assert (BACKEND_DIR / ".env").resolve() in resolved


def test_private_storage_path_does_not_follow_the_working_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Relative PRIVATE_STORAGE_DIR lands under backend/, wherever we run from."""
    monkeypatch.chdir(tmp_path)
    settings = Settings(_env_file=None, private_storage_dir="./var/private_uploads")
    assert settings.private_storage_path == (BACKEND_DIR / "var" / "private_uploads").resolve()
    assert tmp_path not in settings.private_storage_path.parents


def test_private_storage_path_honours_an_absolute_override(tmp_path: Path) -> None:
    settings = Settings(_env_file=None, private_storage_dir=str(tmp_path / "uploads"))
    assert settings.private_storage_path == (tmp_path / "uploads").resolve()


def test_frontend_folder_is_not_a_backend_package() -> None:
    """Sanity check that the top-level app/ has no main module of its own."""
    spec = importlib.util.find_spec("app")
    assert spec is not None
    assert spec.origin is None or spec.origin.endswith(("__init__.py", "main.py"))
