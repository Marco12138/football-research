"""Published audit contracts, content cache invalidation and frozen evidence checks."""

import hashlib
import json
from pathlib import Path

from fastapi.testclient import TestClient
import pandas as pd
import pytest

from backend.app.main import app

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT/"outputs/skillcorner_clock_audit/20260922-clock-semantics-v1"
API = "/api/football/evaluation/clock-audit"


def test_real_audit_manifest_and_old_reference_bytes() -> None:
    """Every derived artifact and pre-existing reference keeps the frozen content hash."""
    manifest = json.loads((RUN/"manifest.json").read_text())
    assert manifest["status"] == "completed"
    assert manifest["models_refitted"] is manifest["default_model_changed"] is manifest["s4_authorized"] is False
    for name, expected in manifest["result_hashes"].items():
        assert hashlib.sha256((RUN/name).read_bytes()).hexdigest() == expected, name
    for name, expected in manifest["input_hashes"].items():
        if name.startswith("outputs/"):
            assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest() == expected, name


def test_complete_time_results_and_denominators() -> None:
    """Reconcile all event classes, failures and S1 ratios against detailed records."""
    public = json.loads((RUN/"public_summary.json").read_text())
    events = pd.read_csv(RUN/"event_clock_checks.csv")
    assert len(events) == 8911 and events.match_id.nunique() == 10
    assert events.automatic_correction.eq(False).all()
    assert len(events) == sum(public["totals"][k] for k in ("engagement_start_matches", "physical_start_only", "neither_start_matches", "unavailable"))
    assert len(public["matches"]) == 10 and public["totals"]["dependency_passed_matches"] == 10
    for r in public["matches"]:
        assert r["dependency_unchanged"] and r["feature_anchors"] > 0
        assert r["events"] == int(events.match_id.eq(int(r["match_id"])).sum())
    phase = pd.read_csv(RUN/"phase_checks.csv").query("sequence == 'legacy_loaded'")
    assert public["totals"]["phase_missing_end_collapses"] == int(phase.legacy_missing_end_collapse.sum())
    assert public["supplier_label_online_causality"] == "unknown"
    for r in public["offball_denominators"]:
        assert r["same_over_all"] == pytest.approx(r["eligible_over_all"]*r["same_over_eligible"])


def test_summary_separates_large_rows_and_files_are_downloadable() -> None:
    """Serve derived evidence with an explicit version, not raw tracking or partial data."""
    with TestClient(app) as client:
        response = client.get(API)
        assert response.status_code == 200
        assert len(response.content) < 60000
        assert "event_clock_checks" not in response.json()
        assert response.json()["s4_authorized"] is False
        etag = response.headers["etag"]
        assert client.get(API, headers={"If-None-Match": etag}).status_code == 304
        prefix = API+"/"+RUN.name
        data = client.get(prefix+"/exports/offball_denominators.csv")
        assert data.status_code == 200 and b"same_over_eligible" in data.content
        assert client.get(prefix+"/exports/offball_denominators.csv", headers={"If-None-Match": data.headers["etag"]}).status_code == 304
        assert client.get(prefix+"/figures/offball_denominators.png").headers["content-type"] == "image/png"
        assert client.get(prefix+"/exports/tracking.jsonl").status_code == 404
        assert client.get(API, params={"run_id": "../../other"}).status_code == 404
        assert client.get(API, params={"run_id": "unknown"}).status_code == 404


def test_content_update_invalidates_cache_and_unmatched_hash_fails_closed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A corrected, coherently versioned summary cannot receive an old 304 response."""
    monkeypatch.setenv("FOOTBALL_CLOCK_AUDIT_DIR", str(tmp_path))
    run = tmp_path/"fixture"; run.mkdir()

    def publish(value: int) -> None:
        """Write a coherent synthetic revision without changing any real result."""
        raw = json.dumps({"run_id": "fixture", "value": value, "data_revision": str(value)}).encode()
        (run/"public_summary.json").write_bytes(raw)
        (run/"manifest.json").write_text(json.dumps({"status": "completed", "public_summary_sha256": hashlib.sha256(raw).hexdigest()}))

    publish(1)
    with TestClient(app) as client:
        old = client.get(API).headers["etag"]
        publish(2)
        new = client.get(API, headers={"If-None-Match": old})
        assert new.status_code == 200 and new.headers["etag"] != old and new.json()["value"] == 2
        (run/"public_summary.json").write_text('{}')
        assert client.get(API).status_code == 409
        (run/"manifest.json").write_text('{"status":"running"}')
        assert client.get(API).status_code == 404
