"""Run the local cross-revision v1/v2 pitch-control evaluation."""

from __future__ import annotations

import json
from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT / "analytics"))

from backend.app.main import analysis_service  # noqa: E402


def main() -> None:
    """Evaluate completed revisions and print the compact result summary."""
    result = analysis_service.run_pitch_control_evaluation()
    print(
        json.dumps(
            {
                "generated_at": result["generated_at"],
                "status": result["status"],
                "summary": result["summary"],
                "artifacts": result["artifacts"],
                "limitations": result["limitations"],
                "skipped_revisions": result["skipped_revisions"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
