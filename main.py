"""Thin wrapper for running the football data MVP from the repo root."""

from __future__ import annotations

import runpy
import sys
from pathlib import Path


def main() -> None:
    """Run football_data_mvp/main.py as the project entrypoint."""
    mvp_root = Path(__file__).resolve().parent / "football_data_mvp"
    sys.path.insert(0, str(mvp_root))
    runpy.run_path(str(mvp_root / "main.py"), run_name="__main__")


if __name__ == "__main__":
    main()
