"""One-command local server entrypoint."""

from __future__ import annotations

import os
from pathlib import Path
import sys

import uvicorn


PROJECT_ROOT = Path(__file__).resolve().parent
ANALYTICS_ROOT = PROJECT_ROOT / "analytics"
if str(ANALYTICS_ROOT) not in sys.path:
    sys.path.insert(0, str(ANALYTICS_ROOT))

from backend.app.main import app  # noqa: E402


if __name__ == "__main__":
    reload_enabled = (
        os.getenv("FOOTBALL_ANALYTICS_RELOAD", "false").lower() == "true"
    )
    uvicorn.run(
        "backend.app.main:app" if reload_enabled else app,
        host=os.getenv("FOOTBALL_ANALYTICS_HOST", "127.0.0.1"),
        port=int(os.getenv("FOOTBALL_ANALYTICS_PORT", "8000")),
        reload=reload_enabled,
    )
