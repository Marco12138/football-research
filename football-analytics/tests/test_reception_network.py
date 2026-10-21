"""Local-network geometry and receipt gating; no human-review automation."""
from copy import deepcopy
import json
from pathlib import Path

import pytest

from football_analytics import reception_network as network
from test_passing_structure import pressing_client, synthetic_case, team


def test_chain_hops_bridges_and_disconnected_nodes():
    """Second-hop nodes may lie outside the root radius; disconnected nodes are not bridge losses."""
    r = network.radius_network(team([(0, 5), (10, 5), (20, 5), (30, 5), (100, 60)]), "0", "A", 15)
    assert r["direct_ids"] == ["1"] and r["second_ids"] == ["2"]
    assert r["outside_two_hops_count"] == 1 and r["unreachable_ids"] == ["4"]
    assert r["edges"][0]["cut_off_ids"] == ["1", "2", "3"]
    assert r["bridge_count"] == 2


def test_cycles_outside_view_do_not_create_false_bridges():
    """A six-cycle is cropped to a path in two hops, but no full-graph edge is a bridge."""
    import math
    points = [(30+14*math.cos(i*math.pi/3), 30+14*math.sin(i*math.pi/3)) for i in range(6)]
    r = network.radius_network(team(points), "0", "A", 15)
    assert len(r["nodes"]) == 5 and len(r["edges"]) == 4
    assert r["bridge_count"] == 0


def test_radius_changes_are_not_defensive_blocks():
    """Adding a teammate chord removes bridges; a defender on a lane never removes edges."""
    people = team([(5, 5), (15, 5), (24, 5)])
    r15 = network.radius_network(people, "0", "A", 15)
    r20 = network.radius_network(people, "0", "A", 20)
    assert r15["bridge_count"] == 2 and r20["bridge_count"] == 0
    defended = people + [{"id": "opponent", "team": "B", "x": 10., "y": 5.}]
    r = network.radius_network(defended, "0", "A", 15)
    assert [e["id"] for e in r["edges"]] == [e["id"] for e in r15["edges"]]
    assert r["edges"][0]["nearest_opponent"]["distance_m"] == 0
    assert r == network.radius_network(list(reversed(defended)), "0", "A", 15)


def test_endpoint_distance_not_interior_interception():
    """A nearby defender behind the ball has an endpoint reading, not an interior projection."""
    r = network.proximity([0, 0], [10, 0], [{"id": "d", "x": -3, "y": 4}])
    assert r["distance_m"] == 5 and r["region"] == "start_endpoint" and r["raw_projection"] == -.3
    assert network.proximity([0, 0], [0, 0], []) is None


def test_causality_missing_ball_and_no_mutation():
    """Changes after the frame and outcome labels cannot alter topology or readings."""
    case = synthetic_case(); before = deepcopy(case)
    expected = network.reception_frame(case, 5)
    changed = deepcopy(case);changed["label"] = {"receiver_id": "invented"}
    for f in changed["frames"][6:]:
        f["players"] = [];f["ball"] = None
    assert network.reception_frame(changed, 5) == expected and case == before
    case["frames"][5]["ball"] = None
    r = network.reception_frame(case, 5)
    assert r["networks"]["15"]["nodes"] and r["ball_lanes"] == []
    assert r["local_status"] == "unavailable" and r["quality"]["observed_subgraph_only"]


@pytest.mark.parametrize("kind", ["identity", "time", "root"])
def test_failed_frames_retained(kind):
    """No clock repair, silent player replacement or dropping failures from chunks."""
    c = synthetic_case()
    if kind == "identity": c["frames"][5]["players"].append(c["frames"][5]["players"][0])
    if kind == "time": c["frames"][5]["timestamp"] = c["frames"][4]["timestamp"]
    if kind == "root": c["frames"][5]["players"][0]["x"] = float("nan")
    rows = network.reception_chunk(c, 0)["frames"]
    assert len(rows) == len(c["frames"])
    assert rows[5]["status"] == {"identity": "invalid_identity", "time": "time_gap", "root": "missing_root"}[kind]


def test_invalid_radius_and_range():
    """Only the two declared thresholds and bounded chunks are accepted."""
    with pytest.raises(ValueError): network.radius_network([], "0", "A", 16)
    with pytest.raises(ValueError): network.reception_chunk(synthetic_case(), 99)
    with pytest.raises(ValueError): network.reception_chunk(synthetic_case(), 0, 26)


def test_receipt_gate_cache_and_local_review(pressing_client):
    """The new endpoint does not bypass reveal or store a human opinion."""
    client, c, _ = pressing_client
    base = f"/api/football/research/pressing-lab/{c['run_id']}/cases/{c['case_id']}"
    packet = client.get(base+"/origin").json()
    lock = client.post(base+"/lock", json={"packet_sha256": packet["packet_sha256"]}).json()
    query = "?judgment_id="+lock["judgment_id"]
    assert client.get(base+"/reception-network"+query).status_code == 409
    assert client.get(base+"/outcome"+query).status_code == 200
    r = client.get(base+"/reception-network"+query+"&limit=5")
    assert r.status_code == 200 and len(r.json()["frames"]) == 5
    assert set(r.json()["frames"][0]["networks"]) == {"15", "20"}
    assert client.get(base+"/reception-network"+query+"&limit=5", headers={"If-None-Match": r.headers["etag"]}).status_code == 304
    assert client.get(base+"/reception-network"+query+"&start=999").status_code == 422
    assert client.get(base+"/reception-network?judgment_id="+"f"*64).status_code == 409
    assert client.get(base+"/reviews"+query+"&reviewer_id=not_submitted").json()["status"] == "pending"
    from dataclasses import replace
    client.app.state.settings = replace(client.app.state.settings, serverless=True)
    assert client.get(base+"/reception-network"+query).status_code == 404
    assert client.get(base+"/reviews"+query+"&reviewer_id=not_submitted").status_code == 403


