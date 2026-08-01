"""Backfill provider detection evidence into existing SkillCorner revisions."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT / "analytics"))

from backend.app.main import analysis_service  # noqa: E402
from backend.app.services.analysis import _sequence_to_csv  # noqa: E402
from football_analytics import TrackingConfig  # noqa: E402
from football_analytics.domain import MatchInfo  # noqa: E402
from football_analytics.ingestion import standardize_tracking_events  # noqa: E402
from football_analytics.providers import (  # noqa: E402
    get_dataset,
    select_skillcorner_tracking_window,
)
from football_analytics.tracking import derive_kinematics  # noqa: E402


def backfill(analysis_id: str) -> dict[str, int | str]:
    """Rewrite only private tracking/event evidence for one completed analysis."""
    record = analysis_service.repository.get(analysis_id)
    if record is None:
        raise KeyError(f"Unknown analysis_id: {analysis_id}")
    dataset_id = str(record.inputs_json.get("dataset_id") or "")
    descriptor = get_dataset(dataset_id)
    if descriptor.provider_id != "skillcorner":
        raise ValueError("Detection backfill is limited to SkillCorner analyses.")
    revision = int(record.latest_revision)
    result = analysis_service.load_result(analysis_id, revision)
    provider = analysis_service.providers.get("skillcorner")
    source = Path(record.inputs_json["dataset_root"])
    native_events = provider.load_events(source)
    window = select_skillcorner_tracking_window(native_events)
    sequence = provider.load_tracking(
        source,
        max_frames=window.max_frames,
        start_frame=window.start_frame,
    )
    sequence = derive_kinematics(
        sequence, TrackingConfig(smoothing_window=3)
    )
    match = MatchInfo(**result["match"])
    native_match = provider.load_matches(source)[0]
    mapping = standardize_tracking_events(
        "skillcorner",
        native_events,
        sequence,
        match,
        pitch_length_metres=float(native_match.get("pitch_length") or 105),
        pitch_width_metres=float(native_match.get("pitch_width") or 68),
    )
    _sequence_to_csv(
        sequence,
        analysis_service.storage.tracking_source_path(analysis_id, revision),
    )
    mapping.events.to_csv(
        analysis_service.storage.tracking_events_path(analysis_id, revision),
        index=False,
    )
    analysis_service.repository.mark_completed(
        analysis_id,
        revision,
        match=result["match"],
        capabilities=record.capabilities_json,
        segment=result["segment"],
        model_params=record.model_params_json,
    )
    return {
        "analysis_id": analysis_id,
        "revision": revision,
        "tracking_frames": len(sequence.frames),
        "event_rows": len(mapping.events),
        "provider_extrapolated_player_observations": int(
            sequence.quality.get(
                "provider_extrapolated_player_observations", 0
            )
        ),
    }


def main() -> None:
    """Run one explicit analysis backfill from the command line."""
    parser = argparse.ArgumentParser()
    parser.add_argument("analysis_id")
    args = parser.parse_args()
    print(backfill(args.analysis_id))


if __name__ == "__main__":
    main()
