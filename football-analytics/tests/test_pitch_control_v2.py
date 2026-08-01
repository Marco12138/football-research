"""Arrival-time pitch-control mathematics and evidence-boundary tests."""

from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np
import pandas as pd

from football_analytics.config import InteractionFieldConfig
from football_analytics.domain import MatchInfo
from football_analytics.ingestion import load_statsbomb_bundle
from football_analytics.interaction_field import (
    build_keyframe_pitch_control,
    calibrate_tracking_players,
    calibration_for_position,
    compute_arrival_time_pitch_control,
    compute_interaction_field,
    impute_missing_tracking_players,
)
from football_analytics.tracking import (
    TrackingFrame,
    TrackingPlayer,
    TrackingSequence,
)


def _player(
    player_id: str,
    team: str,
    x: float,
    y: float,
    speed: float = 6.0,
    reaction: float = 0.4,
) -> dict:
    """Return one synthetic calibrated player input."""
    return {
        "id": player_id,
        "team": team,
        "x": x,
        "y": y,
        "effective_speed": speed,
        "reaction_time": reaction,
        "calibration": {
            "effective_speed": speed,
            "reaction_time": reaction,
            "source": "global_default",
        },
    }


def test_v2_softmax_normalizes_and_local_player_dominates() -> None:
    """Sum player probabilities to one and favour the colocated player."""
    config = InteractionFieldConfig(
        model_version="v2", grid_x=25, grid_y=17, max_reach=200
    )
    result = compute_arrival_time_pitch_control(
        [
            _player("home", "Home", 0, 0),
            _player("away", "Away", 120, 80),
        ],
        "Home",
        "Away",
        config,
    )

    assert np.max(np.abs(result["probability_sum"] - 1.0)) < 1e-6
    assert result["arrival_times"][0][0, 0] == config.reaction_time
    assert result["player_layers"][0][0, 0] > 0.999
    assert result["player_layers"][0][0, 0] > result["player_layers"][1][0, 0]


def test_v2_is_the_validated_default_configuration() -> None:
    """Use the independently gated v2 candidate for newly created analyses."""
    config = InteractionFieldConfig()

    assert config.model_version == "v2"
    assert config.lambda_ == 1.8


def test_v2_aggregate_uses_team_probability_partition(statsbomb_files) -> None:
    """Dispatch aggregate event snapshots to v2 when explicitly configured."""
    bundle = load_statsbomb_bundle(
        statsbomb_files["events"],
        statsbomb_files["matches"],
        statsbomb_files["lineups"],
        statsbomb_files["three_sixty"],
        match_id=1,
    )
    result = compute_interaction_field(
        bundle.events,
        bundle.three_sixty,
        bundle.match,
        InteractionFieldConfig(grid_x=20, grid_y=12),
    )

    assert result["available"] is True
    assert result["model_name"] == "Arrival-time pitch control v2"
    team_total = np.asarray(result["home_field"]) + np.asarray(
        result["away_field"]
    )
    assert np.max(np.abs(team_total - 1.0)) < 1e-5
    assert result["data_support"]["calibration_source"] == (
        "position_prior_and_global_default"
    )


def test_faster_player_controls_a_larger_area() -> None:
    """Expand the probability-winning region when one player's speed rises."""
    config = InteractionFieldConfig(
        model_version="v2", grid_x=61, grid_y=41, max_reach=200
    )
    slow = compute_arrival_time_pitch_control(
        [_player("h", "Home", 30, 40, 5), _player("a", "Away", 90, 40, 6)],
        "Home", "Away", config,
    )
    fast = compute_arrival_time_pitch_control(
        [_player("h", "Home", 30, 40, 8), _player("a", "Away", 90, 40, 6)],
        "Home", "Away", config,
    )

    assert np.count_nonzero(fast["home_field"] > 0.5) > np.count_nonzero(
        slow["home_field"] > 0.5
    )


