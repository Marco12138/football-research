"""Contract tests for the Phase-2 defensive-interaction research endpoint."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from backend.app.services.analysis import AnalysisService
from backend.app.settings import Settings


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
                "frames": [{"is_observed": True, "is_interpolated": False}],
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


def test_defensive_interaction_rejects_provider_pooling(tmp_path: Path) -> None:
    """StatsBomb or other providers cannot silently reuse Metrica coefficients."""
    with pytest.raises(ValueError, match="Metrica"):
        _service(tmp_path, "statsbomb-example").load_defensive_interaction(
            "analysis-1"
        )
