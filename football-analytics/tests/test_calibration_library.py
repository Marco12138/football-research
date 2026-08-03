"""Calibration-library aggregation, blending, and fallback tests."""

from __future__ import annotations

import json

import numpy as np

from football_analytics.config import InteractionFieldConfig
from football_analytics.ingestion import load_statsbomb_bundle
from football_analytics.interaction_field import (
    aggregate_calibration_samples,
    blend_calibration_values,
    build_library,
    infer_position_groups_from_tracking,
    load_library,
    update_library,
    build_keyframe_pitch_control,
)
from football_analytics.tracking import load_tracking_dataframe


def _synthetic_tracking_sequence():
    """Return two small teams with geometrically distinct tactical lines."""
    layout = {
        "Home-GK": ("Home", 5.0, 40.0),
        "Home-RB": ("Home", 25.0, 12.0),
        "Home-CB": ("Home", 28.0, 40.0),
        "Home-MID": ("Home", 55.0, 40.0),
        "Home-FWD": ("Home", 95.0, 40.0),
        "Away-GK": ("Away", 115.0, 40.0),
        "Away-LB": ("Away", 95.0, 68.0),
        "Away-MID": ("Away", 65.0, 40.0),
        "Away-FWD": ("Away", 25.0, 42.0),
    }
    rows = []
    for frame in range(30):
        for player_id, (team, x, y) in layout.items():
            jitter = (frame % 5) * 0.05
            rows.append(
                {
                    "frame_id": str(frame),
                    "timestamp": frame / 25.0,
                    "period": 1,
                    "entity_type": "player",
                    "player_id": player_id,
                    "player_name": None,
                    "team_id": team.lower(),
                    "team_name": team,
                    "x": x + jitter,
                    "y": y,
                }
            )
    import pandas as pd

    return load_tracking_dataframe(pd.DataFrame(rows))


def test_position_inference_labels_goalkeeper_lines_and_width() -> None:
    """Infer broad groups from oriented geometry without identity claims."""
    sequence = _synthetic_tracking_sequence()

    groups = infer_position_groups_from_tracking(sequence)

    assert groups["Home-GK"] == "goalkeeper"
    assert groups["Away-GK"] == "goalkeeper"
    assert groups["Home-RB"] == "fullback"
    assert groups["Home-CB"] == "center_back"
    assert groups["Home-FWD"] == "forward"
    # Away defends the right goal, so its geometry is mirrored before
    # ranking: the player at x=95 becomes a wide defender.
    assert groups["Away-LB"] == "fullback"
    assert groups["Away-FWD"] == "forward"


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
        "analysis_id": "analysis", "revision": 2, "provider": "SkillCorner",
        "dataset_id": "skillcorner-match-1",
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
    layered = second["groups"]["goalkeeper"]
    assert layered["sources"]["skillcorner"]["sample_count"] == 1
    assert layered["sources"]["skillcorner"]["detected_only"] is True


def test_layered_library_separates_sources_and_reports_diagnostics() -> None:
    """Build per-source distributions plus display-only median deltas."""
    sources = [
        {
            "analysis_id": f"{layer}-analysis", "revision": 1,
            "provider": provider, "dataset_id": dataset_id,
            "sample_count": len(speeds),
            "samples": [
                {
                    "analysis_id": f"{layer}-analysis", "revision": 1,
                    "player_id": f"{layer}-{index}",
                    "position_group": "winger", "effective_speed": speed,
                    "reaction_time": 0.3, "speed_sample_count": 100,
                    "reaction_sample_count": 2,
                }
                for index, speed in enumerate(speeds)
            ],
        }
        for layer, provider, dataset_id, speeds in (
            ("skillcorner", "SkillCorner", "skillcorner-match-1", (5.0, 7.0)),
            ("metrica", "Metrica Sports", "metrica-sample-game-1", (6.0, 8.0)),
        )
    ]

    library = build_library(sources)

    winger = library["groups"]["winger"]
    assert winger["sources"]["skillcorner"]["effective_speed"]["median"] == 6.0
    assert winger["sources"]["metrica"]["effective_speed"]["median"] == 7.0
    diagnostic = winger["cross_source_diagnostic"]
    assert diagnostic["sources_compared"] == ["metrica", "skillcorner"]
    assert diagnostic["effective_speed_median_delta"] == {
        "metrica_minus_skillcorner": 1.0
    }
    assert {sample["source_layer"] for sample in library["samples"]} == {
        "skillcorner",
        "metrica",
    }


