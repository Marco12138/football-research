"""Vercel ASGI entrypoint for the complete FastAPI application."""

from __future__ import annotations

from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
ANALYTICS_ROOT = PROJECT_ROOT / "analytics"
for path in (PROJECT_ROOT, ANALYTICS_ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from backend.app.main import app  # noqa: E402,F401
