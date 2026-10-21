"""Additive fixed-partition diagnostics; synthetic controls plus retained real observations."""
from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path

import networkx as nx
import pytest

from football_analytics import partition_network as pn
from test_passing_structure import pressing_client, synthetic_case, team


def make_graph(points, opponents=(), **kwargs):
    """Create synthetic positions and run an explicitly configured partition."""
    nodes = team(points) + [{"id": f"d{i}", "team": "B", "x": x, "y": y}
                            for i, (x, y) in enumerate(opponents)]
    return pn.partition_graph(nodes, "0", "A", list(points[0]), pn.PartitionConfig(**kwargs))


def test_partition_radius_is_not_edge_length_and_outer_nodes_remain():
    """All teammates remain even when outside the grouping circle or root component."""
    g = make_graph([(0, 0), (10, 0), (20, 0), (39, 0), (90, 0)])
    assert g["group_a_ids"] == ["0", "1"] and g["group_b_ids"] == ["2", "3", "4"]
    assert len(g["nodes"]) == 5
    assert g["variants"]["original"]["cut_size"] == 2
    shorter = make_graph([(0, 0), (10, 0), (20, 0), (39, 0), (90, 0)], edge_length_m=15.)
    assert shorter["group_b_ids"] == g["group_b_ids"]
    assert shorter["variants"]["original"]["cut_size"] == 1
    assert g["is_minimum_cut"] is False


def test_endpoint_pressure_never_excludes_but_interior_is_independently_checked():
    """A closer endpoint opponent cannot hide another defender inside the segment."""
    g = make_graph([(10, 10), (20, 10)], [(-.1+10, 10), (15, 11)])
    edge = g["edges"][0]
    assert edge["nearest_opponent"]["region"] == "start_endpoint"
    assert edge["nearest_interior"]["distance_m"] == 1.
    assert g["variants"]["0.5"]["excluded_ids"] == []
    assert g["variants"]["2"]["excluded_ids"] == ["0|1"]
    endpoint_only = make_graph([(10, 10), (20, 10)], [(9.9, 10), (20, 10.1)])
    assert endpoint_only["variants"]["2"]["excluded_ids"] == []


def test_threshold_nesting_bridges_and_exact_cut_count():
    """Nested rule exclusions preserve their base graph and do not count unreachable losses."""
    g = make_graph([(0, 0), (10, 0), (20, 0), (40, 0), (90, 0)], [(15, .5), (30, 1)])
    a, b, c = (g["variants"][k] for k in ("original", "0.5", "2"))
    assert set(b["excluded_ids"]) <= set(c["excluded_ids"])
    assert a["cut_size"] >= b["cut_size"] >= c["cut_size"]
    assert "4" not in c["lost_reachable_ids"]
    for variant in g["variants"].values():
        graph = nx.Graph();graph.add_nodes_from(n["id"] for n in g["nodes"])
        graph.add_edges_from((e["source"], e["target"]) for e in g["edges"] if e["id"] not in variant["excluded_ids"])
        assert nx.cut_size(graph, g["group_a_ids"]) == variant["cut_size"]
        assert variant["bridge_ids"] == sorted("|".join(sorted(e)) for e in nx.bridges(graph))


def test_empty_groups_missing_opponents_and_duplicate_coordinates_are_not_certainties():
    """Keep unassessable geometry rather than invent a blocked/open label."""
    g = make_graph([(10, 10), (10, 10), (12, 10)])
    assert g["partition_status"] == "empty_group"
    assert all(v["cut_size"] is None for v in g["variants"].values())
    assert g["edges"][0]["assessment_status"] == "degenerate_segment"
    assert g["edges"][1]["assessment_status"] == "no_opponents"
    assert g["variants"]["2"]["excluded_ids"] == []


def test_input_order_and_future_invariance_no_mutation():
    """Future outcome edits do not affect native-frame topology or input hashes."""
    c = synthetic_case();before = deepcopy(c)
    original = pn.partition_frame(c, 5)
    changed = deepcopy(c);changed["label"] = {"action": "different", "receiver_id": "fake"}
    for f in changed["frames"][6:]:f["players"] = [];f["ball"] = None
    assert pn.partition_frame(changed, 5) == original and before == c
    nodes = original["graph"]["nodes"]+original["graph"]["opponents"]
    assert pn.partition_graph(nodes, c["player_id"], c["team"], [40,10], pn.PartitionConfig()) == pn.partition_graph(list(reversed(nodes)), c["player_id"], c["team"], [40,10], pn.PartitionConfig())


