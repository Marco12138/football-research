"""Isolated API checks; synthetic reviews never enter the published human-review pool."""

import csv
import json
import uuid

from fastapi.testclient import TestClient
import pytest


@pytest.fixture
def residual_client(tmp_path, monkeypatch):
    """Create a small separate run with a unique analysis identity."""
    from backend.app.main import app
    root = tmp_path/"qa-residual"; (root/"cases").mkdir(parents=True)
    monkeypatch.setenv("FOOTBALL_RESIDUAL_DIAGNOSTICS_DIR", str(tmp_path))
    aid, cid = str(uuid.uuid4()), "b"*20
    manifest = {"run_id": "qa-residual", "analysis_id": aid, "revision": 1, "status": "completed"}
    (root/"manifest.json").write_text(json.dumps(manifest))
    (root/"public_summary.json").write_text(json.dumps({"run_id": "qa-residual", "data_revision": "test1", "baseline": "K_gs,b"}))
    case = manifest | {"case_id": cid, "protocol_id": "qa", "source": "synthetic_qa", "match_id": "qa", "player_id": "D",
        "period": 1, "timestamp": 10., "start_time": 6., "end_time": 12., "possession_team": "Away", "possession_source": "event_rule",
        "frames": [], "opponents": [{"id": "A", "team": "Away"}], "quality": {}, "status": "ready", "opponent_id": "A",
        "candidate_count": 2, "candidate_type": "multiple", "stratum": "s", "pair_distance_m": 3.}
    (root/"cases"/(cid+".json")).write_text(json.dumps(case))
    for name, rows in (("sampling_manifest", [case]), ("strata", [{"stratum": "s", "population_size": 1, "sample_size": 1, "game_type_shortage": 0}])):
        with (root/(name+".csv")).open("w") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0])); writer.writeheader(); writer.writerows(rows)
    with TestClient(app) as client:
        yield client, root, aid, cid


def test_content_cache_and_exports(residual_client):
    """Result ETags depend on data, not request paths; sampling answers are not exports."""
    client, path, _, _ = residual_client
    base = "/api/football/evaluation/residual-diagnostics"
    response = client.get(base)
    assert response.status_code == 200
    assert client.get(base, headers={"If-None-Match": response.headers["etag"]}).status_code == 304
    (path/"public_summary.json").write_text('{"data_revision":"test2"}')
    assert client.get(base, headers={"If-None-Match": response.headers["etag"]}).status_code == 200
    assert client.get(base+"?run_id=absent").status_code == 404
    assert client.get(base+"?run_id=../qa-residual").status_code == 404
    assert client.get(base+"/qa-residual/files/sampling_manifest.csv").status_code == 404
    assert client.get(base+"/qa-residual/files/review_pool.csv").status_code == 404


def test_blind_first_choice_and_no_other_reviewer_answers(residual_client):
    """No algorithm choice, candidate type or private opinion leaks into the first view."""
    client, _, _, cid = residual_client
    base = "/api/football/evaluation/residual-diagnostics/qa-residual"
    response = client.get(base+f"/cases/{cid}")
    assert response.status_code == 200 and response.headers["cache-control"] == "private, no-store"
    data = response.json()
    assert data["blinded"]
    assert not {"opponent_id", "candidate_count", "candidate_type", "stratum"}.intersection(data)
    assert client.get(base+f"/cases/{cid}?reveal=true").status_code == 403
    summary = client.get(base+"/reviews").json()
    assert summary["summary"]["statistics"] is None
    assert "opponent_id" not in summary["cases"][0]


def test_review_is_bound_validated_persisted_and_immutable(residual_client):
    """Persist one synthetic review, reopen it and preserve reviewer independence."""
    client, _, aid, cid = residual_client
    base = f"/api/football/evaluation/residual-diagnostics/qa-residual/cases/{cid}"
    body = {"analysis_id": aid, "revision": 1, "reviewer_id": "reviewer_1", "chosen_opponent_id": "A",
            "relation": "clear", "possession": "supported", "category": "none", "evidence_time": 10.,
            "notes": "Synthetic isolated API test", "overinterpretation": "uncertain"}
    assert client.post(base+"/reviews", json=body | {"revision": 2}).status_code == 409
    assert client.post(base+"/reviews", json=body | {"evidence_time": 12.}).status_code == 422
    assert client.post(base+"/reviews", json=body | {"chosen_opponent_id": "missing"}).status_code == 422
    assert client.post(base+"/reviews", json=body | {"chosen_opponent_id": None}).status_code == 422
    assert client.post(base+"/reviews", json=body | {"category": "made_up"}).status_code == 422
    assert client.post(base+"/reviews", json=body).status_code == 201
    assert client.post(base+"/reviews", json=body).status_code == 409
    assert client.get(base+"?reveal=true").json()["algorithm"]["opponent_id"] == "A"
    assert client.get(base+"?reviewer_id=reviewer_2&reveal=true").status_code == 403
    summary = client.get("/api/football/evaluation/residual-diagnostics/qa-residual/reviews").json()
    assert summary["summary"]["submitted_reviews"] == 1 and summary["summary"]["statistics"] is None


def test_page_reuses_existing_research_workspace(residual_client):
    """The old temporal and target tools stay available alongside the small new section."""
    client, _, _, _ = residual_client
    response = client.get("/research/strong-kinematic-null")
    assert response.status_code == 200
    assert all(id in response.text for id in ("rd-canvas", "tr-results", "diag-case-canvas", "target-case-select"))


