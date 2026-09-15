"""Diagnostic API regression and server-side blinding on synthetic fixtures."""

import json
from pathlib import Path

from fastapi.testclient import TestClient
import pytest


@pytest.fixture
def diagnostic_client(tmp_path: Path, monkeypatch):
    """Isolate synthetic diagnostic artifacts from all real research reviews."""
    from backend.app.main import app
    root = tmp_path/"run-qa"; (root/"cases").mkdir(parents=True)
    monkeypatch.setenv("FOOTBALL_DIAGNOSTICS_DIR", str(tmp_path))
    case_id = "a"*20
    import uuid
    analysis_id = str(uuid.uuid4())
    (root/"manifest.json").write_text(json.dumps({"run_id":"run-qa","analysis_id":analysis_id,"revision":1,"phase":"completed"}))
    (root/"cases"/(case_id+".json")).write_text(json.dumps({
        "case_id":case_id,"analysis_id":analysis_id,"revision":1,"source":"synthetic_ui_qa","match_id":"qa","player_id":"p",
        "period":1,"start_time":10.,"end_time":14.,"horizon_seconds":1.,"protocol_id":"qa",
        "sampling_group":"largest","paired_gain":999,"baseline_name":"K_g","candidate_name":"K_g+I_g",
        "observed_trajectory":[],"frames":[{"timestamp":10.,"target_timestamp":11.,"actual_start":[2,3],"actual_end":[3,3],
        "baseline":[2,4],"candidate":[3,4],"provider_detected":True,"target_detected":True,"components_native":[[1,0]]}]}))
    with TestClient(app) as client:
        yield client, analysis_id, case_id


def test_first_review_hidden_server_side(diagnostic_client):
    """Model names, score and extreme selection never reach the initial payload."""
    client, aid, cid = diagnostic_client
    base = f"/api/football/research-diagnostics/run-qa/cases/{cid}"
    response = client.get(base); assert response.status_code == 200
    data = response.json()
    assert data["blinded"]
    assert "sampling_group" not in data and "paired_gain" not in data and "baseline_name" not in data
    assert "candidate" not in data["frames"][0] and "components_native" not in data["frames"][0]
    assert client.get(base+"?reveal=true").status_code == 403


def test_review_binding_persistence_and_independence(diagnostic_client):
    """First reviews cannot cross revisions or reveal the other reviewer's models."""
    client, aid, cid = diagnostic_client
    base = f"/api/football/research-diagnostics/run-qa/cases/{cid}"
    body = {"analysis_id":aid,"revision":1,"reviewer_id":"reviewer_1","category":"undetermined",
            "secondary_categories":[],"evidence_time":10.5,"notes":"Synthetic test, not a human review", "overinterpretation":"uncertain"}
    assert client.post(base+"/reviews",json=body | {"revision":2}).status_code == 409
    assert client.post(base+"/reviews",json=body | {"evidence_time":100}).status_code == 422
    assert client.post(base+"/reviews",json=body).status_code == 201
    assert client.post(base+"/reviews",json=body).status_code == 409
    assert client.get(base+"?reveal=true").json()["blinded"] is False
    assert client.get(base+"?reveal=true&reviewer_id=reviewer_2").status_code == 403
    summary = client.get("/api/football/research-diagnostics/run-qa").json()
    assert summary["review_summary"]["status"] == "pending"
    assert summary["category_distribution"]["undetermined"] == 1


def test_unknown_run_and_file_allowlist(diagnostic_client):
    """Unknown cases and hidden manifest exports return explicit errors."""
    client, _, _ = diagnostic_client
    assert client.get("/api/football/research-diagnostics/no-run").status_code == 404
    assert client.get("/api/football/research-diagnostics/run-qa/cases/invalid").status_code == 404
    assert client.get("/api/football/research-diagnostics/run-qa/files/case_manifest.csv").status_code == 404
    page = client.get("/research/strong-kinematic-null")
    assert page.status_code == 200 and "diag-case-canvas" in page.text
