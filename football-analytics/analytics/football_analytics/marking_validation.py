"""Validation utilities for threshold-based marking-network proxies.

The functions in this module test visibility bias, threshold robustness and
event correspondence. They do not turn proxy edges into observed assignments.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Iterable, Mapping, Sequence

import numpy as np

from .config import MarkingValidationConfig


RELEVANT_SWITCH_EVENT_TYPES = frozenset(
    {"PASS", "CARRY", "CHALLENGE", "RECOVERY", "BALL LOST", "SHOT", "SET PIECE"}
)
POSITIVE_REVIEW_RATINGS = frozenset(
    {"matches_tactical_intuition", "partially_matches"}
)


def extract_primary_target_switches(
    snapshots: Iterable[Mapping[str, Any]],
    *,
    maximum_gap_seconds: float,
) -> list[dict[str, Any]]:
    """Return deterministic primary-target switches without bridging gaps."""
    history: defaultdict[str, list[dict[str, Any]]] = defaultdict(list)
    rows = sorted(
        (dict(row) for row in snapshots),
        key=lambda row: (float(row.get("timestamp", 0.0)), str(row.get("frame_id", ""))),
    )
    for snapshot in rows:
        primary = sorted(
            (edge for edge in snapshot.get("edges") or [] if edge.get("is_primary")),
            key=lambda edge: (str(edge.get("defender_id")), str(edge.get("attacker_id"))),
        )
        for edge in primary:
            history[str(edge["defender_id"])].append(
                {
                    "frame_id": str(snapshot.get("frame_id")),
                    "timestamp": float(snapshot.get("timestamp", 0.0)),
                    "defender_id": str(edge["defender_id"]),
                    "defender_team": edge.get("defender_team"),
                    "target_id": str(edge["attacker_id"]),
                }
            )
    switches: list[dict[str, Any]] = []
    for defender_id in sorted(history):
        defender_rows = history[defender_id]
        for previous, current in zip(defender_rows, defender_rows[1:]):
            gap = current["timestamp"] - previous["timestamp"]
            if 0 <= gap <= maximum_gap_seconds and current["target_id"] != previous["target_id"]:
                switches.append(
                    {
                        "switch_id": (
                            f"{defender_id}:{current['frame_id']}:"
                            f"{previous['target_id']}->{current['target_id']}"
                        ),
                        "frame_id": current["frame_id"],
                        "timestamp": current["timestamp"],
                        "defender_id": defender_id,
                        "defender_team": current.get("defender_team"),
                        "previous_target_id": previous["target_id"],
                        "new_target_id": current["target_id"],
                        "gap_seconds": round(float(gap), 6),
                    }
                )
    return sorted(switches, key=lambda row: (row["timestamp"], row["switch_id"]))


def align_switches_to_events(
    switches: Sequence[Mapping[str, Any]],
    alignment_rows: Sequence[Mapping[str, Any]],
    config: MarkingValidationConfig | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Compare switch times with audited event times and a random-time null.

    The permutation baseline samples the same number of switch times uniformly
    inside the observed event-time range. It is descriptive temporal evidence,
    not proof that an event caused a marking-target switch.
    """
    settings = config or MarkingValidationConfig()
    settings.validate()
    event_rows = []
    for row in alignment_rows:
        event_type = str(row.get("event_type") or "").upper()
        timestamp = row.get("refined_timestamp")
        if event_type not in RELEVANT_SWITCH_EVENT_TYPES or timestamp is None:
            continue
        if row.get("alignment_status") not in {"verified", "usable"}:
            continue
        event_rows.append({**dict(row), "event_type": event_type, "timestamp": float(timestamp)})
    event_rows.sort(key=lambda row: (row["timestamp"], int(row.get("event_order") or 0)))
    event_times = np.asarray([row["timestamp"] for row in event_rows], dtype=float)
    matched_rows: list[dict[str, Any]] = []
    for switch in switches:
        timestamp = float(switch["timestamp"])
        nearest = _nearest_event(timestamp, event_rows)
        delta = None if nearest is None else abs(timestamp - float(nearest["timestamp"]))
        matched = delta is not None and delta <= settings.event_alignment_window_seconds
        matched_rows.append(
            {
                **dict(switch),
                "near_event": bool(matched),
                "nearest_event_id": nearest.get("event_id") if nearest else None,
                "nearest_event_type": nearest.get("event_type") if nearest else None,
                "nearest_event_subtype": nearest.get("event_subtype") if nearest else None,
                "nearest_event_delta_seconds": None if delta is None else round(float(delta), 6),
            }
        )
    observed_rate = (
        float(np.mean([row["near_event"] for row in matched_rows])) if matched_rows else None
    )
    random_rates: list[float] = []
    if len(matched_rows) and len(event_times) and event_times[-1] > event_times[0]:
        rng = np.random.default_rng(settings.random_seed)
        for _ in range(settings.switch_permutation_replicates):
            random_times = rng.uniform(event_times[0], event_times[-1], size=len(matched_rows))
            distances = np.min(np.abs(random_times[:, None] - event_times[None, :]), axis=1)
            random_rates.append(float(np.mean(distances <= settings.event_alignment_window_seconds)))
    null_mean = float(np.mean(random_rates)) if random_rates else None
    null_ci = (
        [float(np.quantile(random_rates, 0.025)), float(np.quantile(random_rates, 0.975))]
        if random_rates else [None, None]
    )
    p_value = (
        float((1 + sum(value >= observed_rate for value in random_rates)) / (len(random_rates) + 1))
        if random_rates and observed_rate is not None else None
    )
    return matched_rows, {
        "switch_count": len(matched_rows),
        "eligible_event_count": len(event_rows),
        "window_seconds": settings.event_alignment_window_seconds,
        "observed_near_event_rate": observed_rate,
        "random_time_rate_mean": null_mean,
        "random_time_rate_95_interval": null_ci,
        "observed_to_random_lift": (
            observed_rate / null_mean
            if observed_rate is not None and null_mean not in {None, 0.0}
            else None
        ),
        "permutation_p_value": p_value,
        "interpretation_boundary": (
            "Temporal coincidence supports construct review but does not show that "
            "the event caused the target switch."
        ),
    }