@pytest.mark.parametrize("endpoint", ["reception-network", "partition-network"])
def test_published_network_is_read_only(pressing_client, monkeypatch, endpoint):
    """Only hash-verified public cases unlock geometry, without creating any runtime record."""
    import hashlib
    from dataclasses import replace
    import shutil
    from football_analytics import pressing_dynamics
    from backend.app.api import wide_pressure
    from backend.app.api.pressing_lab import PUBLIC_RELEASE
    client, case, folder = pressing_client
    base = f"/api/football/research/pressing-lab/{case['run_id']}/cases/{case['case_id']}"
    packet = client.get(base+"/origin").json()
    digest = packet["packet_sha256"]
    record = {"packet": packet["packet"], "judgment_id": digest, "saved_at": "synthetic",
              "type": "machine_geometry_not_human_review",
              "source_sha256": hashlib.sha256((folder/"cases"/f"{case['case_id']}.json").read_bytes()).hexdigest()}
    public = client.app.state.settings.project_root/"outputs/pressing_lab"/PUBLIC_RELEASE
    (public/"judgments").mkdir(parents=True)
    raw = json.dumps(record).encode()
    (public/"judgments"/f"{case['case_id']}.json").write_bytes(raw)
    (public/"manifest.json").write_text(json.dumps({"status": "completed", "source_run": case["run_id"],
        "dynamic_code_sha256": hashlib.sha256(Path(pressing_dynamics.__file__).read_bytes()).hexdigest(),
        "files": {f"judgments/{case['case_id']}.json": hashlib.sha256(raw).hexdigest()}}))
    client.app.state.settings = replace(client.app.state.settings, serverless=True)
    destination = client.app.state.settings.project_root/"outputs/wide_pressure"/case["run_id"]
    shutil.copytree(folder, destination)
    folder = destination
    monkeypatch.setattr(wide_pressure, "PUBLIC_RUNS", (case["run_id"],))
    runtime = client.app.state.settings.var_dir
    before = sorted(str(p) for p in runtime.rglob("*"))
    lock = client.post(base+"/lock", json={"packet_sha256": digest}).json()
    assert lock["storage"] == "immutable_published_batch_not_visitor_submission"
    query = "?judgment_id="+digest
    result = client.get(base+"/"+endpoint+query)
    assert result.status_code == 200
    from football_analytics import partition_network
    calculate = network.reception_chunk if endpoint == "reception-network" else partition_network.partition_chunk
    assert result.json()["frames"] == json.loads(json.dumps(calculate(case, 0)["frames"]))
    assert client.get(base+"/"+endpoint+query, headers={"If-None-Match": result.headers["etag"]}).status_code == 304
    assert client.get(base+"/"+endpoint+"?judgment_id="+"f"*64).status_code == 409
    assert client.get(base+"/reviews"+query+"&reviewer_id=not_submitted").status_code == 403
    assert client.post(base+"/reviews", json={"judgment_id": digest, "reviewer_id": "synthetic_only",
        "rating": "insufficient", "notes": "Synthetic test, never a public opinion", "evidence_time": case["timestamp"]}).status_code == 403
    assert sorted(str(p) for p in runtime.rglob("*")) == before
    (folder/"cases"/f"{case['case_id']}.json").write_text(json.dumps(case | {"team": "changed"}))
    assert client.get(base+"/"+endpoint+query).status_code == 409


def test_real_second_case_origin():
    """Verify both radii and the retained endpoint reading on the user's actual second case."""
    path = Path(__file__).resolve().parents[1]/"outputs/wide_pressure/20260928-wide-pressure-v1a/cases/5ad41431ee0760790fb6.json"
    if not path.exists(): pytest.skip("Local Metrica case unavailable")
    c = json.loads(path.read_text());i = next(i for i, f in enumerate(c["frames"]) if f["timestamp"] == c["timestamp"])
    r = network.reception_frame(c, i);small, large = r["networks"]["15"], r["networks"]["20"]
    assert small["direct_ids"] == ["Away-Player18"]
    assert small["second_ids"] == ["Away-Player20", "Away-Player23", "Away-Player28"]
    assert large["direct_ids"] == ["Away-Player18", "Away-Player20", "Away-Player22"]
    selected = lambda g: next(e for e in g["edges"] if set((e["source"], e["target"])) == {"Away-Player19", "Away-Player18"})
    assert selected(small)["is_bridge"] and not selected(large)["is_bridge"]
    lane = next(l for l in r["ball_lanes"] if l["receiver_id"] == "Away-Player18")
    assert lane["clearance_m"] == pytest.approx(.7239495399542692)
    assert lane["nearest_opponent"]["region"] == "start_endpoint"
