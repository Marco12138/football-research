"""API contract tests for native-time trajectory comparison."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

from backend.app.services.analysis import AnalysisService
from backend.app.settings import Settings
from football_analytics.defensive_forces import GameArrays
from football_analytics.defensive_forces_phase2 import PossessionResult


class _Repository:
    """Minimal analysis repository for service contract testing."""

    def __init__(self, record) -> None:
        self.record = record

    def get(self, analysis_id: str):
        """Return the configured record only for its stable ID."""
        return self.record if analysis_id == self.record.analysis_id else None


def test_trajectory_comparison_returns_raw_and_display_coordinates(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """The API must preserve raw forecasts and expose clipping only for display."""
    settings = Settings(
        project_root=tmp_path,
        var_dir=tmp_path / "var",
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        cors_origins=(),
    )
    settings.ensure_directories()
    record = SimpleNamespace(
        analysis_id="analysis-trajectory",
        latest_revision=1,
        inputs_json={"dataset_id": "metrica-sample-game-1"},
    )
    service = AnalysisService(settings, _Repository(record))
    service.storage.result_path(record.analysis_id, 1).write_text(
        json.dumps({"analysis_id": record.analysis_id, "revision": 1}),
        encoding="utf-8",
    )
    raw_root = tmp_path / "data" / "downloads" / "metrica" / "sample-game-1"
    raw_root.mkdir(parents=True)
    sequence = service.storage.defensive_interaction_sequence_path(
        "metrica-sample-game-1", None
    )
    sequence.parent.mkdir(parents=True, exist_ok=True)
    sequence.write_text(
        json.dumps({
            "dataset_id": "metrica-sample-game-1",
            "anchor_event": {"frame_id": 25},
            "selected_defender_id": "Home-1",
        }),
        encoding="utf-8",
    )
    service.storage.defensive_interaction_report_path().write_text(
        json.dumps({"selected_distance_scales_metres": {}}), encoding="utf-8"
    )
    service.storage.trajectory_calibration_path().parent.mkdir(parents=True, exist_ok=True)
    service.storage.trajectory_calibration_path().write_text(
        json.dumps({
            "folds": [{
                "test_game": "sample-game-1",
                "ranges": [{
                    "entity_type": "player",
                    "model": "constant_velocity",
                    "horizon_seconds": 1.0,
                    "nominal_coverage": 0.8,
                    "empirical_radius": 1.2,
                    "actual_coverage": 0.8,
                    "calibration_status": "passed_empirical_80_range",
                    "train_sample_count": 20,
                    "test_sample_count": 10,
                }],
            }],
        }),
        encoding="utf-8",
    )
    timestamps = np.arange(51, dtype=float) / 25.0
    home = np.column_stack([100.0 + 4.0 * timestamps, np.full(51, 34.0)])
    away = np.column_stack([80.0 + timestamps, np.full(51, 30.0)])
    game = GameArrays(
        game_id="sample-game-1",
        frame=np.arange(51),
        period=np.ones(51, dtype=int),
        timestamp=timestamps,
        player_ids=["Home-1", "Away-2"],
        teams=["Home", "Away"],
        xy=np.stack([home, away], axis=1),
        ball=np.column_stack([50.0 + timestamps, np.full(51, 34.0)]),
        fps=25.0,
    )
    events = pd.DataFrame({
        "Team": ["Away"],
        "Type": ["PASS"],
        "Period": [1],
        "Start Frame": [0],
        "End Frame": [50],
    })
    monkeypatch.setattr(
        "football_analytics.defensive_forces.load_game_arrays", lambda _: game
    )
    monkeypatch.setattr(
        "football_analytics.defensive_forces.infer_position_groups",
        lambda _: {"Home-1": "center_back", "Away-2": "forward"},
    )
    monkeypatch.setattr(
        "football_analytics.defensive_forces_phase2.load_metrica_events",
        lambda _: events,
    )
    monkeypatch.setattr(
        "football_analytics.defensive_forces_phase2.infer_possession_event_first",
        lambda *_: PossessionResult(
            team=np.full(51, "Away", dtype=object),
            source=np.full(51, "event_rule", dtype=object),
            audit={},
        ),
    )

    payload = service.load_trajectory_comparison(
        record.analysis_id,
        revision=1,
        entity_type="player",
        entity_id="Home-1",
        horizon_seconds=1.0,
    )
    endpoint = payload["predictions"]["constant_velocity"][-1]
    assert payload["fps"] == 25.0
    assert endpoint["x"] > 105.0
    assert endpoint["out_of_bounds"] is True
    assert endpoint["display_x"] == 120.0
    assert payload["empirical_ranges"]["constant_velocity"]["p80"]["status"] == "passed_empirical_80_range"


def test_trajectory_controls_are_wired_to_existing_replay() -> None:
    """The analysis page must expose one mode switch without a second timeline."""
    root = Path(__file__).resolve().parents[1]
    template = (root / "frontend" / "templates" / "analysis.html").read_text(encoding="utf-8")
    script = (root / "frontend" / "static" / "js" / "analysis.js").read_text(encoding="utf-8")
    stylesheet = (root / "frontend" / "static" / "css" / "app.css").read_text(encoding="utf-8")
    assert 'id="defensive-view-mode"' in template
    assert '<option value="marking"' in template
    assert 'id="defensive-layer-marking"' in template
    assert 'id="trajectory-horizon"' in template
    assert 'id="trajectory-range-80"' in template
    assert "/trajectory-comparison?" in script
    assert 'document.getElementById("defensive-play")' in script
    assert 'document.getElementById("trajectory-horizon").value = "0.4"' in script
    assert ".trajectory-controls[hidden] { display: none; }" in stylesheet
    assert "function drawMarkingNetwork" in script
    assert "frame.marking_network" in script
    assert "markingState" not in script
