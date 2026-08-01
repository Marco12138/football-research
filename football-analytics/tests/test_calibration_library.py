"""Calibration-library aggregation, blending, and fallback tests."""

from __future__ import annotations

import json

import numpy as np

from football_analytics.config import InteractionFieldConfig
from football_analytics.ingestion import load_statsbomb_bundle
from football_analytics.interaction_field import (
    aggregate_calibration_samples,
    blend_calibration_values,
    load_library,
    update_library,
    build_keyframe_pitch_control,
)


def _library(speed: float = 7.0, reaction: float = 0.3) -> dict:
    """Return one compact valid library prior."""
    return {
        "schema_version": 2,
        "detected_only": True,
        "source_revisions": [],
        "groups": {
            "winger": {
                "sample_count": 3,
                "detected_only": True,
                "effective_speed": {
                    "median": speed, "p25": speed, "p75": speed,
                    "sample_count": 3, "detected_only": True,
                },
                "reaction_time": {
                    "median": reaction, "p25": reaction, "p75": reaction,
                    "sample_count": 3, "detected_only": True,
                },
            }
        },
    }


def test_calibration_distribution_uses_observed_samples_only() -> None:
    """Calculate exact quartiles and omit fallback-only reaction estimates."""
    samples = [
        {
            "position_group": "winger", "effective_speed": value,
            "reaction_time": reaction, "speed_sample_count": 100,
            "reaction_sample_count": reaction_count,
        }
        for value, reaction, reaction_count in (
            (5.0, 0.2, 2), (7.0, 0.4, 2), (9.0, 0.9, 0)
        )
    ]

    groups = aggregate_calibration_samples(samples)

    assert groups["winger"]["sample_count"] == 3
    assert groups["winger"]["detected_only"] is True
    assert groups["winger"]["effective_speed"] == {
        "median": 7.0, "p25": 6.0, "p75": 8.0, "sample_count": 3,
        "detected_only": True,
    }
    assert groups["winger"]["reaction_time"] == {
        "median": 0.3, "p25": 0.25, "p75": 0.35, "sample_count": 2,
        "detected_only": True,
    }


def test_calibration_blend_weight_boundaries() -> None:
    """Cover pure prior, large-match, and disabled-prior boundaries."""
    library = _library()
    pure_prior = blend_calibration_values(
        effective_speed=5.0, reaction_time=0.8,
        speed_sample_count=0, reaction_sample_count=0,
        position_group="winger", prior_strength=20, library=library,
    )
    assert pure_prior["effective_speed"] == 7.0
    assert pure_prior["reaction_time"] == 0.3

    abundant = blend_calibration_values(
        effective_speed=5.0, reaction_time=0.8,
        speed_sample_count=1_000_000, reaction_sample_count=1_000_000,
        position_group="winger", prior_strength=20, library=library,
    )
    assert np.isclose(abundant["effective_speed"], 5.0, atol=0.0001)
    assert np.isclose(abundant["reaction_time"], 0.8, atol=0.0001)

    disabled = blend_calibration_values(
        effective_speed=5.0, reaction_time=0.8,
        speed_sample_count=10, reaction_sample_count=10,
        position_group="winger", prior_strength=0, library=library,
    )
    assert disabled["effective_speed"] == 5.0
    assert disabled["reaction_time"] == 0.8
    assert disabled["blend"]["library_used"] is False


def test_missing_and_corrupt_library_degrade_without_error(tmp_path) -> None:
    """Return explicit warnings instead of raising on local file failures."""
    missing, missing_warnings = load_library(tmp_path / "missing.json")
    assert missing is None
    assert "unavailable" in missing_warnings[0]

    corrupt_path = tmp_path / "corrupt.json"
    corrupt_path.write_text("{not json", encoding="utf-8")
    corrupt, corrupt_warnings = load_library(corrupt_path)
    assert corrupt is None
    assert "invalid" in corrupt_warnings[0]

    schema_path = tmp_path / "schema.json"
    schema_path.write_text(json.dumps({"schema_version": 999}), encoding="utf-8")
    unsupported, schema_warnings = load_library(schema_path)
    assert unsupported is None
    assert "schema" in schema_warnings[0]


def test_incremental_library_adds_each_revision_once(tmp_path) -> None:
    """Keep incremental updates idempotent by immutable revision identity."""
    path = tmp_path / "library.json"
    source = {
        "analysis_id": "analysis", "revision": 2, "provider": "test",
        "sample_count": 1,
        "samples": [{
            "analysis_id": "analysis", "revision": 2, "player_id": "p1",
            "position_group": "goalkeeper", "effective_speed": 5.0,
            "reaction_time": 0.5, "speed_sample_count": 10,
            "reaction_sample_count": 2,
        }],
    }

    first = update_library(path, source)
    second = update_library(path, source)

    assert first["source_revision_count"] == 1
    assert second["source_revision_count"] == 1
    assert second["groups"]["goalkeeper"]["sample_count"] == 1


def test_keyframe_uses_original_parameters_when_library_is_unavailable(
    statsbomb_files,
) -> None:
    """Keep the original position prior and expose the library limitation."""
    bundle = load_statsbomb_bundle(
        statsbomb_files["events"], statsbomb_files["matches"],
        statsbomb_files["lineups"], statsbomb_files["three_sixty"],
        match_id=1,
    )
    result = build_keyframe_pitch_control(
        bundle.events, bundle.three_sixty, bundle.lineups, bundle.match, "e4",
        InteractionFieldConfig(model_version="v2", grid_x=20, grid_y=12),
        calibration_library=None,
        calibration_library_limitations=["Calibration library is unavailable."],
    )

    actor = next(player for player in result["players"] if player["actor"])
    assert actor["calibration"]["source"] == "position_prior"
    assert actor["calibration"]["effective_speed"] == 6.0
    assert actor["calibration"]["blend"]["library_used"] is False
    assert "Calibration library is unavailable." in result["limitations"]