def test_tracking_calibrated_speed_expands_control_area() -> None:
    """Preserve speed monotonicity when values carry tracking provenance."""
    config = InteractionFieldConfig(
        model_version="v2", grid_x=61, grid_y=41, max_reach=200
    )
    home = _player("h", "Home", 30, 40, 5)
    away = _player("a", "Away", 90, 40, 6)
    for player in (home, away):
        player["calibration"]["source"] = "tracking"
    slow = compute_arrival_time_pitch_control(
        [home, away], "Home", "Away", config
    )
    home["effective_speed"] = 8.0
    home["calibration"]["effective_speed"] = 8.0
    fast = compute_arrival_time_pitch_control(
        [home, away], "Home", "Away", config
    )

    assert np.count_nonzero(fast["home_field"] > 0.5) > np.count_nonzero(
        slow["home_field"] > 0.5
    )


def test_max_reach_zeros_a_far_player_when_another_is_reachable() -> None:
    """Cut a player's tail beyond max_reach without breaking normalization."""
    config = InteractionFieldConfig(
        model_version="v2", grid_x=25, grid_y=17, max_reach=10
    )
    result = compute_arrival_time_pitch_control(
        [_player("near", "Home", 0, 0), _player("far", "Away", 120, 80)],
        "Home", "Away", config,
    )

    assert result["player_layers"][1][0, 0] == 0
    assert result["player_layers"][0][0, 0] == 1
    assert np.max(np.abs(result["probability_sum"] - 1.0)) < 1e-6


def test_snapshot_missing_players_are_visible_and_never_silently_imputed(
    statsbomb_files,
) -> None:
    """Keep anonymous 360 points independent when stable identities are absent."""
    bundle = load_statsbomb_bundle(
        statsbomb_files["events"], statsbomb_files["matches"],
        statsbomb_files["lineups"], statsbomb_files["three_sixty"], match_id=1,
    )
    result = build_keyframe_pitch_control(
        bundle.events, bundle.three_sixty, bundle.lineups, bundle.match, "e4",
        InteractionFieldConfig(model_version="v2", grid_x=20, grid_y=12),
        impute_missing=True,
    )

    assert result["visible_player_count"] == 4
    assert result["total_expected"] == 22
    assert result["imputation_supported"] is False
    assert result["imputed_player_count"] == 0
    assert all(player["imputed"] is False for player in result["players"])
    assert sum(player["name"] is not None for player in result["players"]) == 1
    assert any("not applied" in item for item in result["limitations"])


def test_keyframe_full_render_is_not_limited_by_max_frames(statsbomb_files) -> None:
    """Ignore the full-match sampling cap for a requested key frame."""
    bundle = load_statsbomb_bundle(
        statsbomb_files["events"], statsbomb_files["matches"],
        statsbomb_files["lineups"], statsbomb_files["three_sixty"], match_id=1,
    )
    result = build_keyframe_pitch_control(
        bundle.events, bundle.three_sixty, bundle.lineups, bundle.match, "e4",
        InteractionFieldConfig(
            model_version="v2", grid_x=20, grid_y=12, max_frames=1
        ),
    )

    assert len(result["frames"]) == 1
    assert result["visible_player_count"] == 4
    assert len(result["players"]) == 4


def test_tracking_imputation_is_marked_and_speed_discounted() -> None:
    """Apply the 70% speed discount only to stable-ID tracking imputation."""
    config = InteractionFieldConfig(model_version="v2")
    current_frame = TrackingFrame(
        frame_id="10", timestamp=10.0, period=1, frame_source="tracking_csv",
        is_observed=True, is_interpolated=False, ball=None,
        players=[TrackingPlayer(
            player_id="p1", player_name="Present", team_id="1",
            team_name="Home", x=40, y=40,
        )],
    )
    nearby_frame = TrackingFrame(
        frame_id="9", timestamp=9.96, period=1, frame_source="tracking_csv",
        is_observed=True, is_interpolated=False, ball=None,
        players=[
            current_frame.players[0],
            TrackingPlayer(
                player_id="p2", player_name="Missing", team_id="2",
                team_name="Away", x=70, y=40,
            ),
        ],
    )
    existing = [{
        "id": "p1", "name": "Present", "team": "Home", "x": 40, "y": 40,
        "imputed": False, "stable_identity": True,
        "calibration": {
            "reaction_time": 0.4, "effective_speed": 6.0,
            "source": "global_default",
        },
    }]
    players, count = impute_missing_tracking_players(
        existing,
        [nearby_frame, current_frame],
        current_frame,
        MatchInfo(None, "Home", "Away"),
        {},
        config,
    )

    assert count == 1
    imputed = next(player for player in players if player["id"] == "p2")
    assert imputed["imputed"] is True
    assert imputed["stable_identity"] is True
    assert np.isclose(imputed["effective_speed"], 4.2)


