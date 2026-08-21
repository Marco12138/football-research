"""Known-effect tests for the marking-network research layer."""

from __future__ import annotations

import numpy as np

from football_analytics.config import MarkingNetworkConfig
from football_analytics.defensive_forces import GameArrays
from football_analytics.marking_network import (
    aggregate_marking_snapshots,
    compute_marking_snapshot,
    movement_angle_degrees,
)
from football_analytics.marking_validation import (
    align_switches_to_events,
    build_cross_layer_preregistration,
    extract_primary_target_switches,
    summarize_construct_reviews,
    summarize_threshold_stability,
    summarize_visibility_normalization,
)


def _game(observed: bool = True) -> GameArrays:
    xy = np.asarray(
        [
            [[10.0, 10.0], [14.0, 10.0], [12.0, 12.0], [30.0, 30.0]],
            [[10.4, 10.0], [14.4, 10.0], [12.4, 12.0], [30.4, 30.0]],
            [[10.8, 10.0], [14.8, 10.0], [12.8, 12.0], [30.8, 30.0]],
        ]
    )
    return GameArrays(
        game_id="known-effect",
        frame=np.asarray([0, 1, 2]),
        period=np.asarray([1, 1, 1]),
        timestamp=np.asarray([0.0, 0.2, 0.4]),
        player_ids=["Home-1", "Home-2", "Away-1", "Away-2"],
        teams=["Home", "Home", "Away", "Away"],
        xy=xy,
        ball=np.asarray([[10.0, 10.0], [10.4, 10.0], [10.8, 10.0]]),
        fps=5.0,
        observed_mask=np.full((3, 4), observed, dtype=bool),
    )


def test_parallel_nearby_players_create_deterministic_marking_edges() -> None:
    game = _game()
    velocity = np.full_like(game.xy, [2.0, 0.0])
    snapshot = compute_marking_snapshot(game, velocity, 1, "Home")
    assert snapshot["defending_team"] == "Away"
    assert snapshot["edge_count"] == 2
    assert snapshot["possible_pair_count"] == 4
    assert snapshot["edge_density"] == 0.5
    assert [edge["defender_id"] for edge in snapshot["edges"]] == ["Away-1", "Away-1"]
    assert sum(bool(edge["is_primary"]) for edge in snapshot["edges"]) == 1


def test_direction_and_low_speed_are_explicit_exclusions() -> None:
    game = _game()
    velocity = np.full_like(game.xy, [2.0, 0.0])
    velocity[:, 2] = [0.0, 2.0]
    assert compute_marking_snapshot(game, velocity, 1, "Home")["edge_count"] == 0
    velocity[:, 2] = [0.1, 0.0]
    snapshot = compute_marking_snapshot(game, velocity, 1, "Home")
    assert snapshot["edge_count"] == 0
    assert snapshot["angle_unavailable_pair_count"] == 2
    assert movement_angle_degrees(np.array([1.0, 0.0]), np.array([1.0, 0.0])) == 0.0


def test_provider_observed_filter_does_not_use_reconstructed_players() -> None:
    game = _game()
    game.observed_mask[:, 2] = False
    velocity = np.full_like(game.xy, [2.0, 0.0])
    snapshot = compute_marking_snapshot(
        game, velocity, 1, "Home", require_observed=True
    )
    assert snapshot["edge_count"] == 0
    assert snapshot["defender_count"] == 1


def test_threshold_validation_rejects_invalid_values() -> None:
    try:
        MarkingNetworkConfig(distance_threshold_metres=0).validate()
    except ValueError as error:
        assert "distance_threshold" in str(error)
    else:
        raise AssertionError("invalid threshold should be rejected")