def summarize_visibility_normalization(
    match_rows: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Compare source gaps before and after possible-pair normalization."""
    by_source: defaultdict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for row in match_rows:
        by_source[str(row["source"])].append(row)
    sources: dict[str, Any] = {}
    for source, rows in sorted(by_source.items()):
        sources[source] = {
            "game_count": len(rows),
            "mean_available_players": _mean(rows, "mean_available_players"),
            "mean_possible_pairs": _mean(rows, "mean_possible_pairs"),
            "mean_edges_per_snapshot": _mean(rows, "mean_edges_per_snapshot"),
            "mean_edge_density": _mean(rows, "mean_edge_density"),
            "mean_normalized_entropy": _mean(rows, "mean_normalized_entropy"),
        }
    metrica = sources.get("Metrica")
    skillcorner = sources.get("SkillCorner")
    comparison: dict[str, Any] = {"available": bool(metrica and skillcorner)}
    if metrica and skillcorner:
        raw_gap = _relative_gap(
            metrica["mean_edges_per_snapshot"], skillcorner["mean_edges_per_snapshot"]
        )
        density_gap = _relative_gap(
            metrica["mean_edge_density"], skillcorner["mean_edge_density"]
        )
        comparison.update(
            {
                "raw_edge_relative_gap": raw_gap,
                "edge_density_relative_gap": density_gap,
                "absolute_gap_reduction_rate": (
                    1.0 - abs(density_gap) / abs(raw_gap) if raw_gap not in {None, 0.0} else None
                ),
                "mechanical_visibility_bias_reduced": (
                    abs(density_gap) < abs(raw_gap)
                    if density_gap is not None and raw_gap is not None else None
                ),
            }
        )
    return {"sources": sources, "comparison": comparison}


def summarize_threshold_stability(
    rows: Sequence[Mapping[str, Any]],
    config: MarkingValidationConfig | None = None,
    *,
    default_distance: float = 5.0,
    default_angle: float = 30.0,
) -> dict[str, Any]:
    """Quantify whether match ordering and entropy survive threshold changes."""
    settings = config or MarkingValidationConfig()
    settings.validate()
    results: dict[str, Any] = {}
    sources = sorted({str(row["source"]) for row in rows})
    for source in sources:
        source_rows = [row for row in rows if str(row["source"]) == source]
        defaults = {
            str(row["game_id"]): row
            for row in source_rows
            if float(row["distance_threshold_metres"]) == default_distance
            and float(row["angle_threshold_degrees"]) == default_angle
        }
        combinations: list[dict[str, Any]] = []
        threshold_pairs = sorted({
            (float(row["distance_threshold_metres"]), float(row["angle_threshold_degrees"]))
            for row in source_rows
        })
        for distance, angle in threshold_pairs:
            current = {
                str(row["game_id"]): row
                for row in source_rows
                if float(row["distance_threshold_metres"]) == distance
                and float(row["angle_threshold_degrees"]) == angle
            }
            shared = sorted(set(defaults) & set(current))
            density_rank = _spearman(
                [float(defaults[game]["mean_edge_density"]) for game in shared],
                [float(current[game]["mean_edge_density"]) for game in shared],
            )
            entropy_changes = [
                abs(float(current[game]["mean_normalized_entropy"]) - float(defaults[game]["mean_normalized_entropy"]))
                for game in shared
                if current[game].get("mean_normalized_entropy") is not None
                and defaults[game].get("mean_normalized_entropy") is not None
            ]
            combinations.append(
                {
                    "distance_threshold_metres": distance,
                    "angle_threshold_degrees": angle,
                    "match_count": len(shared),
                    "edge_density_rank_correlation": density_rank,
                    "maximum_entropy_absolute_change": max(entropy_changes) if entropy_changes else None,
                }
            )
        non_default = [
            row for row in combinations
            if not (
                row["distance_threshold_metres"] == default_distance
                and row["angle_threshold_degrees"] == default_angle
            )
        ]
        finite_rank = [row["edge_density_rank_correlation"] for row in non_default if row["edge_density_rank_correlation"] is not None]
        entropy_delta = [row["maximum_entropy_absolute_change"] for row in non_default if row["maximum_entropy_absolute_change"] is not None]
        rank_passed = bool(finite_rank) and min(finite_rank) >= settings.minimum_threshold_rank_correlation
        entropy_passed = bool(entropy_delta) and max(entropy_delta) <= settings.maximum_entropy_absolute_change
        results[source] = {
            "combinations": combinations,
            "minimum_edge_density_rank_correlation": min(finite_rank) if finite_rank else None,
            "maximum_entropy_absolute_change": max(entropy_delta) if entropy_delta else None,
            "rank_stability_passed": rank_passed,
            "entropy_stability_passed": entropy_passed,
            "overall_stability_passed": rank_passed and entropy_passed,
            "interpretation": (
                "Stable means match ordering and entropy remain within the predeclared gates; "
                "absolute edge level is expected to change mechanically with thresholds."
            ),
        }
    return results


def summarize_construct_reviews(
    reviews: Sequence[Mapping[str, Any]],
    config: MarkingValidationConfig | None = None,
) -> dict[str, Any]:
    """Apply a preregistered gate to human proxy-edge review records."""
    settings = config or MarkingValidationConfig()
    settings.validate()
    eligible = [row for row in reviews if row.get("rating") != "insufficient_data"]
    positive = [row for row in eligible if row.get("rating") in POSITIVE_REVIEW_RATINGS]
    rate = len(positive) / len(eligible) if eligible else None
    passed = (
        len(eligible) >= settings.minimum_human_reviews
        and rate is not None
        and rate >= settings.minimum_positive_review_rate
    )
    return {
        "review_count": len(reviews),
        "eligible_review_count": len(eligible),
        "positive_review_count": len(positive),
        "positive_review_rate": rate,
        "minimum_reviews": settings.minimum_human_reviews,
        "minimum_positive_rate": settings.minimum_positive_review_rate,
        "gate_passed": passed,
        "status": "passed" if passed else "pending_or_failed",
        "interpretation_boundary": (
            "Human agreement supports construct validity review; it is not ground-truth tactical intent."
        ),
    }


def build_cross_layer_preregistration(
    construct_review: Mapping[str, Any],
    config: MarkingValidationConfig | None = None,
) -> dict[str, Any]:
    """Return the preregistered cross-layer analysis status and gate reason."""
    settings = config or MarkingValidationConfig()
    settings.validate()
    ready = bool(construct_review.get("gate_passed"))
    return {
        "status": "ready" if ready else "blocked_by_construct_validity_gate",
        "primary_hypothesis": settings.cross_layer_primary_hypothesis,
        "primary_outcome": "pair-level cumulative marking-proxy duration",
        "primary_predictor": "Phase-2 threat-opponent constraint strength",
        "analysis_unit": "defender-opponent pair within match and provider",
        "provider_policy": "Metrica and SkillCorner are estimated and reported separately",
        "inference_plan": "bootstrap match-level confidence intervals; no pooled-provider coefficient",
        "multiple_comparison_policy": (
            "Only the duration hypothesis is confirmatory; coordination and target entropy are exploratory."
        ),
        "gate": dict(construct_review),
        "interpretation_boundary": "Association would not identify coaching instruction or causal intent.",
    }


def _nearest_event(timestamp: float, rows: Sequence[Mapping[str, Any]]) -> Mapping[str, Any] | None:
    if not rows:
        return None
    return min(
        rows,
        key=lambda row: (abs(float(row["timestamp"]) - timestamp), int(row.get("event_order") or 0)),
    )


def _mean(rows: Sequence[Mapping[str, Any]], key: str) -> float | None:
    values = [float(row[key]) for row in rows if row.get(key) is not None]
    return float(np.mean(values)) if values else None


def _relative_gap(reference: float | None, comparison: float | None) -> float | None:
    if reference in {None, 0.0} or comparison is None:
        return None
    return float((comparison - reference) / reference)


def _spearman(first: Sequence[float], second: Sequence[float]) -> float | None:
    if len(first) < 2 or len(first) != len(second):
        return None
    left = _rank(first)
    right = _rank(second)
    if np.std(left) == 0 or np.std(right) == 0:
        return 1.0 if np.allclose(left, right) else None
    return float(np.corrcoef(left, right)[0, 1])


def _rank(values: Sequence[float]) -> np.ndarray:
    array = np.asarray(values, dtype=float)
    order = np.argsort(array, kind="stable")
    ranks = np.empty(len(array), dtype=float)
    start = 0
    while start < len(order):
        end = start + 1
        while end < len(order) and array[order[end]] == array[order[start]]:
            end += 1
        ranks[order[start:end]] = (start + end - 1) / 2.0
        start = end
    return ranks
