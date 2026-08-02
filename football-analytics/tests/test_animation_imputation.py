"""Event-snapshot animation chunk imputation tests."""

from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
from fastapi.testclient import TestClient

from backend.app.main import app
from football_analytics.config import InteractionFieldConfig
from football_analytics.ingestion import load_statsbomb_bundle
from football_analytics.interaction_field import compute_interaction_animation
from football_analytics.interaction_field.animation_imputation import (
    impute_event_snapshot_chunk_frames,
)
from football_analytics.tracking.animation import event_snapshot_chunk


client = TestClient(app)


def _complete_lineups(bundle):
    """Extend the compact fixture lineups to two complete 11-player teams."""
    lineups = bundle.lineups
    home = lineups[0]["lineup"]
    away = lineups[1]["lineup"]
    for index in range(3, 12):
        home.append(
            {
                "player_id": 100 + index,
                "player_name": f"Home {index}",
                "jersey_number": index,
                "positions": [{"position": "Center Midfield"}],
            }
        )
        away.append(
            {
                "player_id": 200 + index,
                "player_name": f"Away {index}",
                "jersey_number": index,
                "positions": [{"position": "Center Back"}],
            }
        )
    return lineups


def _role_model() -> dict:
    """Return a minimal gated group-level role model."""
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
    return {
        "schema_version": 1,
        "detected_only": True,
        "generated_at": "2026-08-02T00:00:00+00:00",
        "profiles": profiles,
        "validation": {"gate_passed": True, "downstream_gate_passed": True},
    }


def _snapshot_chunk_frames(bundle, config):
    animation = compute_interaction_animation(
        bundle.events, bundle.three_sixty, bundle.match, config
    )
    assert animation["available"] is True
    return event_snapshot_chunk(animation["frames"])["frames"]


def test_animation_frames_impute_to_22_marked_players(statsbomb_files) -> None:
    """Fill partial freeze frames to 22 players with explicit L1 labels."""
    bundle = load_statsbomb_bundle(
        statsbomb_files["events"], statsbomb_files["matches"],
        statsbomb_files["lineups"], statsbomb_files["three_sixty"], match_id=1,
    )
    lineups = _complete_lineups(bundle)
    config = InteractionFieldConfig(grid_x=20, grid_y=12)
    frames = _snapshot_chunk_frames(bundle, config)

    result = impute_event_snapshot_chunk_frames(
        frames,
        bundle.events,
        bundle.three_sixty,
        lineups,
        bundle.match,
        config,
        role_imputer=_role_model(),
    )

    assert result["imputation"]["applied"] is True
    assert result["imputation"]["primary_method"] == "role_model"
    assert len(result["frames"]) == len(frames)
    for frame, original in zip(result["frames"], frames, strict=True):
        visible = [p for p in frame["players"] if not p.get("imputed")]
        imputed = [p for p in frame["players"] if p.get("imputed")]
        assert len(frame["players"]) == 22
        assert frame["visible_player_count"] == len(original["players"])
        assert frame["imputed_player_count"] == len(imputed)
        assert frame["total_expected"] == 22
        assert len(visible) == len(original["players"])
        assert all(p.get("imputation_method") for p in imputed)
        assert all(p["observed"] is False for p in imputed)
        role_imputed = [
            p for p in imputed if p["imputation_method"] == "role_model"
        ]
        assert role_imputed
        assert all(p["uncertainty_radius"] == 5.0 for p in role_imputed)
        assert all(
            p["calibration"]["blend"]["imputation_speed_discount"] == 0.7
            for p in imputed
        )
        difference = np.asarray(frame["scalar_fields"]["difference"])
        assert difference.shape == (config.grid_y, config.grid_x)
        assert np.all(np.abs(difference) <= 1.0)


def test_animation_imputation_without_role_library_uses_l0(
    statsbomb_files,
) -> None:
    """Fall back to identity-supported L0 dead reckoning without the library."""
    bundle = load_statsbomb_bundle(
        statsbomb_files["events"], statsbomb_files["matches"],
        statsbomb_files["lineups"], statsbomb_files["three_sixty"], match_id=1,
    )
    lineups = _complete_lineups(bundle)
    # Leave only the actor visible in the shot frame so the L0 candidate
    # (the passer from the previous snapshot) is not absorbed by the greedy
    # anonymous visible-slot reservation.
    bundle.three_sixty["e4"]["freeze_frame"] = [
        row
        for row in bundle.three_sixty["e4"]["freeze_frame"]
        if row.get("actor") or not row.get("teammate")
    ]
    config = InteractionFieldConfig(grid_x=20, grid_y=12)
    frames = _snapshot_chunk_frames(bundle, config)

    result = impute_event_snapshot_chunk_frames(
        frames,
        bundle.events,
        bundle.three_sixty,
        lineups,
        bundle.match,
        config,
        role_imputer=None,
        role_imputer_limitations=[
            "Role imputer library is unavailable; L0 fallback is required."
        ],
    )

    imputed = [
        player
        for frame in result["frames"]
        for player in frame["players"]
        if player.get("imputed")
    ]
    assert imputed
    assert {p["imputation_method"] for p in imputed} == {"dead_reckoning"}
    assert result["imputation"]["primary_method"] == "dead_reckoning"
    assert any("L0 fallback" in item for item in result["limitations"])


def _create_analysis(statsbomb_files) -> str:
    with (
        statsbomb_files["events"].open("rb") as events,
        statsbomb_files["matches"].open("rb") as matches,
        statsbomb_files["lineups"].open("rb") as lineups,
        statsbomb_files["three_sixty"].open("rb") as three_sixty,
    ):
        response = client.post(
            "/api/football/analyses",
            files={
                "events_file": ("events.json", events, "application/json"),
                "matches_file": ("matches.json", matches, "application/json"),
                "lineups_file": ("lineups.json", lineups, "application/json"),
                "three_sixty_file": (
                    "three-sixty.json",
                    three_sixty,
                    "application/json",
                ),
            },
            data={"match_id": "1", "preset": "full_match"},
        )
    assert response.status_code == 202
    return response.json()["analysis_id"]


