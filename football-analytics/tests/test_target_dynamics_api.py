"""Public research contracts and immutable real-run consistency checks."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.app.main import app

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "outputs/target_dynamics/20260915-target-feasibility-v1"
API = "/api/football/evaluation/target-dynamics"


def test_deployment_artifact_rules_fit_platform_schema() -> None:
    """Keep added research includes within Vercel's 256-character rule limit."""
    config = json.loads((ROOT / "vercel.json").read_text())["functions"]["api/index.py"]
    assert len(config["includeFiles"]) <= 256
    assert len(config["excludeFiles"]) <= 256
    assert "outputs/**" in config["includeFiles"]
    files = json.loads((ROOT / "release/public-manifest.json").read_text())["files"]
    assert "outputs/target_dynamics/20260915-target-feasibility-v1/public_summary.json" in files
    assert not any(name.endswith("paired_errors.parquet") for name in files)


@pytest.fixture
def research_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    """Serve isolated, compact artifacts without any external storage writes."""
    monkeypatch.setenv("FOOTBALL_TARGET_DYNAMICS_DIR", str(tmp_path))
    run = tmp_path / "test-run"
    (run / "cases").mkdir(parents=True)
    (run / "manifest.json").write_text(json.dumps({"status": "completed"}))
    (run / "public_summary.json").write_text(json.dumps({
        "run_id": "test-run", "data_revision": "first", "cases": [{"case_id": "a" * 20}],
        "closeout_rows": ["large"], "target_rows": ["large"], "investment_gate_passed": False,
    }))
    (run / "cases" / ("a" * 20 + ".json")).write_text(json.dumps({"case_id": "a" * 20, "times": [0, .04]}))
    (run / "target_evaluation.csv").write_text("source,split\nMetrica,held_out\n")
    with TestClient(app) as client:
        yield client


def test_compact_summary_and_content_revalidation(research_client: TestClient, tmp_path: Path) -> None:
    """Prevent stale results and exclude per-row payloads from the first request."""
    response = research_client.get(API)
    assert response.status_code == 200
    assert response.json()["case_count"] == 1
    assert "target_rows" not in response.json() and "closeout_rows" not in response.json()
    tag = response.headers["etag"]
    assert research_client.get(API, headers={"If-None-Match": tag}).status_code == 304
    file = tmp_path / "test-run/public_summary.json"
    payload = json.loads(file.read_text())
    payload["data_revision"] = "second"
    file.write_text(json.dumps(payload))
    changed = research_client.get(API, headers={"If-None-Match": tag})
    assert changed.status_code == 200 and changed.headers["etag"] != tag
    assert "no-cache" in changed.headers["cache-control"]


def test_case_and_export_allowlist(research_client: TestClient) -> None:
    """Allow one case or named small export, never fits or raw inputs."""
    assert research_client.get(f"{API}/test-run/cases/" + "a" * 20).json()["times"] == [0, .04]
    response = research_client.get(f"{API}/test-run/files/target_evaluation.csv")
    assert response.status_code == 200 and "held_out" in response.text
    for suffix in ["files/execution_freeze.json", "cases/unknown", "cases/" + "b" * 20]:
        assert research_client.get(f"{API}/test-run/{suffix}").status_code == 404


def test_unknown_and_incomplete_run(research_client: TestClient, tmp_path: Path) -> None:
    """Incomplete or traversing run requests cannot expose partial outcomes."""
    for run_id in ["absent", "../test-run"]:
        assert research_client.get(API, params={"run_id": run_id}).status_code == 404
    (tmp_path / "test-run/manifest.json").write_text(json.dumps({"status": "running"}))
    assert research_client.get(API).status_code == 404


@pytest.mark.skipif(not RUN.exists(), reason="Real-run artifacts not installed")
def test_real_run_integrity_and_paired_rows() -> None:
    """Verify real artifacts, common populations, and explicit negative outcomes."""
    manifest = json.loads((RUN / "manifest.json").read_text())
    assert manifest["status"] == "completed"
    for path, expected in manifest["files"].items():
        assert hashlib.sha256((RUN / path).read_bytes()).hexdigest() == expected, path
    target = pd.read_csv(RUN / "target_evaluation.csv")
    closeout = pd.read_csv(RUN / "closeout_evaluation.csv")
    assert set(target.split) == set(closeout.split) == {"held_out"}
    assert target.groupby(["test_match", "state"]).row_hash.nunique().eq(1).all()
    assert closeout.groupby(["source", "test_match", "state"]).row_hash.nunique().eq(1).all()
    for table in (target, closeout):
        np.testing.assert_allclose(table.baseline_rmse ** 2 - table.candidate_rmse ** 2, table.paired_mse_gain, atol=1e-10)
        for row in table.itertuples():
            assert row.test_match not in row.train_matches.split("+")
    summary = json.loads((RUN / "public_summary.json").read_text())
    assert not summary["default_model_changed"] and not summary["scientific_gate_passed"]
    assert not summary["investment_gate_passed"]
    assert len(summary["cases"]) == 12
    for case in summary["cases"]:
        item = json.loads((RUN / "cases" / (case["case_id"] + ".json")).read_text())
        assert item["human_review"] == "pending" and len(item["times"]) == 76
        np.testing.assert_allclose(np.diff(item["times"]), .04)
