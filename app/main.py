"""Stub so a wrong-directory start explains itself. See ``app/__init__.py``.

Nothing imports this in the frontend. It exists only because ``uvicorn
app.main:app`` run from the repository root looks for ``app/main.py`` and would
otherwise report the misleading "Could not import module".
"""
from __future__ import annotations

raise RuntimeError(
    "No module named 'app.main'. This 'app/' folder is the Vite/React frontend "
    "source, not the FastAPI package -- the backend lives in 'backend/app'.\n"
    "Start the API from the backend folder:\n"
    "    cd backend\n"
    "    uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload\n"
    "or, from the repository root, point uvicorn at backend/:\n"
    "    uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --reload"
)
