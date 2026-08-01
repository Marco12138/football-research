"""Pitch-control evaluation decision and API tests."""

from __future__ import annotations

import json

from fastapi.testclient import TestClient
import pandas as pd

from backend.app.main import analysis_service, app
from football_analytics.domain import MatchInfo
from football_analytics.interaction_field import (
    build_evaluation_result,
    evaluate_control_at_point,
    evaluate_revision,
    next_touch_observation,
    wilson_interval,
)


client = TestClient(app)


def test_control_decision_matches_known_team_at_touch_point() -> None:
    """Mark a synthetic home-controlled next-touch cell as correct."""
    decision = evaluate_control_at_point(
        [[0.9, 0.2], [0.8, 0.1]],
        [[0.1, 0.8], [0.2, 0.9]],
        [0.0, 120.0],
        [0.0, 80.0],
        x=0.0,
        y=0.0,
        touch_team="Home",
        match=MatchInfo(1, "Home", "Away"),
    )

    assert decision["correct"] is True
    assert decision["predicted_team"] == "Home"


def test_completed_pass_recipient_is_direct_next_touch_evidence() -> None:
    """Use a documented successful recipient without inventing a later event."""
    events = pd.DataFrame(
        [
            {
                "event_id": "pass", "index": 1, "period": 1,
                "elapsed_seconds": 10.0, "event_type": "Pass",
                "team": "Home", "player": "Passer", "player_id": "p1",
                "pass_recipient": "Receiver", "pass_recipient_id": "p2",
                "pass_outcome": None, "end_location_x": 70.0,
                "end_location_y": 30.0,
            }
        ]
    )

    touch = next_touch_observation(
        events, events.iloc[0], tracking_mode=False
    )

    assert touch == {
        "player": "Receiver", "player_id": "p2", "team": "Home",
        "x": 70.0, "y": 30.0, "elapsed_seconds": 10.0,
        "evidence": "completed_pass_recipient",
    }


def test_revision_evaluation_and_wilson_summary_are_deterministic() -> None:
    """Evaluate a known-correct pass for both versions and summarize it."""
    events = pd.DataFrame(
        [
            {
                "event_id": "pass", "index": 1, "period": 1,
                "elapsed_seconds": 10.0, "event_type": "Pass",
                "team": "Home", "player": "Passer", "player_id": "p1",
                "pass_recipient": "Receiver", "pass_recipient_id": "p2",
                "pass_outcome": None, "end_location_x": 0.0,
                "end_location_y": 0.0,
            }
        ]
    )
    moments = [{"event_id": "pass", "event_type": "Pass"}]

    def builder(event_id: str, model_version: str) -> dict:
        assert event_id == "pass"
        return {
            "available": True,
            "home_field": [[0.9, 0.2], [0.8, 0.1]],
            "away_field": [[0.1, 0.8], [0.2, 0.9]],
            "x": [0.0, 120.0], "y": [0.0, 80.0],
            "calibration_source": (
                "tracking" if model_version == "v2" else "global_default"
            ),
        }

    analysis = evaluate_revision(
        analysis_id="analysis", revision=1, source="synthetic",
        provider="test", match=MatchInfo(1, "Home", "Away"),
        events=events, key_moments=moments, tracking_mode=False,
        payload_builder=builder,
    )
    result = build_evaluation_result([analysis])

    assert analysis["models"]["v1"]["hits"] == 1
    assert analysis["models"]["v2"]["hits"] == 1
    assert result["summary"]["models"]["v2"]["sample_count"] == 1
    low, high = wilson_interval(1, 1)
    assert 0 < low < high == 1.0


def test_latest_evaluation_api_404_then_returns_summary(tmp_path) -> None:
    """Expose a compact latest result and a clear missing-artifact error."""
    path = analysis_service.storage.evaluation_latest_path()
    path.unlink(missing_ok=True)
    missing = client.get("/api/football/evaluation/latest")
    assert missing.status_code == 404

    payload = {
        "schema_version": 1,
        "generated_at": "2026-08-01T00:00:00+00:00",
        "status": "completed",
        "summary": {"models": {"v1": {}, "v2": {}}},
        "limitations": ["Descriptive comparison only."],
        "artifacts": {"json": "example.json"},
        "analyses": [{"large": "detail"}],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")

    response = client.get("/api/football/evaluation/latest")

    assert response.status_code == 200
    assert response.json()["summary"] == payload["summary"]
    assert "analyses" not in response.json()
