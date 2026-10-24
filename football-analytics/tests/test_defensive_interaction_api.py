"""Contract tests for the Phase-2 defensive-interaction research endpoint."""

from __future__ import annotations

import json
import gzip
from pathlib import Path
from types import SimpleNamespace

import pytest

from backend.app.services.analysis import AnalysisService
from backend.app.settings import Settings


def test_compressed_public_replay_preserves_full_api_payload(tmp_path):
    service = _service(tmp_path)
    original = service.load_defensive_interaction("analysis-1", 1)
    path = service.storage.defensive_interaction_sequence_path()
    path.with_suffix(".json.gz").write_bytes(gzip.compress(path.read_bytes(), mtime=0))
    path.unlink()
    # A fresh service avoids the in-process response cache masking decoding errors.
    fresh = AnalysisService(service.settings, service.repository)
    assert fresh.load_defensive_interaction("analysis-1", 1) == original


class _Repository:
    """Minimal record repository for isolated service tests."""

    def __init__(self, record) -> None:
        self.record = record

    def get(self, analysis_id: str):
        """Return the configured record for its stable analysis ID."""
        return self.record if analysis_id == self.record.analysis_id else None


def _service(tmp_path: Path, dataset_id: str = "metrica-sample-game-3") -> AnalysisService:
    settings = Settings(
        project_root=tmp_path,
        var_dir=tmp_path / "var",
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        cors_origins=(),
    )
    settings.ensure_directories()
    record = SimpleNamespace(
        analysis_id="analysis-1",
        latest_revision=1,
        inputs_json={"dataset_id": dataset_id},
    )
    service = AnalysisService(settings, _Repository(record))
    service.storage.result_path("analysis-1", 1).write_text(
        json.dumps({"analysis_id": "analysis-1", "revision": 1}),
        encoding="utf-8",
    )
    output = service.storage.defensive_interaction_dir()
    output.mkdir(parents=True, exist_ok=True)
    service.storage.defensive_interaction_sequence_path().write_text(
        json.dumps(
            {
                "dataset_id": "metrica-sample-game-3",
                "frame_count": 1,
                "selected_defender_id": "Home-1",
                "marking_network": {
                    "parameters": {"distance_threshold_metres": 5.0},
                    "player_metrics": [{
                        "defender_id": "Home-1",
                        "total_marking_seconds": 0.2,
                        "normalized_target_entropy": 0.0,
                        "primary_target_switches": 0,
                    }],
                    "pair_metrics": [],
                    "coordination": [],
                    "similarity": [],
                },
                "frames": [
                    {
                        "is_observed": True,
                        "is_interpolated": False,
                        "defending_team": "Home",
                        "players": [
                            {"id": "Home-1", "name": "Home-1", "team": "Home"},
                            {"id": "Away-9", "name": "Away-9", "team": "Away"},
                        ],
                        "forces": [
                            {
                                "player_id": "Home-1",
                                "top_opponent_indices": [0],
                            }
                        ],
                        "marking_network": {
                            "edge_count": 1,
                            "angle_unavailable_pair_count": 0,
                            "edges": [{
                                "defender_id": "Home-1",
                                "attacker_id": "Away-9",
                                "distance_metres": 3.0,
                                "angle_degrees": 10.0,
                                "is_primary": True,
                            }],
                        },
                    }
                ],
                "limitations": ["anonymous sample players"],
            }
        ),
        encoding="utf-8",
    )
    service.storage.defensive_interaction_report_path().write_text(
        json.dumps(
            {
                "model": {"force_names": ["ball_carrier"]},
                "selected_distance_scales_metres": {"ball": 18.0},
                "gate": {"status": "passed"},
            }
        ),
        encoding="utf-8",
    )
    service.storage.defensive_interaction_ablation_path().write_text(
        "fold,train_games,test_game,ablation,removed_terms,state_gating,"
        "position_rmse,position_mae,direction_angle_error_degrees,speed_mae,"
        "game_id,horizon_seconds,model,scope,scope_value,sample_count,"
        "improvement_vs_constant_velocity\n"
        "fold-1,g1+g2,sample-game-3,without_ball_carrier,ball_carrier,True,"
        "0.744314,0.604454,13.9,0.36,sample-game-3,1.0,phase2,overall,all,"
        "38500,0.035038\n",
        encoding="utf-8",
    )
    return service


def test_defensive_interaction_returns_revision_scoped_contract(tmp_path: Path) -> None:
    """The endpoint payload must retain observed-data and evaluation evidence."""
    payload = _service(tmp_path).load_defensive_interaction("analysis-1")
    assert payload["analysis_id"] == "analysis-1"
    assert payload["revision"] == 1
    assert payload["frames"][0]["is_observed"] is True
    assert payload["frames"][0]["is_interpolated"] is False
    assert payload["model"]["selected_distance_scales_metres"]["ball"] == 18.0
    assert payload["evaluation"]["gate"]["status"] == "passed"
    assert payload["evaluation"]["ablation"][0]["removed_terms"] == [
        "ball_carrier"
    ]
    assert payload["frames"][0]["forces"][0]["top_opponents"][0][
        "player_id"
    ] == "Away-9"


