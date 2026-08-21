"""Run the Football Interaction Analytics web application locally."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import uvicorn


def main() -> None:
    """Start the FastAPI application with environment-configurable networking."""
    project_root = Path(__file__).resolve().parent
    analytics_root = project_root / "analytics"
    if str(analytics_root) not in sys.path:
        sys.path.insert(0, str(analytics_root))

    host = os.getenv("FOOTBALL_ANALYTICS_HOST", "127.0.0.1")
    port = int(os.getenv("FOOTBALL_ANALYTICS_PORT", "8012"))
    reload_enabled = os.getenv(
        "FOOTBALL_ANALYTICS_RELOAD", "false"
    ).lower() == "true"
    uvicorn.run(
        "backend.app.main:app",
        host=host,
        port=port,
        reload=reload_enabled,
    )


if __name__ == "__main__":
    main()