def test_tracking_keyframe_endpoint_payload_marks_imputed_player() -> None:
    """Expose stable-ID imputation and its speed discount in the full payload."""
    config = InteractionFieldConfig(
        model_version="v2", grid_x=20, grid_y=12, max_reach=200
    )
    current = TrackingFrame(
        frame_id="10", timestamp=10.0, period=1, frame_source="tracking_csv",
        is_observed=True, is_interpolated=False, ball=None,
        players=[TrackingPlayer(
            player_id="p1", player_name="Present", team_id="1",
            team_name="Home", x=40, y=40, speed=6.0,
        )],
    )
    nearby = TrackingFrame(
        frame_id="9", timestamp=9.9, period=1, frame_source="tracking_csv",
        is_observed=True, is_interpolated=False, ball=None,
        players=[
            current.players[0],
            TrackingPlayer(
                player_id="p2", player_name="Missing", team_id="2",
                team_name="Away", x=70, y=40, speed=6.0,
            ),
        ],
    )
    events = pd.DataFrame([{
        "event_id": "shot", "index": 1, "period": 1,
        "elapsed_seconds": 10.0, "timestamp": "00:00:10.000",
        "event_type": "Shot", "team": "Home", "player": "Present",
        "player_id": "p1", "location_x": 40.0, "location_y": 40.0,
    }])
    result = build_keyframe_pitch_control(
        events, {}, [], MatchInfo(1, "Home", "Away"), "shot", config,
        impute_missing=True,
        tracking=TrackingSequence(
            mode="continuous_tracking", frames=[nearby, current], quality={}
        ),
    )

    assert result["imputation_supported"] is True
    assert result["visible_player_count"] == 1
    assert result["imputed_player_count"] == 1
    imputed = next(player for player in result["players"] if player["id"] == "p2")
    assert imputed["imputed"] is True
    assert imputed["observed"] is False
    assert imputed["calibration"]["source"] == "global_default"
    assert imputed["calibration"]["downgraded_reason"] == (
        "insufficient_detected_samples"
    )
    assert np.isclose(imputed["calibration"]["effective_speed"], 4.2)


def test_three_calibration_tiers_are_explicit() -> None:
    """Expose tracking, position-prior, and global-default fallback paths."""
    config = InteractionFieldConfig(model_version="v2")
    winger = calibration_for_position("Right Wing", config)
    unknown = calibration_for_position(None, config)
    assert winger.source == "position_prior"
    assert winger.reaction_time == 0.3
    assert winger.effective_speed == 7.0
    assert unknown.source == "global_default"
    assert unknown.reaction_time == 0.4
    assert unknown.effective_speed == 6.0

    speeds = [0.0, 2.5, 0.0, 2.8, 4.0, 5.0]
    frames = [
        TrackingFrame(
            frame_id=str(index), timestamp=float(index), period=1,
            frame_source="tracking_csv", is_observed=True,
            is_interpolated=False, ball=None,
            players=[TrackingPlayer(
                player_id="p1", player_name="Tracked", team_id="1",
                team_name="Home", x=10 + index, y=20, speed=speed,
            )],
        )
        for index, speed in enumerate(speeds)
    ]
    calibrated = calibrate_tracking_players(
        TrackingSequence(mode="continuous_tracking", frames=frames, quality={}),
        config,
        {"p1": "Right Wing"},
    )["p1"]
    assert calibrated.source == "tracking"
    assert calibrated.speed_sample_count == len(speeds)
    assert calibrated.reaction_sample_count == 2
    assert calibrated.effective_speed > 4.0


