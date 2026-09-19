"""Bounded API delivery and exact real-artifact comparability."""

import ast
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
from fastapi.testclient import TestClient

from backend.app.main import app

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT/"outputs/temporal_diagnostics/20260919-temporal-response-v1"
API = "/api/football/evaluation/temporal-response"


def test_readonly_api_completion_etag_and_exports(tmp_path: Path, monkeypatch) -> None:
    """Do not show running jobs, allow stale cache or expose internal fits."""
    monkeypatch.setenv("FOOTBALL_TEMPORAL_DIAGNOSTICS_DIR", str(tmp_path))
    path = tmp_path/"run-a"; path.mkdir()
    (path/"manifest.json").write_text('{"status":"running"}')
    (path/"public_summary.json").write_text('{"run_id":"run-a","data_revision":"1"}')
    (path/"evaluation.csv").write_text("comparison,split\nquadratic_vs_linear,held_out\n")
    with TestClient(app) as client:
        assert client.get(API).status_code == 404
        (path/"manifest.json").write_text('{"status":"completed"}')
        response = client.get(API); assert response.status_code == 200
        tag = response.headers["etag"]
        assert client.get(API, headers={"If-None-Match": tag}).status_code == 304
        (path/"public_summary.json").write_text('{"run_id":"run-a","data_revision":"2"}')
        assert client.get(API, headers={"If-None-Match": tag}).status_code == 200
        assert "held_out" in client.get(API+"/run-a/files/evaluation.csv").text
        assert client.get(API+"/run-a/files/execution_freeze.json").status_code == 404
        assert client.get(API, params={"run_id": "../run-a"}).status_code == 404
        assert client.get(API, params={"run_id": "missing"}).status_code == 404


def test_real_temporal_artifacts_and_pre_fit_manifest() -> None:
    """Check identical rows, additive paired losses, unique pairs and no gate promotion."""
    manifest = json.loads((RUN/"manifest.json").read_text())
    assert manifest["status"] == "completed"
    assert manifest["eligibility_frozen_at"] <= manifest["fitting_started_at"]
    assert not manifest["default_model_changed"] and not manifest["scientific_gate_passed"]
    for name, digest in manifest["result_hashes"].items():
        assert hashlib.sha256((RUN/name).read_bytes()).hexdigest() == digest
    assert hashlib.sha256((RUN/"public_summary.json").read_bytes()).hexdigest() == manifest["public_summary_sha256"]
    table = pd.read_csv(RUN/"evaluation.csv")
    assert len(table) == 135
    assert table.groupby(["test_match", "state"]).row_hash.nunique().eq(1).all()
    np.testing.assert_allclose(table.baseline_rmse**2-table.candidate_rmse**2, table.paired_mse_gain, atol=1e-9)
    pairs = pd.read_csv(RUN/"offball_manifest.csv")
    assert not pairs.duplicated(["match_id", "period", "frame_index", "player_id"]).any()
    assert pairs.pair_distance_m.lt(5).all() and pairs.defender_ball_distance_m.gt(15).all() and pairs.opponent_ball_distance_m.gt(15).all()
    audit = pd.read_csv(RUN/"offball_summary.csv")
    assert audit.common_origins.sum() == 95428 and audit.qualified_origins.sum() == len(pairs)
    assert audit[["qualified_origins", "missing_origin_coordinates", "defender_near_ball", "no_eligible_nearby_opponent"]].sum(axis=1).equals(audit.common_origins)
    for path in (RUN/"models").glob("*.json"):
        model = json.loads(path.read_text())
        if "test_match" in model:
            assert model["test_match"] not in model["train_matches"]
            assert model["horizons"] == [1., 2., 3.]


def test_execution_entrypoints_parse() -> None:
    """Catch syntax errors in real evaluation scripts as part of the complete suite."""
    for name in ("run_temporal_response.py", "summarize_temporal_response.py"):
        ast.parse((ROOT/"scripts"/name).read_text())
