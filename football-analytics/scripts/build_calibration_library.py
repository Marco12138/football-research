"""Build the machine-local pitch-control calibration library."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT / "analytics"))

from backend.app.main import analysis_service  # noqa: E402
from football_analytics.interaction_field.calibration_library import (  # noqa: E402
    write_library,
)


MINIMUM_INDEPENDENT_V2 = 0.66


def main() -> None:
    """Rebuild detected-only priors and retain the old library on regression."""
    latest_path = analysis_service.storage.evaluation_latest_path()
    baseline_rate = MINIMUM_INDEPENDENT_V2
    if latest_path.exists():
        latest = json.loads(latest_path.read_text(encoding="utf-8"))
        previous = (
            latest.get("summary", {})
            .get("sets", {})
            .get("independent_evaluation", {})
            .get("models", {})
            .get("v2", {})
            .get("hit_rate")
        )
        if previous is not None:
            baseline_rate = max(baseline_rate, float(previous))

    library = analysis_service.rebuild_calibration_library(write=False)
    candidate_evaluation = analysis_service.run_pitch_control_evaluation(
        calibration_library_override=library,
        persist=False,
    )
    candidate_rate = (
        candidate_evaluation.get("summary", {})
        .get("sets", {})
        .get("independent_evaluation", {})
        .get("models", {})
        .get("v2", {})
        .get("hit_rate")
    )
    accepted = bool(
        candidate_rate is not None
        and float(candidate_rate) + 1e-12 >= baseline_rate
    )
    library_path = analysis_service.storage.calibration_library_path()
    if accepted:
        write_library(library_path, library)
        analysis_service.persist_pitch_control_evaluation(
            candidate_evaluation
        )

    gate = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "accepted": accepted,
        "baseline_independent_v2": baseline_rate,
        "candidate_independent_v2": candidate_rate,
        "minimum_required": MINIMUM_INDEPENDENT_V2,
        "library_action": "replaced" if accepted else "retained_previous",
        "detected_only": True,
    }
    gate_path = (
        analysis_service.settings.evaluation_dir
        / "calibration-rebuild-gate-latest.json"
    )
    gate_path.parent.mkdir(parents=True, exist_ok=True)
    gate_path.write_text(
        json.dumps(gate, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "path": str(library_path),
                "generated_at": library["generated_at"],
                "source_revision_count": library["source_revision_count"],
                "source_analysis_ids": library["source_analysis_ids"],
                "groups": library["groups"],
                "limitations": library["limitations"],
                "gate": gate,
                "gate_path": str(gate_path),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
