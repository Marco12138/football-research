"""Pitch-control evaluation decision and API tests."""

from __future__ import annotations

import json

from fastapi.testclient import TestClient
import pandas as pd

from backend.app.main import analysis_service, app
from football_analytics.domain import MatchInfo
from football_analytics.interaction_field import (
    build_evaluation_result,
    classify_evaluation_split,
    deduplicate_evaluation_rows,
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
        "touch_player_observed": True,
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
    assert result["summary"]["unique_event_count"] == 1
    assert result["summary"]["touch_player_observation"]["observed"][
        "models"
    ]["v2"]["sample_count"] == 1
    low, high = wilson_interval(1, 1)
    assert 0 < low < high == 1.0


def test_touch_observation_tiers_keep_observed_extrapolated_and_unknown() -> None:
    """Report every evidence tier without dropping unresolved rows."""
    rows = []
    for index, observed in enumerate((True, False, None), start=1):
        for version in ("v1", "v2"):
            rows.append(
                {
                    "analysis_id": "analysis",
                    "revision": 1,
                    "match_key": "match",
                    "event_id": f"event-{index}",
                    "model_version": version,
                    "correct": version == "v2",
                    "evaluation_split": "tuning",
                    "touch_player_observed": observed,
                }
            )
    result = build_evaluation_result(
        [{"analysis_id": "analysis", "provider": "test", "rows": rows}]
    )
    tiers = result["summary"]["touch_player_observation"]

    assert {key: value["unique_event_count"] for key, value in tiers.items()} == {
        "observed": 1,
        "extrapolated": 1,
        "unknown": 1,
    }
    observed_only = result["summary"]["overall_excluding_extrapolated_touch"]
    assert observed_only["models"]["v2"]["hits"] == 1
    assert observed_only["models"]["v2"]["sample_count"] == 1


def test_tracking_recipient_observation_uses_provider_evidence() -> None:
    """Resolve a SkillCorner pass recipient from the synchronized frame flag."""
    events = pd.DataFrame(
        [
            {
                "event_id": "pass",
                "index": 1,
                "period": 1,
                "elapsed_seconds": 10.0,
                "event_type": "Pass",
                "team": "Home",
                "player": "Passer",
                "player_id": "p1",
                "pass_recipient": "Receiver",
                "pass_recipient_id": "p2",
                "pass_outcome": None,
                "tracking_end_location_x": 70.0,
                "tracking_end_location_y": 30.0,
                "provider_recipient_observed": False,
            }
        ]
    )

    touch = next_touch_observation(
        events, events.iloc[0], tracking_mode=True
    )

    assert touch is not None
    assert touch["touch_player_observed"] is False


def test_evaluation_deduplicates_revisions_by_match_and_event() -> None:
    """Keep the latest revision in totals while preserving input analyses."""
    rows = [
        {
            "analysis_id": "older", "revision": 1, "match_id": 10,
            "match_key": "10", "event_id": "pass-1",
            "model_version": version, "correct": False,
            "evaluation_split": "tuning",
        }
        for version in ("v1", "v2")
    ] + [
        {
            "analysis_id": "newer", "revision": 2, "match_id": 10,
            "match_key": "10", "event_id": "pass-1",
            "model_version": version, "correct": True,
            "evaluation_split": "tuning",
        }
        for version in ("v1", "v2")
    ]
    deduplicated, excluded = deduplicate_evaluation_rows(rows)
    analyses = [
        {
            "analysis_id": "older", "revision": 1, "provider": "test",
            "rows": rows[:2],
        },
        {
            "analysis_id": "newer", "revision": 2, "provider": "test",
            "rows": rows[2:],
        },
    ]

    result = build_evaluation_result(analyses)

    assert len(deduplicated) == 2
    assert excluded == 1
    assert {row["revision"] for row in deduplicated} == {2}
    assert len(result["analyses"]) == 2
    assert result["summary"]["raw_event_evaluation_count"] == 2
    assert result["summary"]["unique_event_count"] == 1
    assert result["summary"]["duplicate_rows_excluded"] == 1
    assert result["summary"]["models"]["v2"]["hits"] == 1


def test_dedup_prefers_newer_analysis_timestamp_across_analysis_ids() -> None:
    """Do not compare revision numbers as though they were globally ordered."""
    rows = [
        {
            "analysis_id": "old-analysis",
            "analysis_updated_at": "2026-07-01T00:00:00+00:00",
            "revision": 9,
            "match_key": "10",
            "event_id": "pass-1",
            "model_version": "v2",
            "correct": False,
            "evaluation_split": "tuning",
        },
        {
            "analysis_id": "new-analysis",
            "analysis_updated_at": "2026-08-01T00:00:00+00:00",
            "revision": 1,
            "match_key": "10",
            "event_id": "pass-1",
            "model_version": "v2",
            "correct": True,
            "evaluation_split": "tuning",
        },
    ]

    deduplicated, excluded = deduplicate_evaluation_rows(rows)

    assert excluded == 1
    assert len(deduplicated) == 1
    assert deduplicated[0]["analysis_id"] == "new-analysis"
    assert deduplicated[0]["correct"] is True


def test_evaluation_split_keeps_original_matches_independent() -> None:
    """Never use the two fixed StatsBomb matches for tuning."""
    assert classify_evaluation_split(3869685, "statsbomb-world-cup-2022") == (
        "independent_evaluation"
    )
    assert classify_evaluation_split(3895158, None) == "independent_evaluation"
    assert classify_evaluation_split(1886347, "skillcorner-match-1886347") == (
        "diagnostic"
    )
    assert classify_evaluation_split(3930166, "statsbomb-euro-2024-3930166") == (
        "tuning"
    )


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


def test_marking_validation_api_returns_compact_research_gates() -> None:
    """Expose source-normalized evidence without inventing a passed human gate."""
    path = analysis_service.settings.project_root / "outputs" / "marking_network" / "report.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    previous = path.read_text(encoding="utf-8") if path.exists() else None
    payload = {
        "schema_version": 2,
        "parameters": {"distance_threshold_metres": 5.0},
        "validation_parameters": {"minimum_human_reviews": 12},
        "source_summary": {"Metrica": {"game_count": 3}},
        "visibility_normalization": {"comparison": {"available": True}},
        "threshold_stability": {"Metrica": {"overall_stability_passed": False}},
        "construct_validity": {"gate_passed": False},
        "construct_validity_candidates": [{"candidate_id": "g1:1"}],
        "target_switch_alignment": [],
        "cross_layer_preregistration": {"status": "blocked_by_construct_validity_gate"},
        "limitations": ["Proxy edges are not tactical intent."],
    }
    try:
        path.write_text(json.dumps(payload), encoding="utf-8")
        response = client.get("/api/football/evaluation/marking-network-validity")
        assert response.status_code == 200
        body = response.json()
        assert body["construct_validity"]["gate_passed"] is False
        assert body["cross_layer_preregistration"]["status"] == "blocked_by_construct_validity_gate"
        assert body["artifacts"]["candidates"].endswith("construct_validity_candidates.csv")
    finally:
        if previous is None:
            path.unlink(missing_ok=True)
        else:
            path.write_text(previous, encoding="utf-8")


def test_marking_research_page_is_available() -> None:
    """Expose the validation evidence on a dedicated non-marketing page."""
    response = client.get("/research/marking-network")
    assert response.status_code == 200
    assert "research-source-body" in response.text
    assert "research-public-correction" in response.text
    assert "2.62" in response.text
    assert "不可跨源比较" in response.text
    assert 'href="/world-cup-2026"' not in response.text
    assert "/static/js/marking_research.js" in response.text


def test_strong_kinematic_null_api_and_research_page_are_compact() -> None:
    """Expose preregistered evidence without loading detailed coefficient rows."""
    response = client.get("/api/football/evaluation/strong-kinematic-null")
    assert response.status_code == 200
    body = response.json()
    assert body["strict_primary_gate_passed"] is False
    assert body["sources"]["Metrica"]["positive_folds"] == 3
    assert body["sources"]["SkillCorner"]["positive_folds"] == 10
    assert body["schema_version"] == 2
    assert len(body["data_revision"]) == 64
    assert len(body["within_match_bootstrap"]) == 13
    assert len(response.content) < 500_000
    assert response.headers["etag"]
    cached = client.get(
        "/api/football/evaluation/strong-kinematic-null",
        headers={"If-None-Match": response.headers["etag"]},
    )
    assert cached.status_code == 304

    page = client.get("/research/strong-kinematic-null")
    assert page.status_code == 200
    assert "strong-baseline-chart" in page.text
    assert "strong-fold-table" in page.text
    assert "strong-factor" in page.text
    assert "/static/js/strong_null_research.js" in page.text