def test_animation_chunk_default_output_is_unchanged(statsbomb_files) -> None:
    """Keep the chunk contract byte-identical when imputation stays off."""
    analysis_id = _create_analysis(statsbomb_files)
    manifest = client.get(
        f"/api/football/analyses/{analysis_id}/animation/manifest"
    )
    assert manifest.status_code == 200
    chunk_url = manifest.json()["chunks"][0]["url"]

    default_response = client.get(chunk_url)
    explicit_off = client.get(f"{chunk_url}&impute_missing=false")
    assert default_response.status_code == 200
    assert explicit_off.status_code == 200
    assert default_response.content == explicit_off.content
    payload = default_response.json()
    assert "imputation" not in payload
    assert all(
        not player.get("imputed")
        for frame in payload["frames"]
        for player in frame["players"]
    )
    stored = json.loads(
        Path(
            client.app.state.settings.var_dir
        ).joinpath(
            "analyses",
            analysis_id,
            "revisions",
            "1",
            "animation",
            "event_snapshot",
            "chunks",
            "event-00000.json",
        ).read_text(encoding="utf-8")
    )
    assert payload == stored


def test_animation_chunk_impute_true_marks_players_without_library(
    statsbomb_files, tmp_path: Path,
) -> None:
    """Serve marked L0 imputed players and leave the stored chunk untouched."""
    # Keep only the shot-frame actor visible so an L0 candidate survives the
    # anonymous visible-slot reservation (the test var dir has no role model).
    three_sixty_payload = json.loads(
        statsbomb_files["three_sixty"].read_text(encoding="utf-8")
    )
    for frame in three_sixty_payload:
        if frame["event_uuid"] == "e4":
            frame["freeze_frame"] = [
                row
                for row in frame["freeze_frame"]
                if row.get("actor") or not row.get("teammate")
            ]
    modified = tmp_path / "three-sixty.json"
    modified.write_text(json.dumps(three_sixty_payload), encoding="utf-8")
    lineups_payload = json.loads(
        statsbomb_files["lineups"].read_text(encoding="utf-8")
    )
    for index in range(3, 12):
        lineups_payload[0]["lineup"].append(
            {
                "player_id": 100 + index,
                "player_name": f"Home {index}",
                "jersey_number": index,
                "positions": [{"position": "Center Midfield"}],
            }
        )
        lineups_payload[1]["lineup"].append(
            {
                "player_id": 200 + index,
                "player_name": f"Away {index}",
                "jersey_number": index,
                "positions": [{"position": "Center Back"}],
            }
        )
    modified_lineups = tmp_path / "lineups.json"
    modified_lineups.write_text(json.dumps(lineups_payload), encoding="utf-8")
    files = {
        **statsbomb_files,
        "three_sixty": modified,
        "lineups": modified_lineups,
    }
    analysis_id = _create_analysis(files)
    manifest = client.get(
        f"/api/football/analyses/{analysis_id}/animation/manifest"
    )
    chunk_url = manifest.json()["chunks"][0]["url"]

    response = client.get(f"{chunk_url}&impute_missing=true")
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["impute_missing"] is True
    assert payload["imputation"]["requested"] is True
    imputed = [
        player
        for frame in payload["frames"]
        for player in frame["players"]
        if player.get("imputed")
    ]
    assert imputed
    assert {p["imputation_method"] for p in imputed} == {"dead_reckoning"}
    assert all("uncertainty_radius" in p for p in imputed)
    assert all(
        frame["total_expected"] == 22 for frame in payload["frames"]
    )
    assert any(
        frame["visible_player_count"] < 22 for frame in payload["frames"]
    )

    stored = json.loads(
        Path(
            client.app.state.settings.var_dir
        ).joinpath(
            "analyses",
            analysis_id,
            "revisions",
            "1",
            "animation",
            "event_snapshot",
            "chunks",
            "event-00000.json",
        ).read_text(encoding="utf-8")
    )
    assert "imputation" not in stored
    assert all(
        not player.get("imputed")
        for frame in stored["frames"]
        for player in frame["players"]
    )
    cached_copy = client.get(f"{chunk_url}&impute_missing=true")
    assert cached_copy.status_code == 200
    assert cached_copy.json() == payload


def test_animation_imputation_performance_smoke(
    statsbomb_files, capsys
) -> None:
    """Record the per-chunk imputation cost for a 20-frame chunk."""
    bundle = load_statsbomb_bundle(
        statsbomb_files["events"], statsbomb_files["matches"],
        statsbomb_files["lineups"], statsbomb_files["three_sixty"], match_id=1,
    )
    lineups = _complete_lineups(bundle)
    config = InteractionFieldConfig(grid_x=60, grid_y=40)
    base_frames = _snapshot_chunk_frames(bundle, config)
    frames = [frame for _ in range(5) for frame in base_frames]
    assert len(frames) == 20

    start = time.perf_counter()
    result = impute_event_snapshot_chunk_frames(
        frames,
        bundle.events,
        bundle.three_sixty,
        lineups,
        bundle.match,
        config,
        role_imputer=_role_model(),
    )
    elapsed = time.perf_counter() - start
    with capsys.disabled():
        print(
            f"\nanimation imputation smoke: {elapsed * 1000:.1f} ms "
            f"for {len(frames)} frames"
        )
    assert result["imputation"]["applied"] is True
    assert elapsed < 3.0
