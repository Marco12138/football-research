#!/usr/bin/env python3
"""Build the compact public payload for the strong-null research page."""

from __future__ import annotations

import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "analytics"))

from football_analytics.strong_null_evidence import build_public_evidence  # noqa: E402


def main() -> None:
    """Aggregate detailed evidence and write strict JSON."""
    output = ROOT / "outputs" / "strong_kinematic_null"
    payload = build_public_evidence(output)
    target = output / "public_summary.json"
    target.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False),
        encoding="utf-8",
    )
    print(f"wrote {target} ({target.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