@pytest.mark.parametrize("cloud_status,expected", [(409, 409), (500, 503)])
def test_cloud_write_error_is_not_reported_as_saved(residual_client, monkeypatch, cloud_status, expected):
    """Concurrent durable-store conflicts and network failures have actionable outcomes."""
    from requests import HTTPError, Response
    client, _, aid, cid = residual_client
    response = Response(); response.status_code = cloud_status

    def fail(*args, **kwargs):
        """Simulate a competing review or an unavailable gateway."""
        raise HTTPError(response=response)

    monkeypatch.setattr(client.app.state.analysis_service.repository, "create_feedback", fail)
    body = {"analysis_id": aid, "revision": 1, "reviewer_id": "reviewer_1", "chosen_opponent_id": "A",
            "relation": "clear", "possession": "supported", "category": "none", "evidence_time": 10.,
            "notes": "Synthetic isolated API test", "overinterpretation": "uncertain"}
    result = client.post(f"/api/football/evaluation/residual-diagnostics/qa-residual/cases/{cid}/reviews", json=body)
    assert result.status_code == expected and result.json().get("status") != "saved"


def test_outdated_gateway_disables_new_blind_reviews(residual_client, monkeypatch):
    """A successful old health response does not prove 120-record and immutable support."""
    from types import SimpleNamespace
    from backend.app.api.residual_diagnostics import review_storage
    client, _, _, _ = residual_client
    cloud = SimpleNamespace(health=lambda: {"status": "ok"})
    monkeypatch.setattr(client.app.state.analysis_service.repository, "cloud", cloud)
    request = SimpleNamespace(app=client.app)
    assert review_storage(request)["enabled"] is False
    cloud.health = lambda: {"capabilities": {"feedback_read_limit": 1000, "immutable_offball_reviews": True}}
    assert review_storage(request)["enabled"] is True


@pytest.fixture
def srs_client(residual_client):
    """Reuse the isolated run with one preassigned primary, never published identities."""
    from football_analytics.review_srs import DESIGN, precision_budget
    client, root, aid, cid = residual_client
    manifest = json.loads((root/"manifest.json").read_text())
    manifest.update(review_design=DESIGN, pool_size=1)
    (root/"manifest.json").write_text(json.dumps(manifest))
    value = json.loads((root/"public_summary.json").read_text())
    (root/"public_summary.json").write_text(json.dumps(value | {"kind": "cover_ratio"}))
    path = root/"cases"/(cid+".json")
    case = json.loads(path.read_text()) | {"primary_reviewer": "reviewer_2", "double_review": False}
    path.write_text(json.dumps(case))
    with (root/"sampling_manifest.csv").open("w") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(case)); writer.writeheader(); writer.writerow(case)
    (root/"precision_budget.json").write_text(json.dumps(precision_budget(1, 1)))
    return client, root, aid, cid


def test_srs_assignment_is_enforced_and_primary_reviews_start_pending(srs_client):
    """Unassigned reviewers cannot view or substitute a primary judgment."""
    client, _, aid, cid = srs_client
    base = "/api/football/evaluation/residual-diagnostics/qa-residual"
    assert client.get(base+f"/cases/{cid}").status_code == 403
    assert client.get(base+f"/cases/{cid}?reviewer_id=reviewer_2").json()["blinded"]
    summary = client.get(base+"/reviews").json()
    assert summary["cases"] == [] and summary["summary"]["submitted_reviews"] == 0
    assert summary["summary"]["statistics"] is None
    body = {"analysis_id": aid, "revision": 1, "reviewer_id": "reviewer_1", "chosen_opponent_id": "A",
            "relation": "clear", "possession": "supported", "category": "none", "evidence_time": 10.,
            "notes": "Synthetic assignment check only", "overinterpretation": "uncertain"}
    assert client.post(base+f"/cases/{cid}/reviews", json=body).status_code == 403
    body["reviewer_id"] = "reviewer_2"
    assert client.post(base+f"/cases/{cid}/reviews", json=body).status_code == 201
    assert client.post(base+f"/cases/{cid}/reviews", json=body).status_code == 409
    result = client.get(base+"/reviews?reviewer_id=reviewer_2").json()
    assert result["summary"]["primary_submitted"] == 1
    assert result["summary"]["statistics"]["support"] == 1
    assert result["summary"]["scientific_gate_changed"] is False
    assert "primary_reviewer" not in result["cases"][0]


def test_srs_requires_complete_gateway_read_capacity(srs_client, monkeypatch):
    """Legacy 120-record capability is insufficient for the new frozen design."""
    from types import SimpleNamespace
    from backend.app.api.residual_diagnostics import review_storage
    client, _, _, _ = srs_client
    cloud = SimpleNamespace(health=lambda: {"capabilities": {"feedback_read_limit": 120, "immutable_offball_reviews": True}})
    monkeypatch.setattr(client.app.state.analysis_service.repository, "cloud", cloud)
    request = SimpleNamespace(app=client.app)
    assert review_storage(request)["enabled"]
    assert not review_storage(request, 1000)["enabled"]
    cloud.health = lambda: {"capabilities": {"feedback_read_limit": 1000, "immutable_offball_reviews": True}}
    assert review_storage(request, 1000)["enabled"]


def test_completed_run_index_keeps_legacy_runs_and_hides_partial_runs(srs_client):
    """The version picker never exposes an unfinished evaluation."""
    client, root, _, _ = srs_client
    pending = root.parent/"unfinished"; pending.mkdir()
    (pending/"manifest.json").write_text('{"status":"running"}')
    (pending/"public_summary.json").write_text('{"run_id":"unfinished"}')
    response = client.get("/api/football/evaluation/residual-diagnostics/runs")
    assert response.status_code == 200
    assert response.json()["runs"] == [{"run_id": "qa-residual", "kind": "cover_ratio"}]