def test_aggregate_reports_entropy_switch_coordination_and_similarity() -> None:
    snapshots = [
        {
            "frame_id": "1",
            "timestamp": 0.0,
            "edges": [
                {"defender_id": "D1", "attacker_id": "A1", "defender_team": "Away", "is_primary": True},
                {"defender_id": "D2", "attacker_id": "A1", "defender_team": "Away", "is_primary": True},
            ],
        },
        {
            "frame_id": "2",
            "timestamp": 0.2,
            "edges": [
                {"defender_id": "D1", "attacker_id": "A2", "defender_team": "Away", "is_primary": True},
                {"defender_id": "D2", "attacker_id": "A1", "defender_team": "Away", "is_primary": True},
            ],
        },
        {
            "frame_id": "3",
            "timestamp": 0.4,
            "edges": [
                {"defender_id": "D1", "attacker_id": "A2", "defender_team": "Away", "is_primary": True},
                {"defender_id": "D2", "attacker_id": "A2", "defender_team": "Away", "is_primary": True},
            ],
        },
    ]
    result = aggregate_marking_snapshots(snapshots)
    d1 = next(row for row in result["player_metrics"] if row["defender_id"] == "D1")
    assert d1["primary_target_switches"] == 1
    assert d1["distinct_targets"] == 2
    assert 0 < d1["normalized_target_entropy"] <= 1
    assert len(result["coordination"]) == 2
    assert len(result["similarity"]) == 1
    assert result == aggregate_marking_snapshots(reversed(snapshots))


def test_visibility_normalization_uses_all_possible_pairs() -> None:
    result = summarize_visibility_normalization([
        {
            "source": "Metrica", "mean_available_players": 22,
            "mean_possible_pairs": 121, "mean_edges_per_snapshot": 4,
            "mean_edge_density": 4 / 121, "mean_normalized_entropy": 0.5,
        },
        {
            "source": "SkillCorner", "mean_available_players": 12,
            "mean_possible_pairs": 36, "mean_edges_per_snapshot": 1,
            "mean_edge_density": 1 / 36, "mean_normalized_entropy": 0.5,
        },
    ])
    comparison = result["comparison"]
    assert comparison["raw_edge_relative_gap"] == -0.75
    assert comparison["edge_density_relative_gap"] < 0
    assert comparison["mechanical_visibility_bias_reduced"] is True


def test_switch_extraction_and_event_alignment_are_deterministic() -> None:
    snapshots = [
        {"frame_id": "1", "timestamp": 1.0, "edges": [
            {"defender_id": "D1", "attacker_id": "A1", "defender_team": "Away", "is_primary": True}
        ]},
        {"frame_id": "2", "timestamp": 1.4, "edges": [
            {"defender_id": "D1", "attacker_id": "A2", "defender_team": "Away", "is_primary": True}
        ]},
    ]
    switches = extract_primary_target_switches(snapshots, maximum_gap_seconds=0.5)
    assert len(switches) == 1
    assert switches[0]["previous_target_id"] == "A1"
    events = [{
        "event_id": "E1", "event_order": 1, "event_type": "PASS",
        "event_subtype": None, "refined_timestamp": 1.45, "alignment_status": "verified",
    }, {
        "event_id": "E2", "event_order": 2, "event_type": "SHOT",
        "event_subtype": "GOAL", "refined_timestamp": 9.0, "alignment_status": "usable",
    }]
    first = align_switches_to_events(switches, events)
    second = align_switches_to_events(switches, events)
    assert first == second
    assert first[0][0]["near_event"] is True
    assert first[0][0]["nearest_event_id"] == "E1"


def test_construct_gate_blocks_cross_layer_until_reviews_exist() -> None:
    pending = summarize_construct_reviews([])
    assert pending["gate_passed"] is False
    assert build_cross_layer_preregistration(pending)["status"] == "blocked_by_construct_validity_gate"
    reviews = [
        {"rating": "matches_tactical_intuition"} for _ in range(12)
    ]
    passed = summarize_construct_reviews(reviews)
    assert passed["gate_passed"] is True
    assert build_cross_layer_preregistration(passed)["status"] == "ready"


def test_threshold_stability_reports_explicit_source_gate() -> None:
    rows = []
    for distance, values in [(3.0, [0.1, 0.2, 0.3]), (5.0, [0.2, 0.3, 0.4]), (7.0, [0.3, 0.4, 0.5])]:
        for game, density in zip(["g1", "g2", "g3"], values):
            rows.append({
                "source": "Metrica", "game_id": game,
                "distance_threshold_metres": distance,
                "angle_threshold_degrees": 30.0,
                "mean_edge_density": density,
                "mean_normalized_entropy": 0.5,
            })
    result = summarize_threshold_stability(rows)["Metrica"]
    assert result["minimum_edge_density_rank_correlation"] == 1.0
    assert result["overall_stability_passed"] is True