def _layered_library() -> dict:
    """Return one schema-3 library with distinct per-source winger medians."""
    return {
        "schema_version": 3,
        "detected_only": True,
        "source_layered": True,
        "source_revisions": [],
        "groups": {
            "winger": {
                "detected_only": True,
                "sources": {
                    "skillcorner": {
                        "sample_count": 3,
                        "detected_only": True,
                        "effective_speed": {
                            "median": 5.0, "p25": 5.0, "p75": 5.0,
                            "sample_count": 3, "detected_only": True,
                        },
                        "reaction_time": {
                            "median": 0.5, "p25": 0.5, "p75": 0.5,
                            "sample_count": 3, "detected_only": True,
                        },
                    },
                    "metrica": {
                        "sample_count": 3,
                        "detected_only": True,
                        "effective_speed": {
                            "median": 8.0, "p25": 8.0, "p75": 8.0,
                            "sample_count": 3, "detected_only": True,
                        },
                        "reaction_time": {
                            "median": 0.2, "p25": 0.2, "p75": 0.2,
                            "sample_count": 3, "detected_only": True,
                        },
                    },
                },
                "cross_source_diagnostic": {},
            },
            "midfielder": {
                "detected_only": True,
                "sources": {
                    "skillcorner": {
                        "sample_count": 2,
                        "detected_only": True,
                        "effective_speed": {
                            "median": 6.0, "p25": 6.0, "p75": 6.0,
                            "sample_count": 2, "detected_only": True,
                        },
                        "reaction_time": {
                            "median": 0.4, "p25": 0.4, "p75": 0.4,
                            "sample_count": 2, "detected_only": True,
                        },
                    },
                },
                "cross_source_diagnostic": {},
            },
        },
    }


def test_blend_borrows_only_from_the_same_source_layer() -> None:
    """Pick the same-source median and label prior_source honestly."""
    library = _layered_library()

    skillcorner = blend_calibration_values(
        effective_speed=7.0, reaction_time=0.3,
        speed_sample_count=0, reaction_sample_count=0,
        position_group="winger", prior_strength=20, library=library,
        source_layer="skillcorner",
    )
    assert skillcorner["effective_speed"] == 5.0
    assert skillcorner["blend"]["prior_source"] == "skillcorner"
    assert skillcorner["blend"]["library_position_group"] == "winger"

    metrica = blend_calibration_values(
        effective_speed=7.0, reaction_time=0.3,
        speed_sample_count=0, reaction_sample_count=0,
        position_group="winger", prior_strength=20, library=library,
        source_layer="metrica",
    )
    assert metrica["effective_speed"] == 8.0
    assert metrica["blend"]["prior_source"] == "metrica"


def test_blend_falls_back_within_source_then_to_global_default() -> None:
    """Use a same-source adjacent group, never a cross-source prior."""
    library = _layered_library()

    adjacent = blend_calibration_values(
        effective_speed=7.0, reaction_time=0.3,
        speed_sample_count=0, reaction_sample_count=0,
        position_group="midfielder", prior_strength=20, library=library,
        source_layer="metrica",
    )
    # The metrica layer has no midfielder distribution, so the adjacent
    # metrica winger prior is used; the skillcorner midfielder median is
    # never borrowed across sources.
    assert adjacent["blend"]["library_used"] is True
    assert adjacent["blend"]["prior_source"] == "metrica"
    assert adjacent["blend"]["prior_group_fallback"] == "adjacent_same_source"
    assert adjacent["blend"]["library_position_group"] == "winger"
    assert adjacent["effective_speed"] == 8.0

    distant = blend_calibration_values(
        effective_speed=7.0, reaction_time=0.3,
        speed_sample_count=0, reaction_sample_count=0,
        position_group="goalkeeper", prior_strength=20, library=library,
        source_layer="metrica",
    )
    # Goalkeeper is more than two tactical steps from the metrica winger
    # layer, so the fallback ends at the global default instead.
    assert distant["blend"]["library_used"] is False
    assert distant["blend"]["prior_source"] == "global_default"
    assert distant["effective_speed"] == 7.0

    winger_only = {
        **library,
        "groups": {"winger": library["groups"]["winger"]},
    }
    other_source = blend_calibration_values(
        effective_speed=7.0, reaction_time=0.3,
        speed_sample_count=0, reaction_sample_count=0,
        position_group="midfielder", prior_strength=20, library=winger_only,
        source_layer="skillcorner",
    )
    assert other_source["effective_speed"] == 5.0
    assert other_source["blend"]["prior_source"] == "skillcorner"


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
