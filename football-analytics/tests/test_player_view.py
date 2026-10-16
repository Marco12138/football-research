"""Player-view evidence, timestamp, provenance and staged API regression tests."""
from copy import deepcopy
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import subprocess
import os

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from football_analytics import player_view as pv
from backend.app.api import player_view as api
from backend.app.settings import Settings

ROOT = Path(__file__).resolve().parents[1]


def synthetic() -> dict:
    """Supply a clearly synthetic native sequence with a separate future result."""
    people = [{"id": "a", "team": "home", "x": 20., "y": 10.}, {"id": "b", "team": "home", "x": 30., "y": 10.},
              {"id": "c", "team": "away", "x": 25., "y": 11.}, {"id": "d", "team": "away", "x": 60., "y": 40.}]
    for p in people:
        p["position_source"] = "provider_detected"
    frames = [{"frame_id": i, "period": 1, "timestamp": round(10+i*.04, 6), "players": deepcopy(people),
               "ball": {"x": 20., "y": 10., "z": .1, "position_source": "provider_detected"}, "possession": {"player_id": "a", "source": "synthetic"}} for i in range(60)]
    return {"case_id": "synthetic", "run_id": api.RUN, "revision": 1, "source": "synthetic", "match_id": "qa", "period": 1,
            "t0": 11.2, "pitch": {"length": 105, "width": 68}, "teams": [{"id": "home", "attack_sign": 1}, {"id": "away", "attack_sign": -1}],
            "carrier_id": "a", "nominal_interval_s": .04, "direction_source": "synthetic", "selection_note": "QA only",
            "roster": {p["id"]: {"name": p["id"], "team": p["team"]} for p in people}, "frames": frames, "outcome": {"action": "pass", "action_time": 11.4}}


def test_future_invariant_and_snapshot_independent():
    case = synthetic(); before = pv.origin_packet(case); j = pv.judgment(case, "a")
    changed = deepcopy(case); changed["outcome"] = {"target": "invented"}; changed["roster"]["z"] = {"future": True}
    for f in changed["frames"]:
        if f["timestamp"] > changed["t0"]:
            f["players"] = []; f["ball"] = None
    assert pv.origin_packet(changed) == before
    assert pv.judgment(changed, "a") == j
    assert not {"outcome", "quality", "targeted", "end_time"} & before.keys()
    assert "z" not in before["roster"]


@pytest.mark.parametrize("point,expected", [({"x": 5, "y": 2}, 2), ({"x": -3, "y": 4}, 5), ({"x": 13, "y": 4}, 5)])
def test_segment_includes_endpoints(point, expected):
    assert pv.segment_distance(point, {"x": 0, "y": 0}, {"x": 10, "y": 0}) == expected


def test_causal_velocity_native_units_and_provenance():
    case = synthetic()
    for f in case["frames"]:
        f["players"][0]["x"] += 2*(f["timestamp"]-10)
    assert pv.historical_velocity(case, 30, "a") == pytest.approx([2, 0])
    case["frames"][28]["players"][0]["position_source"] = "provider_reconstructed"
    assert pv.historical_velocity(case, 30, "a") is None
    case["frames"][28]["players"] = []
    assert pv.historical_velocity(case, 30, "a") is None


@pytest.mark.parametrize("change", ["duplicate", "reverse", "period", "identity"])
def test_rejects_ambiguous_time_and_identity(change):
    case = synthetic()
    if change == "duplicate": case["frames"][1]["timestamp"] = 10
    if change == "reverse": case["frames"].reverse()
    if change == "period": case["frames"][1]["period"] = 2
    if change == "identity": case["frames"][1]["players"].append(deepcopy(case["frames"][1]["players"][0]))
    with pytest.raises(ValueError): pv.validate_case(case)


def test_ball_jump_height_conflict_and_missing_are_explicit():
    case = synthetic(); assert pv.possession(case, 30)["status"] == "provider_supported"
    case["frames"][30]["ball"]["x"] += 15
    assert pv.possession(case, 30)["carrier_id"] is None
    case = synthetic(); case["frames"][30]["ball"]["z"] = 3
    assert pv.possession(case, 30)["status"] == "airborne"
    case = synthetic(); case["frames"][30]["possession"]["player_id"] = "b"
    assert pv.possession(case, 30)["status"] == "conflict"
    case["frames"][30]["ball"] = None
    assert pv.possession(case, 30)["status"] == "unknown"


def test_all_observers_same_time_unique_options_and_camera_independence():
    case = synthetic(); results = [pv.judgment(case, p) for p in "abcd"]
    assert {r["geometry"]["timestamp"] for r in results} == {11.2}
    assert [r["geometry"]["observer_role"] for r in results] == ["carrier", "support", "defender", "defender"]
    assert len({r["geometry"]["lanes"][0]["receiver_id"] for r in results}) == 1
    case["camera_yaw"] = 900; case["display_interpolation"] = True
    assert pv.judgment(case, "a") == results[0]


