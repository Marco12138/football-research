"""Conservative parameter-candidate selection with an independent-set gate."""

from __future__ import annotations

from typing import Any


DEFAULT_PARAMETER_CANDIDATES: tuple[dict[str, Any], ...] = (
    {"candidate_id": "default", "overrides": {}},
    {"candidate_id": "lambda_1_2", "overrides": {"lambda_": 1.2}},
    {"candidate_id": "lambda_1_8", "overrides": {"lambda_": 1.8}},
    {"candidate_id": "prior_10", "overrides": {"prior_strength": 10.0}},
    {"candidate_id": "prior_40", "overrides": {"prior_strength": 40.0}},
    {"candidate_id": "reach_20", "overrides": {"max_reach": 20.0}},
    {"candidate_id": "reach_30", "overrides": {"max_reach": 30.0}},
    {"candidate_id": "speed_p80", "overrides": {"speed_percentile": 80.0}},
    {"candidate_id": "speed_p90", "overrides": {"speed_percentile": 90.0}},
)


def select_tuning_candidate(
    candidates: list[dict[str, Any]],
) -> dict[str, Any]:
    """Select the best tuning-set v2 rate with deterministic tie breaking."""
    eligible = [
        row
        for row in candidates
        if row.get("tuning", {}).get("models", {}).get("v2", {}).get(
            "hit_rate"
        )
        is not None
    ]
    if not eligible:
        raise ValueError("No tuning candidate has eligible observations.")
    return max(
        eligible,
        key=lambda row: (
            float(row["tuning"]["models"]["v2"]["hit_rate"]),
            int(row["tuning"]["models"]["v2"]["sample_count"]),
            row.get("candidate_id") == "default",
            str(row.get("candidate_id")),
        ),
    )


def independent_gate(
    baseline: dict[str, Any],
    candidate: dict[str, Any],
) -> dict[str, Any]:
    """Reject tuning changes that reduce independent-set v2 performance."""
    baseline_v2 = _rate(baseline, "v2")
    candidate_v2 = _rate(candidate, "v2")
    candidate_v1 = _rate(candidate, "v1")
    if baseline_v2 is None or candidate_v2 is None or candidate_v1 is None:
        return {
            "accepted": False,
            "reason": "insufficient_independent_evaluation_data",
            "baseline_v2": baseline_v2,
            "candidate_v2": candidate_v2,
            "candidate_v1": candidate_v1,
        }
    accepted = candidate_v2 >= baseline_v2 and candidate_v2 >= candidate_v1
    return {
        "accepted": accepted,
        "reason": (
            "candidate_preserves_independent_performance"
            if accepted
            else "candidate_rejected_independent_performance_declined"
        ),
        "baseline_v2": baseline_v2,
        "candidate_v2": candidate_v2,
        "candidate_v1": candidate_v1,
    }


def _rate(summary: dict[str, Any], version: str) -> float | None:
    """Read one nullable model hit rate."""
    value = summary.get("models", {}).get(version, {}).get("hit_rate")
    return float(value) if value is not None else None
