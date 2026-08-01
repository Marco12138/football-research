"""Run the bounded v2 tuning grid and independent-set acceptance gate."""

from __future__ import annotations

import json
from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT / "analytics"))

from backend.app.main import analysis_service  # noqa: E402


def main() -> None:
    """Tune only on new datasets and print the final gate decision."""
    result = analysis_service.run_pitch_control_tuning()
    print(
        json.dumps(
            {
                "generated_at": result["generated_at"],
                "candidate_count": result["candidate_count"],
                "best_tuning_candidate": result["best_tuning_candidate"],
                "selected_candidate": result["selected_candidate"],
                "independent_gate": result["independent_gate"],
                "selected_parameters": result["selected_parameters"],
                "artifacts": {
                    "json": str(
                        analysis_service.storage.tuning_latest_path()
                    ),
                    "markdown": str(
                        analysis_service.storage.tuning_latest_report_path()
                    ),
                },
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
