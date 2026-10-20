"""Exact graph identities, causal boundaries and receipt-gated integration."""
from copy import deepcopy
from dataclasses import replace
import json
import math
from pathlib import Path

import networkx as nx
import pytest
from fastapi.testclient import TestClient

from football_analytics import passing_structure as graph


def synthetic_case() -> dict:
    """Keep test observations self-contained, independent of unpublished local fixtures."""
    people = [{"id": "Home-1", "team": "Home", "x": 40., "y": 10.},
              {"id": "Home-2", "team": "Home", "x": 60., "y": 10.},
              {"id": "Home-3", "team": "Home", "x": 44., "y": 23.},
              {"id": "Away-1", "team": "Away", "x": 43., "y": 11.},
              {"id": "Away-2", "team": "Away", "x": 75., "y": 50.}]
    frames = [{"timestamp": round(9.8+i*.04, 4), "frame": i, "players": deepcopy(people), "ball": [40., 10.]}
              for i in range(16)]
    return {"run_id": "qa-pressing", "case_id": "a"*20, "analysis_id": "pressing-synthetic",
            "revision": 1, "match_id": "synthetic", "period": 1, "timestamp": 10., "start_time": 9.8,
            "end_time": 10.4, "player_id": "Home-1", "defender_id": "Away-1", "team": "Home", "side": "left",
            "direction_source": "synthetic_metadata", "protocol_sha256": "b"*64, "own_goal_x": 0.,
            "frames": frames, "quality": {"native_fps": 25}, "label": {"action": "pass", "action_source": "original_event",
                "action_time": 10.2, "receiver_id": "Home-3", "event_id": "test", "reasons": [],
                "evidence": [{"event_id": "test", "start": [40., 10.], "end": [44., 23.]}]}}


@pytest.fixture
def pressing_client(tmp_path, monkeypatch):
    """Bind a synthetic case to isolated persistence; never write a real human review."""
    from backend.app.main import app
    from backend.app.api.pressing_lab import PROTOCOL
    case = synthetic_case()
    root = tmp_path/"casesource"/case["run_id"]
    (root/"cases").mkdir(parents=True)
    (root/"cases"/f"{case['case_id']}.json").write_text(json.dumps(case))
    (root/"manifest.json").write_text(json.dumps({"status": "completed"}))
    (root/"summary.json").write_text(json.dumps({"run_id": case["run_id"], "analysis_id": case["analysis_id"],
                                               "revision": 1, "cases": [case], "status": "completed"}))
    project = tmp_path/"project"
    protocol = project/PROTOCOL
    protocol.parent.mkdir(parents=True)
    protocol.write_text("Synthetic test protocol; not scientific evidence.")
    monkeypatch.setenv("FOOTBALL_WIDE_PRESSURE_DIR", str(root.parent))
    monkeypatch.setattr(app.state, "settings", replace(app.state.settings, project_root=project,
                                                    var_dir=tmp_path/"runtime", serverless=False))
    with TestClient(app) as client:
        yield client, case, root


def team(points: list[tuple]) -> list[dict]:
    """Create explicitly synthetic team geometry."""
    return [{"id": str(i), "team": "A", "x": x, "y": y} for i, (x, y) in enumerate(points)]


def test_exact_connectivity_threshold_and_permutation():
    """The bottleneck MST radius connects, while any slightly smaller radius disconnects."""
    players = team([(2, 1), (5, 1), (9, 4), (25, 3)])
    result = graph.team_structure(players)
    assert result == graph.team_structure(list(reversed(players)))
    for radius, expected in [(result["radius_m"], 1), (result["radius_m"]-1e-7, 2)]:
        assert len(graph.team_structure(players, radius)["components"]) == expected
    assert len(result["mst"]) == len(players)-1


def test_tied_longest_edges_and_degenerate_points():
    """All tied bottlenecks remain explicit; isolated/missing inputs are not zero-radius teams."""
    r = graph.team_structure(team([(1, 1), (2, 1), (3, 1)]))
    assert all(e["bottleneck"] for e in r["mst"])
    assert graph.team_structure([])["radius_m"] is None
    assert graph.team_structure(team([(1, 1)]))["status"] == "insufficient_players"
    assert graph.team_structure(team([(1, 1), (1, 1)]))["radius_m"] == 0


def test_rotation_invariance_and_missing_node_not_a_bound():
    """Distances survive a half-turn; deleting a node may increase or decrease the threshold."""
    people = team([(0, 0), (10, 0), (20, 0), (50, 0)])
    r = graph.team_structure(people)["radius_m"]
    turned = [p | {"x": 105-p["x"], "y": 68-p["y"]} for p in people]
    assert graph.team_structure(turned)["radius_m"] == r
    assert graph.team_structure(people[:-1])["radius_m"] < r
    assert graph.team_structure([people[0], people[1], people[3]])["radius_m"] > r


def test_segment_endpoints_and_units():
    """Continuous projection includes endpoints, unlike the immutable legacy definition."""
    assert graph.segment_distance([0, 0], [10, 0], [5, 2]) == (2, 2)
    assert graph.segment_distance([0, 0], [10, 0], [-3, 4]) == (5, None)
    assert graph.segment_distance([0, 0], [0, 0], [1, 2]) == (None, None)