def test_tracking_calibration_filters_extrapolated_positions_and_downgrades() -> None:
    """Exclude provider extrapolation and report threshold fallback evidence."""
    frames = []
    for index in range(7):
        detected = index < 6
        frames.append(
            TrackingFrame(
                frame_id=str(index),
                timestamp=index * 0.04,
                period=1,
                frame_source="skillcorner_broadcast_tracking",
                is_observed=True,
                is_interpolated=False,
                ball=None,
                players=[
                    TrackingPlayer(
                        player_id="enough",
                        player_name="Enough",
                        team_id="1",
                        team_name="Home",
                        x=10 + index * (0.08 if detected else 20),
                        y=20,
                        speed=99.0 if not detected else None,
                        is_provider_extrapolated=not detected,
                    ),
                    TrackingPlayer(
                        player_id="short",
                        player_name="Short",
                        team_id="1",
                        team_name="Home",
                        x=30,
                        y=20,
                        is_provider_extrapolated=index >= 4,
                    ),
                ],
            )
        )
    calibrations = calibrate_tracking_players(
        TrackingSequence(mode="continuous_tracking", frames=frames, quality={}),
        InteractionFieldConfig(model_version="v2", min_detected_samples=5),
        {"enough": "Right Wing", "short": "Right Wing"},
    )

    enough = calibrations["enough"]
    assert enough.detected_sample_count == 6
    assert enough.extrapolated_sample_count == 1
    assert enough.speed_sample_count == 5
    assert enough.effective_speed < 5.0
    short = calibrations["short"]
    assert short.detected_sample_count == 4
    assert short.extrapolated_sample_count == 3
    assert short.source == "position_prior"
    assert short.downgraded_reason == "insufficient_detected_samples"
    assert short.blend["downgraded_reason"] == "insufficient_detected_samples"


def test_tracking_keyframe_exposes_provider_observation_status() -> None:
    """Return observed flags and a limitation without changing team fields."""
    frame = TrackingFrame(
        frame_id="10",
        timestamp=10.0,
        period=1,
        frame_source="skillcorner_broadcast_tracking",
        is_observed=True,
        is_interpolated=False,
        ball=None,
        players=[
            TrackingPlayer(
                player_id="p1", player_name="Observed", team_id="1",
                team_name="Home", x=40, y=40,
                is_provider_extrapolated=False,
            ),
            TrackingPlayer(
                player_id="p2", player_name="Extrapolated", team_id="2",
                team_name="Away", x=70, y=40,
                is_provider_extrapolated=True,
            ),
        ],
    )
    events = pd.DataFrame([{
        "event_id": "shot", "index": 1, "period": 1,
        "elapsed_seconds": 10.0, "timestamp": "00:00:10.000",
        "event_type": "Shot", "team": "Home", "player": "Observed",
        "player_id": "p1", "location_x": 40.0, "location_y": 40.0,
    }])
    result = build_keyframe_pitch_control(
        events, {}, [], MatchInfo(1, "Home", "Away"), "shot",
        InteractionFieldConfig(model_version="v2", grid_x=20, grid_y=12),
        tracking=TrackingSequence(
            mode="continuous_tracking", frames=[frame], quality={}
        ),
    )

    assert result["visible_player_count"] == 2
    assert result["observed_player_count"] == 1
    assert [player["observed"] for player in result["players"]] == [True, False]
    assert any("broadcast-view extrapolations" in item for item in result["limitations"])


def test_v1_real_sample_regression_is_unchanged() -> None:
    """Protect the Leverkusen-Dortmund v1 grid from v2 implementation drift."""
    sample = Path(__file__).resolve().parents[1] / "var" / "sample_cache"
    if not (sample / "events.json").exists():
        return
    bundle = load_statsbomb_bundle(
        sample / "events.json", sample / "matches.json", sample / "lineups.json",
        sample / "three-sixty.json", match_id=3895158,
    )
    result = compute_interaction_field(
        bundle.events,
        bundle.three_sixty,
        bundle.match,
        InteractionFieldConfig(model_version="v1"),
    )
    assert result["summary"] == {
        "home_advantage_area_rate": 0.4892,
        "away_advantage_area_rate": 0.1579,
        "contested_area_rate": 0.3529,
        "mean_advantage": 0.0769,
    }
    expected = {
        "home_field": "7e4dd6594b452dcdefdb0fdf71e4db76aa0c4a2a8a1b08af3d787f7a8f87cb44",
        "away_field": "eeb7b0b9f6d69eb8abb9a343a3cc830cc1e035b7dd59f6411c05a7d3306831da",
        "advantage_field": "c5ab5ef7e63e781877259a8cad2a3c0aafe1fad41e4b1349eb28620f8d40296b",
    }
    for key, digest in expected.items():
        array = np.asarray(result[key], dtype="<f8")
        assert hashlib.sha256(array.tobytes()).hexdigest() == digest
