"""Immutable evidence, explicit future reveal, split discipline and privacy."""
import gzip
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
import pandas as pd
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from backend.app.api import event_geometry as api
from football_analytics import event_geometry as eg

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/"outputs/event_geometry"/eg.RUN


@pytest.fixture
def client():
    """Use read-only real derived artifacts, never the production opinion database."""
    app = FastAPI()
    app.state.settings = SimpleNamespace(project_root=ROOT)
    app.include_router(api.router)
    return TestClient(app)


def test_summary_and_class_order(client) -> None:
    """Explicit class order prevents alphabetically serialized labels swapping probabilities."""
    r = client.get("/bridge")
    assert r.status_code == 200
    data = r.json()
    assert data["class_order"] == list(eg.CLASSES)
    assert data["eligibility"]["matches"] == 31 and data["eligibility"]["audited_matches"] == 34
    assert all("label" not in c and "difference" not in c for c in data["cases"])
    assert client.get("/bridge", headers={"If-None-Match": r.headers["etag"]}).status_code == 304


def test_all_cases_are_separated_from_reveal(client) -> None:
    """All 16 public examples contain observed snapshots and keep future labels separate."""
    summary = client.get("/bridge").json()
    assert len(summary["cases"]) == 16
    for case in summary["cases"]:
        url = "/bridge/cases/"+case["event_id"]
        origin = client.get(url).json()
        assert "reveal" not in origin and "target_id" not in origin
        assert origin["origin"]["end"] is None and origin["origin"]["outcome"] is None
        assert origin["class_order"] == list(eg.CLASSES)
        for p in origin["prediction"].values():
            assert sum(p) == pytest.approx(1.)
        reveal = client.get(url+"/reveal").json()
        assert reveal["label"] in eg.CLASSES
        assert any(r["event_id"] == case["event_id"] for r in reveal["chain"])
        for r in reveal["chain"]:
            if r["snapshot"]:
                assert r["snapshot"]["is_interpolated"] is False
                assert all(p["name"] is None for p in r["snapshot"]["players"] if not p["actor"])


def test_exports_unknown_cases_and_no_writes(client) -> None:
    """Only explicit derived exports are reachable and all routes are read-only."""
    for name in api.EXPORTS:
        assert client.get("/bridge/files/"+name).status_code == 200
    assert client.get("/bridge/files/samples.json.gz").status_code == 404
    assert client.get("/bridge/cases/unknown").status_code == 404
    assert client.get("/bridge/cases/00000000-0000-0000-0000-000000000000").status_code == 404
    assert client.post("/bridge", json={"opinion":"test"}).status_code == 405


def test_completed_run_keeps_exact_pairing_and_outer_match_isolation() -> None:
    """Every arm shares scoring IDs and all inner/outer fits exclude the test match."""
    manifest = json.loads((OUT/"manifest.json").read_text())
    for name, expected in manifest["files"].items():
        assert hashlib.sha256((OUT/name).read_bytes()).hexdigest() == expected
    metrics = pd.read_csv(OUT/"evaluation.csv")
    for _, rows in metrics.groupby(["scheme", "match_id"]):
        assert rows.scoring_row_hash.nunique() == 1 and len(rows) == 4 and rows.n.nunique() == 1
    models = json.loads((OUT/"fitted_models.json").read_text())
    for m in models:
        assert not set(m["test_matches"]) & set(m["training_matches"])
    inner = pd.read_csv(OUT/"inner_selection.csv")
    for r in inner[inner.inner_group.ne("mean")].to_dict("records"):
        assert not set(json.loads(r["training_matches"])) & set(json.loads(r["validation_matches"]))
        if r["scheme"] == "leave_match_out":
            assert int(r["fold"]) not in json.loads(r["training_matches"])+json.loads(r["validation_matches"])


def test_temporal_cut_remains_original_34_matches_and_failures_retained() -> None:
    """Three quarantined fixtures must not move the predeclared chronology boundary."""
    freeze = json.loads((OUT/"sample_freeze.json").read_text())
    models = json.loads((OUT/"fitted_models.json").read_text())
    chronology = freeze["chronological_matches"]
    for m in models:
        if m["scheme"] == "forward_time":
            assert set(m["training_matches"]) <= set(chronology[:22])
            assert set(m["test_matches"]) <= set(chronology[22:])
            assert len(m["training_matches"]) == 21 and len(m["test_matches"]) == 10
    alignment = pd.read_csv(OUT/"alignment.csv")
    assert set(alignment[alignment.quarantined].match_id) == {3895158,3895266,3895309}
    audit = pd.read_csv(OUT/"candidate_audit.csv")
    assert len(audit[audit.status.ne("scorable")]) > 0
    assert set(audit.match_id) == set(chronology)