def test_defensive_interaction_manifest_and_chunks_preserve_frames(
    tmp_path: Path,
) -> None:
    """Split the replay response without resampling or dropping frame data."""
    service = _service(tmp_path)
    path = service.storage.defensive_interaction_sequence_path()
    sequence = json.loads(path.read_text(encoding="utf-8"))
    source_frame = sequence["frames"][0]
    sequence["frames"] = [
        {**source_frame, "frame_id": index, "timestamp": index * 0.04}
        for index in range(17)
    ]
    sequence["frame_count"] = 17
    path.write_text(json.dumps(sequence), encoding="utf-8")

    manifest = service.load_defensive_interaction_manifest("analysis-1")
    assert manifest["total_frames"] == 17
    assert "frames" not in manifest
    assert [row["frame_count"] for row in manifest["chunks"]] == [4, 4, 4, 4, 1]

    rebuilt = []
    for descriptor in manifest["chunks"]:
        chunk = service.load_defensive_interaction_chunk(
            "analysis-1", descriptor["chunk_id"]
        )
        rebuilt.extend(chunk["frames"])
    assert [frame["frame_id"] for frame in rebuilt] == list(range(17))
    assert rebuilt[-1]["timestamp"] == pytest.approx(0.64)


def test_defensive_interaction_rejects_provider_pooling(tmp_path: Path) -> None:
    """StatsBomb or other providers cannot silently reuse Metrica coefficients."""
    with pytest.raises(ValueError, match="Metrica"):
        _service(tmp_path, "statsbomb-example").load_defensive_interaction(
            "analysis-1"
        )


def test_marking_network_is_additive_and_revision_scoped(tmp_path: Path) -> None:
    """The new contract reuses the Phase-2 sequence without changing old fields."""
    payload = _service(tmp_path).load_marking_network("analysis-1")
    assert payload["analysis_id"] == "analysis-1"
    assert payload["revision"] == 1
    assert payload["available"] is True
    assert payload["frames"][0]["marking_network"]["edge_count"] == 1
    assert payload["marking_network"]["parameters"]["distance_threshold_metres"] == 5.0


def test_marking_network_returns_explicit_insufficient_status(tmp_path: Path) -> None:
    """An old cache without native tracking must not invent network edges."""
    service = _service(tmp_path)
    path = service.storage.defensive_interaction_sequence_path()
    sequence = json.loads(path.read_text(encoding="utf-8"))
    sequence.pop("marking_network")
    path.write_text(json.dumps(sequence), encoding="utf-8")
    payload = service.load_marking_network("analysis-1")
    assert payload["available"] is False
    assert payload["status"] == "data_insufficient"


def test_defensive_interaction_supports_game_one_shot_anchor(tmp_path: Path) -> None:
    """Game 1 can return a packaged explicitly selected shot sequence."""
    service = _service(tmp_path, "metrica-sample-game-1")
    path = service.storage.defensive_interaction_sequence_path(
        "metrica-sample-game-1", 2289
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "dataset_id": "metrica-sample-game-1",
                "frame_count": 1,
                "anchor_event": {"frame_id": "2289"},
                "shot_anchors": [{"anchor_frame": 2289, "is_goal": True}],
                "frames": [],
                "limitations": [],
            }
        ),
        encoding="utf-8",
    )
    payload = service.load_defensive_interaction(
        "analysis-1", anchor_frame=2289
    )
    assert payload["dataset_id"] == "metrica-sample-game-1"
    assert payload["anchor_event"]["frame_id"] == "2289"


def test_packaged_tracking_animation_is_read_from_snapshot(tmp_path: Path) -> None:
    """Serverless tracking replay must use the packaged revision-one files."""
    service = _service(tmp_path, "metrica-sample-game-1")
    snapshot = (
        service.storage.settings.snapshot_dir
        / "analysis-1"
        / "animation"
        / "continuous_tracking"
    )
    chunk = snapshot / "chunks" / "tracking-0000.json"
    chunk.parent.mkdir(parents=True, exist_ok=True)
    (snapshot / "manifest.json").write_text(
        json.dumps(
            {
                "schema_version": 2,
                "data_mode": "continuous_tracking",
                "total_frames": 1,
                "chunks": [{"chunk_id": "tracking-0000"}],
            }
        ),
        encoding="utf-8",
    )
    chunk.write_text(json.dumps({"frames": [{"frame_id": 1}]}), encoding="utf-8")

    manifest = service.load_animation_manifest("analysis-1", revision=1)
    assert manifest["data_mode"] == "continuous_tracking"
    assert service.storage.animation_chunk_path(
        "analysis-1", 1, "continuous_tracking", "tracking-0000"
    ) == chunk
