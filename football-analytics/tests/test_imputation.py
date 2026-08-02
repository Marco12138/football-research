"""Missing-player L0/L1 evidence and endpoint regression tests."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from football_analytics.config import ImputationConfig, InteractionFieldConfig
from football_analytics.ingestion import load_statsbomb_bundle
from football_analytics.interaction_field import build_keyframe_pitch_control
from football_analytics.interaction_field.imputation import dead_reckon_player
from football_analytics.interaction_field.imputation_eval import (
    mask_detected_players,
    sample_visible_count,
    visibility_distribution,
)
from football_analytics.interaction_field.role_imputer import (
    fit_role_imputer,
    load_role_imputer,
    predict_role_position,
)


def test_dead_reckoning_handles_missing_history_and_pitch_clipping() -> None:
    """Return unavailable without evidence and clip causal extrapolation."""
    config = InteractionFieldConfig()
    player = {"player_id": "p1", "player_name": "P1", "team": "Home"}
    assert dead_reckon_player(
        player, [], target_timestamp=10, target_period=1,
        effective_speed=6, field_config=config,
    ) is None
    result = dead_reckon_player(
        player,
        [
            {"timestamp": 8.0, "period": 1, "x": 118.0, "y": 79.0},
            {"timestamp": 9.0, "period": 1, "x": 120.0, "y": 80.0},
        ],
        target_timestamp=10.0,
        target_period=1,
        effective_speed=6.0,
        field_config=config,
    )
    assert result is not None
    assert result["x"] == 120.0
    assert result["y"] == 80.0
    assert result["imputation_method"] == "dead_reckoning"
    assert result["reference_frame_gap_seconds"] == 1.0


def test_visibility_sampling_matches_declared_distribution() -> None:
    """Draw target counts from StatsBomb-aligned probabilities reproducibly."""
    distribution = visibility_distribution([11] * 100 + [18] * 300)
    rng = np.random.default_rng(7)
    draws = [sample_visible_count(rng, distribution) for _ in range(4000)]
    assert set(draws) == {11, 18}
    assert abs(draws.count(18) / len(draws) - 0.75) < 0.03
    players = [
        {"player_id": str(index), "x": index, "y": 20}
        for index in range(20)
    ]
    visible, hidden = mask_detected_players(
        players, 18, camera_polygon=[(0, 0), (0, 80), (120, 80), (120, 0)],
        rng=np.random.default_rng(1),
    )
    assert len(visible) == 18
    assert len(hidden) == 2


def test_l1_prediction_is_anchored_to_visible_team_centroid() -> None:
    """Translate a learned role offset with the current visible formation."""
    samples = [
        {
            "position_name": "Center Forward",
            "position_group": "forward",
            "tactical_lane": "center",
            "ball_zone": "middle",
            "offset_x": 20.0,
            "offset_y": 0.0,
            "visible_centroid_x": 50.0,
            "visible_centroid_y": 40.0,
            "visible_spread_x": 10.0,
            "visible_spread_y": 8.0,
            "visible_player_count": 5,
            "ball_x": 60.0,
            "ball_y": 40.0,
            "ball_available": True,
        }
        for _ in range(30)
    ]
    model = fit_role_imputer(
        samples,
        training_sources=[{"match_id": "test"}],
        visibility_distribution={"range": [11, 18]},
        generated_at="2026-08-02T00:00:00+00:00",
    )
    prediction = predict_role_position(
        model,
        [{"x": 50, "y": 35}, {"x": 50, "y": 45}],
        position_name="Center Forward",
        ball={"x": 60, "y": 40},
        attack_direction=1,
    )
    assert prediction is not None
    assert np.isclose(prediction["x"], 70.0, atol=0.1)
    assert np.isclose(prediction["y"], 40.0, atol=0.1)
    assert prediction["profile_sample_count"] == 30


def test_missing_role_library_returns_explicit_l0_fallback(tmp_path: Path) -> None:
    """Do not crash or silently invent a role model when its file is absent."""
    model, warnings = load_role_imputer(tmp_path / "missing.json")
    assert model is None
    assert any("L0 fallback" in warning for warning in warnings)


def test_ungated_role_model_is_rejected(tmp_path: Path) -> None:
    """Require both evidence gates before an artifact can enter the API."""
    path = tmp_path / "role_imputer.json"
    path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "detected_only": True,
                "profiles": {},
                "validation": {"gate_passed": True},
            }
        ),
        encoding="utf-8",
    )

    model, warnings = load_role_imputer(path)

    assert model is None
    assert any("downstream gate" in warning for warning in warnings)


def test_statsbomb_keyframe_imputation_outputs_22_marked_players(
    statsbomb_files,
) -> None:
    """Fill a complete synthetic lineup while preserving visible observations."""
    bundle = load_statsbomb_bundle(
        statsbomb_files["events"], statsbomb_files["matches"],
        statsbomb_files["lineups"], statsbomb_files["three_sixty"], match_id=1,
    )
    lineups = bundle.lineups
    home = lineups[0]["lineup"]
    away = lineups[1]["lineup"]
    for index in range(3, 12):
        home.append({
            "player_id": 100 + index,
            "player_name": f"Home {index}",
            "jersey_number": index,
            "positions": [{"position": "Center Midfield"}],
        })
        away.append({
            "player_id": 200 + index,
            "player_name": f"Away {index}",
            "jersey_number": index,
            "positions": [{"position": "Center Back"}],
        })
    profiles = {}
    for group, offset in {
        "forward": [18, 0],
        "midfielder": [0, 0],
        "winger": [8, 12],
        "center_back": [-15, 0],
    }.items():
        profiles[f"group:{group}"] = {
            "sample_count": 100,
            "median_offset": offset,
            "covariance": [[9, 0], [0, 9]],
            "covariance_trace": 18,
            "uncertainty_radius": 5.0,
            "detected_only": True,
        }
    model = {
        "schema_version": 1,
        "detected_only": True,
        "generated_at": "2026-08-02T00:00:00+00:00",
        "profiles": profiles,
        "validation": {"gate_passed": True, "downstream_gate_passed": True},
    }
    result = build_keyframe_pitch_control(
        bundle.events, bundle.three_sixty, lineups, bundle.match, "e4",
        InteractionFieldConfig(grid_x=20, grid_y=12),
        impute_missing=True,
        role_imputer=model,
    )
    assert result["visible_player_count"] == 4
    assert result["imputed_player_count"] == 18
    assert len(result["players"]) == 22
    imputed = [player for player in result["players"] if player["imputed"]]
    assert all(player["observed"] is False for player in imputed)
    assert all(player["imputation_method"] == "role_model" for player in imputed)
    assert all(player["uncertainty_radius"] == 5.0 for player in imputed)
    assert all(
        np.isclose(
            player["calibration"]["effective_speed"],
            player["calibration"]["blend"]["library_medians"]["effective_speed"] * 0.7,
        )
        if player["calibration"]["blend"]["library_used"]
        else player["calibration"]["blend"]["imputation_speed_discount"] == 0.7
        for player in imputed
    )
    assert result["imputation_provenance"]["applied"] is True
    assert any("tactical position estimates" in item for item in result["limitations"])
