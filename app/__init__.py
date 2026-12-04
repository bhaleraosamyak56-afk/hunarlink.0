"""HunarLink frontend source folder (Vite + React) -- NOT a Python package.

The FastAPI backend is a separate package at ``backend/app``. If Python resolves
``app`` to this folder, uvicorn was started from the repository root instead of
from ``backend/``, and the bare error is only:

    ERROR:  Error loading ASGI app. Could not import module "app.main".

That message sends you hunting for a missing file, so this module raises a
RuntimeError that names the two commands people should run instead. uvicorn
prints it verbatim, because ``uvicorn.importer`` passes RuntimeError through
(it only rewrites ``ModuleNotFoundError`` for the module it was asked for).

``app.main`` is a stub for the same reason: ``import app.main`` looks for a
submodule here, and without this file it fails with that same cryptic message.

Neither file does anything else. They do not affect the frontend: Vite treats
this folder as its project root and reads only ``index.html``, ``src/``,
``public/`` and ``vite.config.js``. Keep them dependency-free -- this folder is
shared with the web build.
"""
from __future__ import annotations

_HINT = (
    "No module named 'app.main'. This 'app/' folder is the Vite/React frontend "
    "source, not the FastAPI package -- the backend lives in 'backend/app'.\n"
    "Start the API from the backend folder:\n"
    "    cd backend\n"
    "    uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload\n"
    "or, from the repository root, point uvicorn at backend/:\n"
    "    uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --reload"
)

raise RuntimeError(_HINT)
