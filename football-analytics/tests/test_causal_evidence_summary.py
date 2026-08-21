"""Tests for additive causal evidence summaries used by the web API."""

from __future__ import annotations

import json

from backend.app.services.analysis import (
    _metrica_causal_summary,
    _skillcorner_replication_summary,
)


def test_metrica_causal_summary_preserves_provenance(tmp_path) -> None:
    """The compact payload must retain the no-future-frame declaration."""
    path = tmp_path / "metrica.json"
    path.write_text(json.dumps({
        "velocity_source": "strictly_causal_trailing_ols",
        "future_frames_used_for_velocity": 0,
        "player_one_second_mean_rmse": {
            "constant_velocity": 0.91,
            "phase2": 0.87,
        },
        "phase2_improvement_vs_causal_cv": 0.04,
        "strict_robustness_gate": {"passed": True},
    }), encoding="utf-8")

    summary = _metrica_causal_summary(path)

    assert summary["available"] is True
    assert summary["future_frames_used_for_velocity"] == 0
    assert summary["gate"]["passed"] is True
    assert summary["source_pooled"] is False


def test_skillcorner_summary_marks_strict_causal_protocol(tmp_path) -> None:
    """The API must not label a legacy velocity fit as strict causal."""
    path = tmp_path / "skillcorner.json"
    path.write_text(json.dumps({
        "source_layer": "skillcorner_only",
        "match_ids": [1, 2, 3],
        "time_protocol": {
            "velocity_source": "strictly_causal_trailing_ols",
            "future_frames_used_for_velocity": 0,
        },
        "cross_source_replication": {},
    }), encoding="utf-8")

    summary = _skillcorner_replication_summary(path)

    assert summary["causal"] is True
    assert summary["velocity_source"] == "strictly_causal_trailing_ols"
    assert summary["source_pooled"] is False
