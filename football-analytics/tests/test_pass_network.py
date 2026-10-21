"""Actual-pair queries preserve geometry, chronology, unavailable evidence and privacy."""
from copy import deepcopy
import json
from pathlib import Path

import pytest

from football_analytics import pass_network as p, partition_network as n, lane_evidence
from test_partition_network import make_graph
from test_passing_structure import pressing_client, synthetic_case


def evidence_case() -> dict:
    """Provide a complete, explicitly synthetic event record for alignment tests."""
    c=synthetic_case()
    c["label"]["evidence"][0].update(type="PASS",player_id=c["player_id"],team=c["team"],timestamp=10.2,
                                    receiver_id="Home-3",alignment_status="ok")
    return c


def test_bridge_vs_partition_and_alternative_triangle():
    """A radius-sensitive bridge need not cross the chosen partition."""
    a=make_graph([(0,0),(10,0),(20,0)],edge_length_m=15.)
    row=p.pair_topology(a,"0","1","original")
    assert row["is_bridge"] is True and row["crosses_partition"] is False
    assert row["edge_connectivity"]==1 and row["alternative_exists"] is False
    b=make_graph([(0,0),(10,0),(20,0)],edge_length_m=20.)
    row=p.pair_topology(b,"0","1","original")
    assert row["is_bridge"] is False and row["edge_connectivity"]==2
    assert row["paths"][0]["node_ids"]==["0","2","1"]


def test_excluded_edge_is_not_a_bridge_and_all_path_legs_obey_rule():
    """Missing edges have N/A bridge status, never a claim of defensive success."""
    g=make_graph([(0,0),(10,0),(5,10)],[(5,.1)])
    row=p.pair_topology(g,"0","1","2")
    assert row["status"]=="rule_excluded" and row["is_bridge"] is None
    for route in row["paths"]:
        assert len(route["node_ids"])==len(set(route["node_ids"]))
        assert len(route["legs"])<=3
        assert all(l["id"] not in g["variants"]["2"]["excluded_ids"] for l in route["legs"])


def test_longer_paths_not_silently_called_disconnected():
    """Bounded display is distinct from unrestricted graph connectivity."""
    g=make_graph([(i*14,0) for i in range(5)],edge_length_m=15.)
    row=p.pair_topology(g,"0","4","original")
    assert row["status"]=="outside_edge_limit" and row["pair"]["distance_m"]==56
    assert row["bounded_path_count"]==0 and row["alternative_exists"] is True
    assert row["shortest_alternative_hops"]==4


def test_paths_order_stable_empty_groups_and_identity():
    """Stable ordering does not imply a quality ranking; empty partitions stay N/A."""
    g=make_graph([(0,0),(2,0),(1,1),(1,-1)])
    before=deepcopy(g);a=p.pair_topology(g,"0","1","original")
    g["edges"].reverse();g["nodes"].reverse()
    assert p.pair_topology(g,"0","1","original")==a
    assert a["crossing_count"] is None and a["crosses_partition"] is None
    assert p.pair_topology(before,"0","missing","2")["status"]=="missing_pair_identity"


def test_preframe_future_invariance_and_sources_unchanged():
    """Post-event changes cannot affect the fixed pre-event geometry query."""
    c=evidence_case();before=deepcopy(c);e=lane_evidence.compare_case(c)["comparisons"][0]
    row=p.pre_event_network(c,e,n.PartitionConfig())
    assert row["timestamp"]<e["event_time"] and row["status"]=="ok"
    changed=deepcopy(c)
    for f in changed["frames"][row["frame_index"]+1:]:f["players"]=[];f["ball"]=None
    changed["label"]["action"]="unknown"
    assert p.pre_event_network(changed,e,n.PartitionConfig())==row and c==before


@pytest.mark.parametrize("failure",["missing_event","alignment","receiver"])
def test_unavailable_evidence_retained(failure):
    """No favourable replacement frame or invented receiver appears on failure."""
    c=evidence_case()
    if failure=="missing_event":c["label"]["evidence"]=[]
    elif failure=="alignment":c["label"]["evidence"][0]["alignment_status"]="unknown"
    else:c["label"]["evidence"][0]["receiver_id"]=None
    result=p.compare_case(c)
    assert len(result["comparisons"])==1 and len(result["comparisons"][0]["networks"])==10
    assert all(not a["variants"] for a in result["comparisons"][0]["networks"])


def test_api_reveal_gating_and_cache_without_reviews(pressing_client):
    """Only revealed receipts expose retrospective identity; no review is created."""
    client,c,root=pressing_client
    c=evidence_case();(root/"cases"/f"{c['case_id']}.json").write_text(json.dumps(c))
    base=f"/api/football/research/pressing-lab/{c['run_id']}/cases/{c['case_id']}"
    endpoint=f"/api/football/research/passing-network/{c['run_id']}/cases/{c['case_id']}/pass-network"
    packet=client.get(base+"/origin").json();receipt=client.post(base+"/lock",json={"packet_sha256":packet["packet_sha256"]}).json()
    query="?judgment_id="+receipt["judgment_id"]
    assert client.get(endpoint+query).status_code==409
    assert client.get(base+"/outcome"+query).status_code==200
    result=client.get(endpoint+query);assert result.status_code==200
    assert result.json()["comparisons"][0]["networks"][0]["variants"]
    assert client.get(endpoint+query,headers={"If-None-Match":result.headers["etag"]}).status_code==304
    assert client.get(endpoint+"?judgment_id="+"f"*64).status_code==409
    assert client.get(base+"/reviews"+query+"&reviewer_id=no_submission").json()["status"]=="pending"


@pytest.mark.parametrize("case_id",p.CASE_IDS)
def test_retained_real_candidates(case_id):
    """All three fixed candidates retain raw source hashes and native pre-pass times."""
    path=Path(__file__).resolve().parents[1]/"outputs/wide_pressure/20260928-wide-pressure-v1a/cases"/f"{case_id}.json"
    if not path.exists():pytest.skip("Frozen source unavailable")
    raw=path.read_bytes();c=json.loads(raw);result=p.compare_case(c)
    assert path.read_bytes()==raw
    assert any(a["evidence"]["counterexample_candidate"] for a in result["comparisons"])
    for a in result["comparisons"]:
        for row in a["networks"]:
            assert row["timestamp"]<a["evidence"]["event_time"]
            assert len(row["variants"])==3
            for v in row["variants"].values():
                if v["edge_retained"]:assert v["is_bridge"]==(not v["alternative_exists"])
