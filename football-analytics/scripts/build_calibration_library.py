"""Build the machine-local pitch-control calibration library."""

from __future__ import annotations

import json
from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT / "analytics"))

from backend.app.main import analysis_service  # noqa: E402


def main() -> None:
    """Rebuild all completed local tracking revisions and print a summary."""
    library = analysis_service.rebuild_calibration_library()
    print(
        json.dumps(
            {
                "path": str(
                    analysis_service.storage.calibration_library_path()
                ),
                "generated_at": library["generated_at"],
                "source_revision_count": library["source_revision_count"],
                "source_analysis_ids": library["source_analysis_ids"],
                "groups": library["groups"],
                "limitations": library["limitations"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
