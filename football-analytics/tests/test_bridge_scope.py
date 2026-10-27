"""Same-frame graph scopes and retrospective event matching remain evidence-bounded."""
from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess

import networkx as nx
import pytest

from football_analytics import bridge_scope as bs, pff_network as pn, pff_pass_audit as pa
from test_pff_network import case_fixture, client


def test_cycle_local_bridges_have_full_graph_bypasses():
    """A seven-cycle looks like a path at two hops but has no full-graph bridge."""
    graph = nx.cycle_graph([str(i) for i in range(7)])
    row = bs.compare_scopes(graph, "0")
    assert not row["full_bridge_ids"] and len(row["local_only_bridge_ids"]) == 4
    assert row["local_bridge_ids"] == row["local_only_bridge_ids"]
    for route in row["bypass_routes"]:
        assert route["outside_local_ids"] and not route["is_feasible_pass_sequence"]
        assert route["edge_id"] not in [bs.edge_id(a,b) for a,b in zip(route["node_ids"],route["node_ids"][1:])]
    reversed_graph = nx.Graph(); reversed_graph.add_edges_from(reversed(list(graph.edges)))
    assert bs.compare_scopes(reversed_graph, "0") == row


def test_full_graph_bridges_outside_two_hops_not_mislabeled_local():
    graph = nx.path_graph(["a","b","c","d","e"])
    row = bs.compare_scopes(graph, "a")
    assert row["full_bridge_ids"] == ["a|b","b|c","c|d","d|e"]
    assert row["local_bridge_ids"] == row["displayed_full_bridge_ids"] == ["a|b","b|c"]
    assert row["outside_local_bridge_ids"] == ["c|d","d|e"]


def event_case() -> dict:
    """Retain the existing synthetic fixture with an explicit cached actor identity."""
    return case_fixture() | {"actor_id":"a"}


def test_strict_pre_frame_and_two_radii_with_same_lane():
    case=event_case(); result=pa.pass_comparison(case,pn.NetworkConfig())
    assert result["status"] == "ok" and result["pre_frame_index"] == 2
    assert result["pre_time"] < result["event_time"]
    assert not result["variants"]["15"]["edge_present"] and result["variants"]["20"]["edge_present"]
    assert result["actual_pair_lane"]["nearest"]["distance_m"] == 3
    assert result["variants"]["20"]["pair_bridge_full"] is False
    assert result["variants"]["20"]["alternative_path"] == ["a","b","c"]
    assert result["receiver_identity_source"].startswith("exact_unique")
    assert result["source_outcome"] == "C" and not result["is_prediction"]


def test_future_data_and_result_never_change_geometry():
    case=event_case(); a=pa.pass_comparison(case,pn.NetworkConfig())
    case["frames"][3]["players"]={};case["pass_outcome"]="failed"
    b=pa.pass_comparison(case,pn.NetworkConfig())
    assert a["variants"]==b["variants"] and a["geometry_input_sha256"]==b["geometry_input_sha256"]
    assert b["source_outcome"]=="failed" and b["status"]=="ok"


@pytest.mark.parametrize("kind,status",[("name","ambiguous_or_missing_event_identity"),("duplicate_name","ambiguous_or_missing_event_identity"),("estimated","event_pair_not_eligible"),("time","event_clock_gap"),("before","no_pre_event_frame")])
def test_uncertainty_not_repaired(kind,status):
    case=event_case()
    if kind=="name":case["receiver_name"]="unknown"
    if kind=="duplicate_name":
        for f in case["frames"]:f["players"]["e"]["name"]="c"
    if kind=="estimated":
        for f in case["frames"]:f["players"]["c"]["visibility"]="ESTIMATED"
    if kind=="time":case["event_time"]=2.
    if kind=="before":case["event_time"]=-1.
    result=pa.pass_comparison(case,pn.NetworkConfig())
    assert result["status"]==status and result["review_status"]=="pending"
    assert result["review_writes"]==0


def test_missing_ball_keeps_pair_and_withholds_ball_lane():
    case=event_case();case["frames"][2]["ball"]=None
    result=pa.pass_comparison(case,pn.NetworkConfig())
    assert result["status"]=="ok" and result["actual_pair_lane"]["status"]=="ok"
    assert result["ball_to_receiver_lane"]["status"]=="ball_unavailable"


def test_legacy_pff_fields_retained_and_new_full_scope_added():
    row=pn.frame_geometry(event_case(),2,pn.NetworkConfig(radius_m=20))["graph"]
    assert row["bridge_ids"]==row["bridge_scopes"]["local_bridge_ids"]
    assert {e["id"] for e in row["full_edges"]}==set(row["bridge_scopes"]["full_edge_ids"])
    assert row["legacy_bridge_scope"]=="two_hop_induced_subgraph"
    assert row["excluded_by_opponent_proximity"]==0


def test_new_pass_endpoint_no_writes_and_private_gate(client, monkeypatch):
    c,app,source=client
    url=f"/api/football/research/pff-local/cases/{pn.CASE_IDS[0]}/pass-audit"
    result=c.get(url);assert result.status_code==200
    assert "no-store" in result.headers["cache-control"]
    assert result.json()["review_writes"]==0
    assert c.post(url,json={"opinion":"test"}).status_code==405
    assert c.get(url,params={"layer":"bad"}).status_code==422
    assert c.get(url,headers={"host":"public.example"}).status_code==404
    monkeypatch.setenv("VERCEL","1");assert c.get(url).status_code==404


def test_frontend_pass_audit_has_no_write_or_stale_overlay():
    node=os.environ.get("NODE_BINARY")
    if not node:pytest.skip("Node unavailable")
    subprocess.run([node,str(Path(__file__).with_name("pff_pass_audit.test.mjs"))],check=True,capture_output=True,text=True)
