"""Audit every scored Shot/Pass card in expanded SkillCorner samples."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT / "analytics"))

from backend.app.main import analysis_service  # noqa: E402
from backend.app.services.analysis import (  # noqa: E402
    _position_names_by_player,
    _tracking_provider_lineups,
)
from football_analytics import (  # noqa: E402
    InteractionFieldConfig,
    TrackingConfig,
)
from football_analytics.domain import MatchInfo  # noqa: E402
from football_analytics.interaction_field import (  # noqa: E402
    build_keyframe_pitch_control,
    calibrate_tracking_players,
    load_library,
)
from football_analytics.tracking import derive_kinematics, load_tracking_csv  # noqa: E402


DATASET_IDS = {
    "skillcorner-match-1886347",
    "skillcorner-match-1899585",
    "skillcorner-match-1925299",
    "skillcorner-match-1953632",
    "skillcorner-match-1996435",
    "skillcorner-match-2006229",
    "skillcorner-match-2011166",
    "skillcorner-match-2017461",
    "skillcorner-match-2015213",
    "skillcorner-match-2013725",
}


def main() -> None:
    """Write a compact availability and evidence-boundary audit."""
    records = {}
    for record in analysis_service.repository.list_recent(limit=10_000):
        dataset_id = str(record.inputs_json.get("dataset_id") or "")
        if dataset_id not in DATASET_IDS or int(record.latest_revision) <= 0:
            continue
        incumbent = records.get(dataset_id)
        if incumbent is None or str(record.updated_at) > str(incumbent.updated_at):
            records[dataset_id] = record

    library, library_warnings = load_library(
        analysis_service.storage.calibration_library_path()
    )
    current = InteractionFieldConfig()
    analyses = []
    for dataset_id in sorted(DATASET_IDS):
        record = records.get(dataset_id)
        if record is None:
            analyses.append(
                {"dataset_id": dataset_id, "status": "missing_analysis"}
            )
            continue
        revision = int(record.latest_revision)
        result = analysis_service.load_result(record.analysis_id, revision)
        events = pd.read_csv(
            analysis_service.storage.tracking_events_path(
                record.analysis_id, revision
            )
        )
        tracking = derive_kinematics(
            load_tracking_csv(
                analysis_service.storage.tracking_source_path(
                    record.analysis_id, revision
                )
            ),
            TrackingConfig(smoothing_window=3),
        )
        lineups = _tracking_provider_lineups(
            dataset_id,
            Path(record.inputs_json["dataset_root"]),
            analysis_service.providers,
        )
        parameters = dict(result["interaction_field"]["parameters"])
        parameters.update(
            {
                "model_version": "v2",
                "lambda_": current.lambda_,
                "speed_percentile": current.speed_percentile,
            }
        )
        config = InteractionFieldConfig(**parameters)
        calibrations = calibrate_tracking_players(
            tracking, config, _position_names_by_player(lineups)
        )
        cards = [
            card
            for card in result["metrics"]["key_moment_research_cards"]
            if card.get("event_type") in {"Shot", "Pass"}
        ]
        rows = []
        for card in cards:
            payload = build_keyframe_pitch_control(
                events,
                {},
                lineups,
                MatchInfo(**result["match"]),
                str(card["event_id"]),
                config,
                tracking=tracking,
                tracking_calibrations=calibrations,
                calibration_library=library,
                calibration_library_limitations=library_warnings,
            )
            rows.append(
                {
                    "event_id": card["event_id"],
                    "available": bool(payload.get("available")),
                    "visible_player_count": payload.get(
                        "visible_player_count", 0
                    ),
                    "calibration_source": payload.get("calibration_source"),
                }
            )
        visible = [row["visible_player_count"] for row in rows]
        analyses.append(
            {
                "dataset_id": dataset_id,
                "analysis_id": record.analysis_id,
                "revision": revision,
                "status": "completed",
                "research_card_count": len(cards),
                "available_count": sum(row["available"] for row in rows),
                "all_available": all(row["available"] for row in rows),
                "visible_player_count_min": min(visible) if visible else None,
                "visible_player_count_max": max(visible) if visible else None,
                "calibration_sources": dict(
                    Counter(row["calibration_source"] for row in rows)
                ),
            }
        )
    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "model_version": "v2",
        "parameters": current.to_dict(),
        "analyses": analyses,
        "all_required_datasets_present": set(records) == DATASET_IDS,
        "all_cards_available": all(
            row.get("all_available") for row in analyses
        ),
        "limitations": [
            "This audit checks model availability and visible-player coverage, not scientific validity.",
            "No anonymous identity linkage or position interpolation is performed.",
        ],
    }
    output = PROJECT_ROOT / "outputs" / "evaluation" / "tracking-keyframe-audit.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(payload, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