def test_goal_uses_already_oriented_coordinates_and_requires_provenance():
    """Do not double-rotate a case whose original own goal was at x=105."""
    c = synthetic_case();c["own_goal_x"] = 105.
    config = pn.PartitionConfig(grouping="goal", group_radius_m=40.)
    r = pn.partition_frame(c, 5, config)
    assert r["graph"]["centre"] == [105., 34.]
    c["direction_source"] = "unknown"
    assert pn.partition_frame(c, 5, config)["status"] == "unknown_direction"
    assert pn.partition_frame(c, 5)["status"] == "ok"


@pytest.mark.parametrize("kind", ["identity", "time", "root", "ball"])
def test_failures_preserved_and_no_possession_invention(kind):
    """Keep bad frames and player-centred geometry without repairing observations."""
    c = synthetic_case()
    if kind == "identity":c["frames"][5]["players"].append(c["frames"][5]["players"][0])
    if kind == "time":c["frames"][5]["timestamp"] = c["frames"][4]["timestamp"]
    if kind == "root":c["frames"][5]["players"][0]["x"] = float("nan")
    if kind == "ball":c["frames"][5]["ball"] = None
    rows = pn.partition_chunk(c,0)["frames"]
    assert len(rows) == len(c["frames"])
    if kind == "ball":assert rows[5]["local_status"] == "unavailable" and rows[5]["graph"]
    else:assert rows[5]["status"] == {"identity":"invalid_identity","time":"time_gap","root":"missing_root"}[kind]


def test_invalid_parameters():
    """Reject undeclared values rather than accepting silent tuning or unbounded work."""
    for kw in ({"grouping":"unknown"},{"group_radius_m":12.},{"edge_length_m":40.},{"thresholds_m":(.1,)}):
        with pytest.raises(ValueError):pn.PartitionConfig(**kw).validate()
    with pytest.raises(ValueError):pn.partition_chunk(synthetic_case(),0,26)
    with pytest.raises(ValueError):pn.partition_chunk(synthetic_case(),999)


def test_local_receipt_gating_cache_and_no_human_review(pressing_client):
    """Local reveal is required; a private receipt never becomes a public receipt."""
    client,c,_ = pressing_client
    base = f"/api/football/research/pressing-lab/{c['run_id']}/cases/{c['case_id']}"
    packet = client.get(base+"/origin").json()
    lock = client.post(base+"/lock",json={"packet_sha256":packet["packet_sha256"]}).json()
    query = "?judgment_id="+lock["judgment_id"]
    assert client.get(base+"/partition-network"+query).status_code == 409
    assert client.get(base+"/outcome"+query).status_code == 200
    result = client.get(base+"/partition-network"+query+"&limit=5")
    assert result.status_code == 200 and len(result.json()["frames"]) == 5
    assert client.get(base+"/partition-network"+query+"&limit=5",headers={"If-None-Match":result.headers["etag"]}).status_code == 304
    goal = client.get(base+"/partition-network"+query+"&limit=5&grouping=goal&group_radius_m=40")
    assert goal.status_code == 200 and goal.headers["etag"] != result.headers["etag"]
    assert client.get(base+"/partition-network"+query+"&edge_length_m=50").status_code == 422
    assert client.get(base+"/partition-network?judgment_id="+"f"*64).status_code == 409
    assert client.get(base+"/reviews"+query+"&reviewer_id=not_submitted").json()["status"] == "pending"
    client.app.state.settings = replace(client.app.state.settings, serverless=True)
    assert client.get(base+"/partition-network"+query).status_code == 404


def test_real_case_keeps_old_network_and_all_native_frames():
    """The frozen real case remains unmodified; all three variants share its original nodes."""
    from football_analytics import reception_network
    path = Path(__file__).resolve().parents[1]/"outputs/wide_pressure/20260928-wide-pressure-v1a/cases/5ad41431ee0760790fb6.json"
    if not path.exists():pytest.skip("Frozen Metrica case unavailable")
    c = json.loads(path.read_text());old = reception_network.reception_frame(c,25)
    rows = [pn.partition_frame(c,i) for i in range(len(c["frames"]))]
    assert [r["timestamp"] for r in rows] == [f["timestamp"] for f in c["frames"]]
    assert old == reception_network.reception_frame(c,25)
    assert rows[25]["timestamp"] == 850.68
    assert len(rows[25]["graph"]["nodes"]) == 11
    assert all(not r["is_interpolated"] for r in rows)
