"""Separated spatial readings, exact graph semantics and local privacy boundaries."""
from copy import deepcopy
import json
from pathlib import Path

import networkx as nx
import numpy as np
import pytest

from football_analytics import pff_network as pn, receiving_space as rs
from test_pff_network import case_fixture, client


def scene() -> dict:
    """Add explicit provider direction to the existing synthetic privacy fixture."""
    c = case_fixture()
    c["metadata"]["home_team_start_left"] = [True]
    return c


def test_grid_coverage_units_and_distances():
    c = scene(); row = pn.frame_geometry(c, 1, pn.NetworkConfig())
    actual = rs.space_frame(c, row)
    g = actual["grid"]; k = 100; x = g["x"][k % g["nx"]]; y = g["y"][k//g["nx"]]
    assert g["nx"]*g["dx"] == pytest.approx(105)
    assert g["ny"]*g["dy"] == pytest.approx(68)
    assert actual["clearance_m"][k] == pytest.approx(np.hypot(x-5,y-3), abs=1e-4)
    distance = min(np.hypot(x-p,y) for p in (10,20,36))
    assert actual["arrival_seconds"][k] == pytest.approx(.4+distance/6, abs=1e-4)
    assert actual["arrival_margin_seconds"][k] == pytest.approx(actual["defender_seconds"][k]-actual["arrival_seconds"][k], abs=2e-4)
    assert all(actual["roster"][i]["id"] != "a" for i in actual["receiver_index"])
    assert not actual["support_counts"]["complete_truth"]


def test_future_invariance_and_outcomes_not_inputs():
    c=scene(); before=deepcopy(c)
    a=rs.space_frame(c,pn.frame_geometry(c,1,pn.NetworkConfig()),include_cut=True)
    c["frames"][2]["players"]={};c["frames"][3]["ball"]=None;c["pass_outcome"]="changed"
    c["receiver_name"]="future_receiver";c["actor_name"]="future_actor"
    b=rs.space_frame(c,pn.frame_geometry(c,1,pn.NetworkConfig()),include_cut=True)
    assert a==b
    assert before["frames"][1]==c["frames"][1]


def test_estimates_not_safe_space_or_camera_footprint():
    c=scene()
    for f in c["frames"]:
        f["players"]["e"]["side"]="away"
        f["players"]["e"]["visibility"]="ESTIMATED"
    a=rs.space_frame(c,pn.frame_geometry(c,1,pn.NetworkConfig()))
    b=rs.space_frame(c,pn.frame_geometry(c,1,pn.NetworkConfig(include_estimated=True)),True)
    assert 1 in a["support"] and a["support"]==b["support"]
    assert np.all(np.array(b["clearance_m"])<=np.array(a["clearance_m"])+1e-4)
    assert not a["support_counts"]["is_camera_footprint"]
    assert a["support_counts"]["unknown_or_missing_opponents_at_least"]==9


@pytest.mark.parametrize("kind",["ball","opponents","receiver","direction","origin","jump","duplicate"])
def test_missing_quality_and_temporal_failures_retained(kind):
    c=scene()
    if kind=="ball":c["frames"][1]["ball"]=None
    if kind=="opponents":
        for f in c["frames"]:del f["players"]["d"]
    if kind=="receiver":
        for f in c["frames"]:
            for name in ("b","c","e"):f["players"][name]["raw"]=None
    if kind=="direction":c["metadata"]["home_team_start_left"]=[]
    if kind=="origin":c["assessment"]["roles"]["origin_time"]=10
    if kind=="jump":c["frames"][1]["players"]["a"]["raw"]=[40,0]
    if kind=="duplicate":c["frames"][1]["time"]=0
    a=rs.space_frame(c,pn.frame_geometry(c,1,pn.NetworkConfig()),include_cut=True)
    assert a["frame_index"]==1 and a["time"]==c["frames"][1]["time"]
    if kind=="receiver":assert a["arrival_seconds"] is None
    else:assert a["minimum_cut"]["status"]!="ok"
    if kind in ("origin","jump","duplicate"):assert a["clearance_m"] is None
    if kind=="opponents":assert a["clearance_m"] is None and set(a["support"])=={2}


def test_exact_cut_disconnection_capacity_and_determinism():
    g=rs.grid(30,24,rs.SpaceConfig()); clear=np.full(g["nx"]*g["ny"],8.)
    # An explicitly cheap column creates a non-terminal separating cut.
    for j in range(g["ny"]):clear[j*g["nx"]+5]=.05
    result=rs.minimum_cut(g,clear,[-10,0],1,rs.SpaceConfig())
    assert result==rs.minimum_cut(g,clear,[-10,0],1,rs.SpaceConfig())
    assert result["status"]=="ok" and not result["terminal_local_cut"]
    assert result["capacity_m2"]==pytest.approx(sum(e["capacity"] for e in result["crossing_edges"]))
    graph=rs.cut_graph(g,clear,rs.SpaceConfig())
    graph.remove_edges_from((e["u"],e["v"]) for e in result["crossing_edges"])
    assert all(not nx.has_path(graph,result["source_cell"],target) for target in result["target_cells"])
    assert not result["is_defensive_line"]


def test_terminal_cut_is_reported_not_repaired():
    g=rs.grid(30,24,rs.SpaceConfig()); clear=np.full(g["nx"]*g["ny"],10.)
    a=rs.minimum_cut(g,clear,[0,0],1,rs.SpaceConfig())
    assert a["terminal_local_cut"]
    assert a["source_partition_cells"]<=4 or a["sink_partition_cells"]<=len(a["target_cells"])+4
    assert rs.minimum_cut(g,clear,[100,0],1,rs.SpaceConfig())["status"]=="ball_outside_pitch"


def test_metadata_only_direction():
    c=scene();assert rs.attack_sign(c,1)==1 and rs.attack_sign(c,2)==-1
    c["side"]="away";assert rs.attack_sign(c,1)==-1
    assert rs.attack_sign(c,3) is None
    c["metadata"]["home_team_start_left"]=[True,False];assert rs.attack_sign(c,1) is None


def test_space_api_chunks_privacy_and_no_write(client,monkeypatch):
    c,app,source=client;url=f"/api/football/research/pff-local/cases/{pn.CASE_IDS[0]}/space"
    a=c.get(url);assert a.status_code==200 and len(a.json()["frames"])==4
    assert a.json()["review_status"]=="pending" and not a.json()["training"]
    assert a.json()["b_experiment_status"]=="unverified"
    assert "no-store" in a.headers["cache-control"]
    for start in (-1,1,8):assert c.get(url,params={"start":start}).status_code==422
    assert c.get(url.replace(pn.CASE_IDS[0],"unknown")).status_code==404
    assert c.post(url,json={"opinion":"not allowed"}).status_code==405
    for headers in ({"host":"public.example"},{"forwarded":"for=8.8.8.8"},{"origin":"https://example.com"}):
        assert c.get(url,headers=headers).status_code==404
    app.state.settings.serverless=True;assert c.get(url).status_code==404
    app.state.settings.serverless=False;monkeypatch.setenv("VERCEL","1");assert c.get(url).status_code==404
    monkeypatch.delenv("VERCEL");(source/f"{pn.CASE_IDS[0]}.json").write_text("{}")
    assert c.get(url).status_code==409


@pytest.mark.parametrize("case_id",pn.CASE_IDS)
def test_real_excerpt_raw_identity_and_native_time(case_id):
    path=Path(__file__).resolve().parents[1]/"outputs/pff_local_audit"/pn.SOURCE_RUN/"clips"/f"{case_id}.json"
    if not path.exists():pytest.skip("Private local clip not present")
    c=json.loads(path.read_text());original=deepcopy(c);f=pn.build_replay(c,pn.NetworkConfig())["frames"][30]
    a=rs.space_frame(c,f,include_cut=True)
    assert c==original and a["native_frame"]==c["frames"][30]["frame"]
    assert a["time"]==c["frames"][30]["time"] and not a["is_interpolated"]
    assert len(a["support"])==a["grid"]["nx"]*a["grid"]["ny"]
    assert a["input_sha256"]==rs.space_frame(c,f,include_cut=True)["input_sha256"]


def test_real_float_solver_failure_regression():
    path=Path(__file__).resolve().parents[1]/"outputs/pff_local_audit"/pn.SOURCE_RUN/"clips/pff-3813-10.json"
    if not path.exists():pytest.skip("Private local clip not present")
    c=json.loads(path.read_text());f=pn.build_replay(c,pn.NetworkConfig())["frames"][97]
    cut=rs.space_frame(c,f,include_cut=True)["minimum_cut"]
    assert cut["status"]=="ok" and cut["source_partition_cells"]>0
    assert cut["capacity_m2"]==pytest.approx(sum(e["capacity"] for e in cut["crossing_edges"]))
