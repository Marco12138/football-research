"""Regression checks for additive comparison corrections and cache identity."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import sys
from dataclasses import replace

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from build_comparison_correction import build_correction  # noqa: E402
from backend.app.main import app  # noqa: E402


def test_correction_preserves_historical_bytes_and_definitions() -> None:
    """Publishing metadata must not refit, replace or promote legacy evidence."""
    historical = ROOT / "outputs/strong_kinematic_null/public_summary.json"
    before = historical.read_bytes()
    result = build_correction(ROOT)
    assert historical.read_bytes() == before
    assert result["inputs"][-1]["sha256"] == hashlib.sha256(before).hexdigest()
    assert result["model_default_changed"] is False
    assert result["p3_completed"] is False
    assert result["definitions"]["B"]["candidate"] == "K_g + I_g"
    assert result["definitions"]["C"]["candidate"] == "K_gs + I_gs"
    assert result["definitions"]["D"]["candidate"] == "K_gs + I_g"
    assert "mean_opponent_detected_share" not in json.dumps(result)
    assert len(result["rows"]) == 195
    assert len(result["summaries"]) == 30
    assert any(r["comparison"] == "B" and r["gain_pct"] < 0 for r in result["rows"])
    assert result == build_correction(ROOT)
    json.dumps(result, allow_nan=False)


def test_correction_api_is_additive_and_content_invalidates_cache(tmp_path, monkeypatch) -> None:
    """Same-size metadata edits must change ETag even when mtime is unchanged."""
    service = app.state.analysis_service
    original = json.loads((ROOT / "outputs/strong_kinematic_null/public_summary.json").read_text())
    legacy = tmp_path / "outputs/strong_kinematic_null/public_summary.json"
    legacy.parent.mkdir(parents=True)
    legacy.write_text(json.dumps(original))
    correction = tmp_path / "outputs/publication_corrections/comparison_labels_v1.json"
    correction.parent.mkdir(parents=True)
    correction.write_text('{"notice":"A"}')
    monkeypatch.setattr(service, "settings", replace(service.settings, project_root=tmp_path))
    client = TestClient(app)
    url = "/api/football/evaluation/strong-kinematic-null"
    first = client.get(url)
    assert first.status_code == 200
    assert first.json()["sources"] == original["sources"]
    assert first.json()["publication_correction"]["notice"] == "A"
    assert client.get(url, headers={"If-None-Match": first.headers["etag"]}).status_code == 304
    stat = correction.stat()
    correction.write_text('{"notice":"B"}')
    os.utime(correction, ns=(stat.st_atime_ns, stat.st_mtime_ns))
    second = client.get(url, headers={"If-None-Match": first.headers["etag"]})
    assert second.status_code == 200
    assert second.headers["etag"] != first.headers["etag"]
    assert second.json()["publication_correction"]["notice"] == "B"


def test_legacy_api_without_correction_remains_supported(tmp_path, monkeypatch) -> None:
    """An older deployment may omit the new optional correction artifact."""
    legacy = tmp_path / "outputs/strong_kinematic_null/public_summary.json"
    legacy.parent.mkdir(parents=True)
    legacy.write_text('{"sources":{},"data_revision":"legacy"}')
    service = app.state.analysis_service
    monkeypatch.setattr(service, "settings", replace(service.settings, project_root=tmp_path))
    response = TestClient(app).get("/api/football/evaluation/strong-kinematic-null")
    assert response.status_code == 200
    assert response.json() == {"sources": {}, "data_revision": "legacy"}
