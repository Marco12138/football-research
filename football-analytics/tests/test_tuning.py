"""Parameter tuning split and independent-gate tests."""

from __future__ import annotations

from football_analytics.interaction_field import (
    independent_gate,
    select_tuning_candidate,
)


def _summary(v1: float, v2: float, count: int = 100) -> dict:
    """Return a compact partition summary."""
    return {
        "unique_event_count": count,
        "unique_match_count": 2,
        "models": {
            "v1": {"hit_rate": v1, "sample_count": count},
            "v2": {"hit_rate": v2, "sample_count": count},
        },
        "comparison": {"v2_minus_v1": v2 - v1},
    }


def test_tuning_candidate_uses_only_declared_tuning_summary() -> None:
    """Select on tuning performance without reading independent outcomes."""
    candidates = [
        {
            "candidate_id": "default",
            "overrides": {},
            "tuning": _summary(0.5, 0.6),
            "independent": _summary(0.5, 0.9),
        },
        {
            "candidate_id": "candidate",
            "overrides": {"lambda_": 1.8},
            "tuning": _summary(0.5, 0.7),
            "independent": _summary(0.5, 0.1),
        },
    ]

    assert select_tuning_candidate(candidates)["candidate_id"] == "candidate"


def test_independent_gate_rejects_degraded_candidate() -> None:
    """Retain defaults when tuning gains fail on the fixed evaluation set."""
    gate = independent_gate(_summary(0.55, 0.65), _summary(0.55, 0.64))

    assert gate["accepted"] is False
    assert gate["reason"] == (
        "candidate_rejected_independent_performance_declined"
    )


def test_independent_gate_requires_v2_not_below_v1() -> None:
    """Require the candidate v2 result to clear the same-set v1 baseline."""
    gate = independent_gate(_summary(0.55, 0.50), _summary(0.70, 0.69))

    assert gate["accepted"] is False
