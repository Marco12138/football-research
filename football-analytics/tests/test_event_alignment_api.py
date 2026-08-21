"""Contract tests for event-to-tracking alignment evidence."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from backend.app.services.analysis import AnalysisService
from backend.app.settings import Settings


class _Repository:
    """Minimal repository used by the service contract tests."""

    def __init__(self, record) -> None:
        self.record = record

    def get(self, analysis_id: str):
        """Return the configured record for its stable identifier."""
        return self.record if analysis_id == self.record.analysis_id else None


def _service(tmp_path: Path) -> tuple[AnalysisService, SimpleNamespace]:
    settings = Settings(
        project_root=tmp_path,
        var_dir=tmp_path / "var",
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        cors_origins=(),
    )
    settings.ensure_directories()
    record = SimpleNamespace(
        analysis_id="alignment-analysis",
        latest_revision=1,
        inputs_json={"dataset_id": "metrica-sample-game-1"},
    )
    return AnalysisService(settings, _Repository(record)), record


def test_alignment_contract_preserves_provider_frame(tmp_path: Path) -> None:
    """The response must expose audit offsets without replacing source frames."""
    service, record = _service(tmp_path)
    artifact_path = service.storage.event_tracking_alignment_path(
        "metrica-sample-game-1"
    )
    artifact_path.parent.mkdir(parents=True, exist_ok=True)
    artifact_path.write_text(json.dumps({
        "data_mode": "continuous_tracking",
        "summary": {
            "matched_event_count": 1,
            "match_rate": 1.0,
            "quality_gate_passed": True,
        },
        "rows": [{
            "event_id": "event-1",
            "documented_frame": 100,
            "refined_frame": 102,
            "offset_seconds": 0.08,
            "alignment_status": "verified",
            "minimum_actor_ball_distance": 0.4,
        }],
        "parameters": {"minimum_match_rate": 0.8},
        "limitations": ["audit only"],
    }), encoding="utf-8")

    payload = service.load_event_tracking_alignment(
        record.analysis_id, revision=1, frame_id=101
    )

    assert payload["summary"]["quality_gate_passed"] is True
    assert payload["selected_events"][0]["documented_frame"] == 100
    assert payload["selected_events"][0]["refined_frame"] == 102
    assert payload["provenance"]["documented_event_frame_preserved"] is True


def test_alignment_unknown_event_is_explicit(tmp_path: Path) -> None:
    """Unknown event IDs should fail clearly instead of returning false evidence."""
    service, record = _service(tmp_path)
    path = service.storage.event_tracking_alignment_path("metrica-sample-game-1")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"rows": [], "summary": {}}), encoding="utf-8")

    with pytest.raises(ValueError, match="event_id"):
        service.load_event_tracking_alignment(
            record.analysis_id, revision=1, event_id="missing"
        )


def test_alignment_panel_uses_existing_defensive_anchor() -> None:
    """The quality panel must query by the existing replay anchor frame."""
    root = Path(__file__).resolve().parents[1]
    template = (root / "frontend/templates/analysis.html").read_text(encoding="utf-8")
    script = (root / "frontend/static/js/analysis.js").read_text(encoding="utf-8")
    assert 'id="event-alignment-quality"' in template
    assert "/event-alignment?" in script
    assert "fetchEventAlignment(payload.anchor_event?.frame_id)" in script
    assert "phase2_causal" in script
