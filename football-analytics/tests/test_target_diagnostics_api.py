"""Read-only API contracts and reproducible real diagnostic artifacts."""

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.app.main import app

API = "/api/football/evaluation/target-diagnostics"
ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT/"outputs/target_diagnostics/20260916-target-diagnostics-v1b"


def test_diagnostics_api_revision_and_allowlist(tmp_path, monkeypatch):
    """Serve complete runs only, revalidate changed summaries and reject raw-file access."""
    monkeypatch.setenv("FOOTBALL_TARGET_DIAGNOSTICS_DIR", str(tmp_path))
    path = tmp_path/"run-1"
    path.mkdir()
    (path/"manifest.json").write_text(json.dumps({"status": "running"}))
    (path/"public_summary.json").write_text(json.dumps({"run_id": "run-1", "data_revision": "a"}))
    (path/"training_comparison.csv").write_text("source,split\nMetrica,held_out\n")
    with TestClient(app) as client:
        assert client.get(API).status_code == 404
        (path/"manifest.json").write_text(json.dumps({"status": "completed"}))
        response = client.get(API)
        assert response.status_code == 200 and response.json()["run_id"] == "run-1"
        tag = response.headers["etag"]
        assert client.get(API, headers={"If-None-Match": tag}).status_code == 304
        (path/"public_summary.json").write_text(json.dumps({"run_id": "run-1", "data_revision": "b"}))
        assert client.get(API, headers={"If-None-Match": tag}).status_code == 200
        assert "held_out" in client.get(API+"/run-1/files/training_comparison.csv").text
        for name in ["execution_freeze.json", "raw.csv", "unknown.json"]:
            assert client.get(API+"/run-1/files/"+name).status_code == 404
        assert client.get(API, params={"run_id": "../run-1"}).status_code == 404


@pytest.mark.skipif(not (RUN/"public_summary.json").exists(), reason="Real diagnostics not yet complete")
def test_real_diagnostics_same_rows_and_training_only_scales():
    """Detect altered artifacts, mismatched evaluation rows or outer-test normalization."""
    manifest = json.loads((RUN/"manifest.json").read_text())
    assert manifest["status"] == "completed"
    assert not manifest["default_model_changed"] and not manifest["scientific_gate_passed"]
    for name, digest in manifest["result_hashes"].items():
        assert hashlib.sha256((RUN/name).read_bytes()).hexdigest() == digest
    train = pd.read_csv(RUN/"training_comparison.csv")
    assert train.groupby(["test_match", "state"]).row_hash.nunique().eq(1).all()
    scales = pd.read_csv(RUN/"normalization.csv")
    for row in scales.itertuples():
        assert row.outer_test_match not in row.inner_train_matches.split("+")
        assert row.inner_validation_match != row.outer_test_match
        assert row.inner_validation_match not in row.inner_train_matches.split("+")
    scenarios = pd.read_csv(RUN/"scenario_summary.csv")
    assert len(scenarios) == 405
    assert len(pd.read_csv(RUN/"synthetic_recovery.csv")) == 192
    env = pd.read_csv(RUN/"environment_comparison.csv")
    assert env.query("environment_bin == -1").groupby(["test_match", "horizon_seconds"]).row_hash.nunique().eq(1).all()
    for table in (train, env, scenarios):
        valid = table.dropna(subset=["paired_mse_gain"])
        np.testing.assert_allclose(valid.baseline_rmse**2-valid.candidate_rmse**2, valid.paired_mse_gain, atol=1e-9)