@pytest.fixture
def client(tmp_path):
    """A separate temporary store prevents QA opinions entering real review records."""
    case = synthetic(); folder = tmp_path/"outputs/player_view"/api.RUN; (folder/"cases").mkdir(parents=True)
    path = folder/"cases/synthetic.json"; path.write_text(json.dumps(case))
    (folder/"catalog.json").write_text(json.dumps({"run_id": api.RUN, "cases": [{"case_id": "synthetic"}]}))
    (folder/"quality.json").write_text(json.dumps([{"case_id": "synthetic"}]))
    (folder/"manifest.json").write_text(json.dumps({"files": {"cases/synthetic.json": hashlib.sha256(path.read_bytes()).hexdigest()},
                 "analysis_code_sha256": hashlib.sha256(Path(pv.__file__).read_bytes()).hexdigest()}))
    app = FastAPI(); app.state.settings = replace(Settings.from_environment(), project_root=tmp_path, var_dir=tmp_path/"private", serverless=False)
    app.include_router(api.router)
    with TestClient(app) as c: yield c


def test_local_stage_binding_and_immutable_opinion(client):
    base = "/api/football/research/player-view/synthetic"
    origin = client.get(base+"/origin").json()
    assert max(f["timestamp"] for f in origin["packet"]["frames"]) == 11.2
    assert client.get(base+"/rules?observer_id=a&token=wrong").status_code == 422
    record = client.post(base+"/lock", json={"input_sha256": origin["input_sha256"], "observer_id": "a", "reviewer_id": "qa_synthetic", "choice": "pass", "reason": "Synthetic test only"}).json()
    query = {"token": record["token"], "observer_id": "a"}
    assert client.get(base+"/reveal", params=query|{"receipt": "bad"}).status_code == 409
    assert client.get(base+"/rules", params=query|{"observer_id": "b"}).status_code == 409
    rules = client.get(base+"/rules", params=query).json(); query["receipt"] = rules["rules_receipt"]
    assert client.get(base+"/reveal", params=query).json()["frame_count"] == 60
    chunks = [client.get(base+"/frames", params=query|{"start": start, "limit": 25}) for start in (0,25,50)]
    assert sum(len(c.json()["frames"]) for c in chunks) == 60
    assert client.get(base+"/frames", params=query|{"start":0,"limit":25}, headers={"If-None-Match":chunks[0].headers["etag"]}).status_code == 304
    files = list((client.app.state.settings.var_dir/"player_view"/api.RUN).glob("*.json"))
    assert len(files) == 2
    saved = json.loads(next(p for p in files if not p.name.endswith("rules.json")).read_text())
    assert saved["reviewer_id"] == "qa_synthetic" and saved["revision"] == 1 and saved["case_id"] == "synthetic"


def test_public_never_accepts_private_opinions(client):
    client.app.state.settings = replace(client.app.state.settings, serverless=True)
    base = "/api/football/research/player-view/synthetic"
    origin = client.get(base+"/origin").json()
    payload = {"input_sha256":origin["input_sha256"],"observer_id":"a"}
    assert client.post(base+"/lock",json=payload|{"reason":"private"}).status_code == 403
    locked = client.post(base+"/lock",json=payload).json()
    rules = client.get(base+"/rules",params={"observer_id":"a","token":locked["token"]})
    assert rules.status_code == 200
    assert not (client.app.state.settings.var_dir/"player_view").exists()


def test_missing_action_time_does_not_invent_action_keyframe(client):
    folder = client.app.state.settings.project_root/"outputs/player_view"/api.RUN
    path = folder/"cases/synthetic.json"; case = json.loads(path.read_text()); case["outcome"] = {"source": "unknown"}; path.write_text(json.dumps(case))
    manifest = json.loads((folder/"manifest.json").read_text()); manifest["files"]["cases/synthetic.json"] = hashlib.sha256(path.read_bytes()).hexdigest(); (folder/"manifest.json").write_text(json.dumps(manifest))
    client.app.state.settings = replace(client.app.state.settings, serverless=True)
    base = "/api/football/research/player-view/synthetic"
    origin = client.get(base+"/origin").json()
    record = client.post(base+"/lock", json={"input_sha256":origin["input_sha256"],"observer_id":"a"}).json()
    query = {"observer_id":"a","token":record["token"]}
    rules = client.get(base+"/rules",params=query).json()
    result = client.get(base+"/reveal",params=query|{"receipt":rules["rules_receipt"]}).json()
    assert not any("动作" in k["label"] for k in result["keyframes"])
    assert any(k["label"] == "最近接近（事后）" for k in result["keyframes"])


def test_all_32_release_cases_and_native_fields():
    folder = ROOT/"outputs/player_view"/api.RUN
    catalog = json.loads((folder/"catalog.json").read_text())
    assert len(catalog["cases"]) == 32
    observer_checks = 0
    for item in catalog["cases"]:
        case = json.loads((folder/"cases"/f"{item['case_id']}.json").read_text()); pv.validate_case(case)
        origin = pv.origin_packet(case)
        for p in origin["frames"][-1]["players"]:
            result = pv.judgment(case,p["id"])
            assert result["geometry"]["timestamp"] == case["t0"]
            observer_checks += 1
        if case["source"] == "SkillCorner":
            assert case["pitch"]["length"] == 104 and all("native_timestamp" in f for f in case["frames"])
            assert all("is_detected" in p for f in case["frames"] for p in f["players"])
        else:
            assert case["pitch"]["length"] == 105 and all(f["ball"] is None or f["ball"]["z"] is None for f in case["frames"])
    assert observer_checks >= 680


def test_display_helpers_are_not_analytical_inputs():
    node = os.getenv("NODE_BINARY")
    if not node: pytest.skip("NODE_BINARY required")
    subprocess.run([node, str(ROOT/"tests/player_view_core.mjs")], check=True, cwd=ROOT, capture_output=True, text=True)
