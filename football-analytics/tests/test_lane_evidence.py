"""Observed pass comparisons preserve causal geometry, failures and private review binding."""
from copy import deepcopy
from dataclasses import replace
import hashlib
import json
from pathlib import Path

import pytest

from football_analytics import lane_evidence as lane
from football_analytics.passing_structure import diagnostic_frame
from test_passing_structure import synthetic_case, pressing_client


def case_with_event() -> dict:
    """Make explicit synthetic provider evidence, not scientific observations."""
    c = synthetic_case(); c["label"]["label_status"] = "provisional"
    c["label"]["evidence"][0].update(type="PASS", subtype="", timestamp=10.2,
        team=c["team"], player_id=c["player_id"], receiver_id="Home-3", alignment_status="ok")
    return c


def test_pre_event_strict_and_native_time():
    r = lane.compare_case(case_with_event())["comparisons"][0]
    assert r["pre_action"]["timestamp"] == 10.16
    assert r["pre_action_lag_seconds"] == pytest.approx(.04)
    assert r["status"] == "comparable"
    assert r["outcome"] == "unknown"


def test_future_change_does_not_change_origin_or_pre_event():
    c = case_with_event(); before = lane.compare_case(c)
    changed = deepcopy(c)
    for f in changed["frames"]:
        if f["timestamp"] >= 10.2:
            f["players"] = []; f["ball"] = None
    after = lane.compare_case(changed)
    assert before["comparisons"][0]["origin"] == after["comparisons"][0]["origin"]
    assert before["comparisons"][0]["pre_action"] == after["comparisons"][0]["pre_action"]
    changed["label"]["receiver_id"] = "arbitrary"
    assert diagnostic_frame(c, 5) == diagnostic_frame(changed, 5)


def test_missing_and_conflicting_labels_not_silently_removed():
    c = case_with_event(); c["label"].update(action="unknown", label_status="ambiguous", reasons=["simultaneous_action_conflict"])
    value = lane.compare_case(c)
    assert value["original_label"]["action"] == "unknown" and len(value["comparisons"]) == 1
    c["label"]["evidence"][0]["receiver_id"] = None
    assert lane.compare_case(c)["comparisons"][0]["status"] == "unknown_receiver"
    c["label"]["evidence"] = []
    assert lane.compare_case(c)["comparisons"][0]["status"] == "no_pass_in_frozen_evidence"


def test_failures_and_duplicate_events_retained_deterministically():
    c = case_with_event(); c["label"]["evidence"][0].update(type="BALL LOST", possible_failed_pass=True)
    c["label"]["evidence"].append(deepcopy(c["label"]["evidence"][0]))
    value = lane.compare_case(c)
    assert len(value["comparisons"]) == 1
    assert value["comparisons"][0]["possible_failed_pass"]
    assert value == lane.compare_case(c)


def test_gap_and_alignment_do_not_borrow_valid_frames():
    c = case_with_event(); c["frames"] = [f for f in c["frames"] if not 10.08 < f["timestamp"] < 10.2]
    r = lane.compare_case(c)["comparisons"][0]
    assert r["status"] == "pre_action_gap" and r["pre_action"]["lane"] is None
    c = case_with_event(); c["label"]["evidence"][0]["alignment_status"] = "unknown"
    assert lane.compare_case(c)["comparisons"][0]["status"] == "event_alignment_unconfirmed"


def test_bad_clock_aborts_and_orientation_matches_display():
    c = case_with_event(); c["frames"][4]["timestamp"] = c["frames"][3]["timestamp"]
    with pytest.raises(ValueError): lane.compare_case(c)
    c = case_with_event(); c["own_goal_x"] = 105
    assert lane.compare_case(c)["comparisons"][0]["event_start"] == [65,58]


def test_api_reveal_binding_and_private_review(pressing_client, monkeypatch, tmp_path):
    from backend.app.main import app
    from backend.app.database import create_database
    from backend.app.repositories.analyses import AnalysisRepository
    client, c, folder = pressing_client
    c = case_with_event(); (folder/"cases"/f"{c['case_id']}.json").write_text(json.dumps(c))
    _, factory = create_database(f"sqlite:///{tmp_path/'isolated-reviews.db'}")
    repository = AnalysisRepository(factory)
    monkeypatch.setattr(app.state.analysis_service, "repository", repository)
    base = f"/api/football/research/pressing-lab/{c['run_id']}/cases/{c['case_id']}"
    api = f"/api/football/research/passing-network/{c['run_id']}/cases/{c['case_id']}"
    p = client.get(base+"/origin").json()
    receipt = client.post(base+"/lock", json={"packet_sha256":p["packet_sha256"]}).json()["judgment_id"]
    query = "?judgment_id="+receipt
    assert client.get(api+"/comparison"+query).status_code == 409
    client.get(base+"/outcome"+query)
    response = client.get(api+"/comparison"+query); v = response.json()
    assert response.status_code == 200 and client.get(api+"/comparison"+query,headers={"If-None-Match":response.headers["etag"]}).status_code == 304
    body = {"judgment_id":receipt,"comparison_sha256":v["comparison_sha256"],"comparison_id":v["comparisons"][0]["comparison_id"],
            "reviewer_id":"synthetic_qa", "alignment_clear":"yes","proximity_useful":"uncertain","counterexample":"no",
            "evidence_time":10.16,"notes":"Synthetic QA only, not expert evidence."}
    assert client.get(api+"/reviews"+query+"&reviewer_id=synthetic_qa").json()["status"] == "pending"
    assert client.post(api+"/reviews",json=body|{"comparison_sha256":"f"*64}).status_code == 409
    assert client.post(api+"/reviews",json=body|{"evidence_time":999}).status_code == 422
    assert client.post(api+"/reviews",json=body).status_code == 201
    assert client.post(api+"/reviews",json=body).status_code == 409
    own = client.get(api+"/reviews"+query+"&reviewer_id=synthetic_qa").json()["own_reviews"]
    assert len(own) == 1 and own[0]["revision"] == 1 and own[0]["case_id"] == c["case_id"]
    assert client.get(api+"/reviews"+query+"&reviewer_id=someone_else").json()["status"] == "pending"
    monkeypatch.setattr(app.state,"settings",replace(app.state.settings,serverless=True))
    assert client.post(api+"/reviews",json=body).status_code == 403
    assert client.get(api+"/reviews"+query+"&reviewer_id=synthetic_qa").status_code == 403


def test_real_batch_is_complete_and_immutable():
    root = Path(__file__).resolve().parents[1]
    batch = root/"outputs/structure_diagnostics"/lane.RUN
    manifest = json.loads((batch/"manifest.json").read_text())
    for name,digest in manifest["files"].items():
        assert hashlib.sha256((batch/name).read_bytes()).hexdigest() == digest
    summary = json.loads((batch/"summary.json").read_text())
    assert summary["case_count"] == 24 and summary["pass_evidence_count"] == 17
    assert sum(summary["status_counts"].values()) == summary["row_count"]
    assert summary["legacy_100_status"] == "unverified" and summary["prediction_accuracy"] is None
    assert all(r["review_status"] == "pending" for c in summary["cases"] for r in c["comparisons"])
    frozen = json.loads((batch/"freeze.json").read_text())
    for name,digest in frozen["code_and_protocol"].items():
        assert hashlib.sha256((root/name).read_bytes()).hexdigest() == digest