def test_future_invariance_and_long_outlets_retained():
    """Changing future labels/positions cannot alter current structure;20m does not trim lanes."""
    case = synthetic_case()
    for f in case["frames"]:
        f["players"].append({"id": "Home-long", "team": "Home", "x": 90., "y": 30.})
    original = graph.diagnostic_frame(case, 5)
    changed = deepcopy(case); changed["label"] = {"receiver_id": "invented"}
    for f in changed["frames"][6:]:
        f["players"] = []; f["ball"] = None
    assert graph.diagnostic_frame(changed, 5) == original
    assert any(l["receiver_id"] == "Home-long" and l["length_m"] > 20 for l in original["lanes"])
    assert original["quality"]["observed_subgraph_only"]
    assert original["history_status"] == "insufficient_history"


def test_missing_identity_time_control_and_ball_failures():
    """Invalid frames remain rows, with no guessed player, ball or receiver."""
    case = synthetic_case(); case["frames"][5]["players"].append(case["frames"][5]["players"][0])
    assert graph.diagnostic_frame(case, 5)["status"] == "invalid_identity"
    case = synthetic_case();case["frames"][5]["timestamp"] = case["frames"][4]["timestamp"]
    assert graph.diagnostic_frame(case, 5)["status"] == "time_gap"
    case = synthetic_case();case["frames"][5]["ball"] = None
    r = graph.diagnostic_frame(case, 5)
    assert r["local_reason"] == "missing_ball" and r["lanes"] == [] and r["structure"]
    case = synthetic_case();case["frames"][5]["players"][0]["x"] = float("nan")
    r = graph.diagnostic_frame(case, 5)
    assert r["local_reason"] == "incomplete_positions"


def test_history_changes_and_breaks():
    """One-second differences require uninterrupted eligibility, not just valid endpoints."""
    case = synthetic_case(); frame = deepcopy(case["frames"][0])
    case["frames"] = [deepcopy(frame) | {"timestamp": 9+i*.04} for i in range(31)]
    for i, f in enumerate(case["frames"]):
        f["players"][3]["y"] += i*.01
    r = graph.diagnostic_frame(case, 30)
    assert r["history_status"] == "ok" and r["history_seconds"] == pytest.approx(1)
    assert r["lanes"][0]["presser_change_m"] == pytest.approx(.25)
    case["frames"][20]["ball"] = None
    assert graph.diagnostic_frame(case, 30)["history_status"] == "interrupted_or_ambiguous"


def test_chunk_has_every_frame_and_no_mutation():
    """Chunks preserve original cases, null states and clocks exactly."""
    case = synthetic_case();case["frames"][3]["ball"] = None;before = deepcopy(case)
    rows = [r for i in range(0, len(case["frames"]), 5) for r in graph.structure_chunk(case, i, 5)["frames"]]
    assert len(rows) == len(case["frames"])
    assert rows == [graph.diagnostic_frame(case, i) for i in range(len(case["frames"]))]
    assert case == before
    with pytest.raises(ValueError): graph.structure_chunk(case, 0, 26)


def test_structure_api_gate_and_etag(pressing_client):
    """Separate origin/current-frame contracts retain lock/reveal and content-version caching."""
    client, case, _ = pressing_client
    base = f"/api/football/research/pressing-lab/{case['run_id']}/cases/{case['case_id']}"
    origin = client.get(base+"/structure-origin")
    assert origin.status_code == 200, origin.text
    assert origin.json()["frame"]["timestamp"] <= case["timestamp"]
    assert "label" not in origin.json()["frame"]
    p = client.get(base+"/origin").json()
    lock = client.post(base+"/lock", json={"packet_sha256": p["packet_sha256"]}).json()
    query = "?judgment_id="+lock["judgment_id"]
    assert client.get(base+"/structure"+query).status_code == 409
    client.get(base+"/outcome"+query)
    r = client.get(base+"/structure"+query+"&start=0&limit=5")
    assert len(r.json()["frames"]) == 5
    assert client.get(base+"/structure"+query+"&start=0&limit=5", headers={"If-None-Match": r.headers["etag"]}).status_code == 304
    assert client.get(base+"/structure"+query+"&start=5&limit=5").headers["etag"] != r.headers["etag"]
    assert client.get(base+"/structure"+query+"&start=999").status_code == 422
    assert client.get(base.replace(case["case_id"], "f"*20)+"/structure-origin").status_code == 404


def test_real_batch_preserves_all_cases_and_failures():
    """Validate frozen real-data denominators when the additive batch is available."""
    root = Path(__file__).resolve().parents[1]/"outputs/structure_diagnostics/20261021-passing-structure-v1"
    if not (root/"manifest.json").exists():
        pytest.skip("Additive real-data batch not available in this checkout")
    import csv
    summary = json.loads((root/"summary.json").read_text())
    rows = list(csv.DictReader((root/"frame_metrics.csv").open()))
    assert summary["case_count"] == 24 and summary["match_count"] == 3
    assert len(rows) == summary["frame_count"] == sum(c["native_frames"] for c in summary["cases"])
    assert any(r["local_status"] != "ok" for r in rows)
    assert summary["legacy_audit_status"] == "unverified"
