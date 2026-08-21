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
