"""Local PFF geometry and privacy controls; no real review records are written."""
from copy import deepcopy
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import os
import shutil
import subprocess
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient
import networkx as nx
import pytest

from football_analytics import pff_network as pn
from backend.app.api import pff_local

ROOT = Path(__file__).resolve().parents[1]


def test_full_pitch_layout() -> None:
    """Check complete pitch/goal bounds and markings on desktop and narrow displays."""
    node = os.environ.get("NODE_BINARY") or shutil.which("node")
    if not node:
        pytest.skip("Node runtime unavailable")
    subprocess.run([node, str(ROOT/"tests/pff_pitch_layout.test.mjs")], check=True, capture_output=True, text=True)


def test_full_pitch_is_default_without_removing_local_view() -> None:
    """Server-rendered defaults fit the whole pitch, retaining the detail view."""
    source = (ROOT/"frontend/templates/pff_local.html").read_text()
    assert '<option value="full" selected>' in source
    assert '<option value="local">' in source
    assert 'type="module" src="/static/js/pff-local.js' in source


def case_fixture() -> dict:
    """Make a short fixed-identity scene with known two-hop connectivity."""
    players = {}
    for name, x, y, side in (("a",0,0,"home"),("b",10,0,"home"),("c",20,0,"home"),
                              ("e",36,0,"home"),("d",5,3,"away")):
        players[name] = {"id": name,"player_id": name,"name":name,"shirt":name,"side":side,
                         "raw":[x,y],"smooth":[x,y],"visibility":"VISIBLE","smooth_visibility":"VISIBLE"}
    frames = [{"time":i/30,"frame":i,"period":1,"clock":i/30,"players":deepcopy(players),
               "ball":{"xy":[0,0],"visibility":"VISIBLE"},"ball_smooth":{"xy":[0,0],"visibility":"VISIBLE"}}
              for i in range(4)]
    return {"case_id":pn.CASE_IDS[0],"match_id":"synthetic","side":"home","event_id":"test",
            "event_time":.07,"period":1,"actor_name":"a","receiver_name":"c","pass_outcome":"C",
            "assessment":{"roles":{"carrier":"a","offball":"b","defender":"d","origin_time":0}},
            "metadata":{"teams":{"home":["H"],"away":["A"]},"pitch_dimensions":[[105,68]]},"frames":frames}


def test_two_hops_bridge_and_radius():
    """Compute exact local bridges and distinct first/second-layer neighbours."""
    c=case_fixture();a=pn.frame_geometry(c,1,pn.NetworkConfig())["graph"]
    assert {p["id"] for p in a["nodes"]}=={"a","b","c"}
    assert a["direct_count"]==1 and a["second_count"]==1
    assert a["bridge_ids"]==["a|b","b|c"] and a["critical_radius_m"]==10
    b=pn.frame_geometry(c,1,pn.NetworkConfig(radius_m=20))["graph"]
    assert b["direct_count"]==2 and b["second_count"]==1
    assert {e["id"] for e in a["edges"]}<={e["id"] for e in b["edges"]}
    assert a["excluded_by_opponent_proximity"]==0 and not a["is_minimum_cut"]


def test_segment_distance_and_endpoint_not_blocking():
    """Known perpendicular/endpoint distances do not remove graph edges."""
    c=case_fixture();r=pn.frame_geometry(c,1,pn.NetworkConfig())
    assert r["lane"]["fixed_defender"]["distance_m"]==3
    assert r["lane"]["fixed_defender"]["projection"]==[5,0]
    c["frames"][1]["players"]["d"]["raw"]=[-1,0]
    r=pn.frame_geometry(c,0,pn.NetworkConfig())
    assert len(r["graph"]["edges"])==2
    reading=pn.lane_reading([0,0],[10,0],{"id":"d","x":-1,"y":0,"visibility":"VISIBLE"})
    assert reading["region"]=="start_endpoint" and reading["distance_m"]==1


def test_estimates_excluded_unless_explicit_and_no_trail():
    """Estimates are displayed as context but do not enter default graph or trails."""
    c=case_fixture()
    for f in c["frames"]:f["players"]["b"]["visibility"]="ESTIMATED"
    r=pn.frame_geometry(c,1,pn.NetworkConfig())
    assert "b" not in {p["id"] for p in r["graph"]["nodes"]} and r["lane"] is None
    assert r["breaks"]["offball"]=="nonvisible_position"
    r=pn.frame_geometry(c,1,pn.NetworkConfig(include_estimated=True))
    assert any(e["uses_estimated"] for e in r["graph"]["edges"])
    assert r["breaks"]["offball"]=="nonvisible_position"


@pytest.mark.parametrize("kind",["identity","period","duplicate","gap","jump","missing","status"])
def test_discontinuities_break_without_repair(kind):
    """Keep faulty records; never connect across these boundaries."""
    c=case_fixture();f=c["frames"][1]
    if kind=="identity":f["players"]["b"]["player_id"]="other"
    if kind=="period":f["period"]=2
    if kind=="duplicate":f["time"]=0
    if kind=="gap":f["time"]=.2
    if kind=="jump":f["players"]["b"]["raw"]=[40,0]
    if kind=="missing":f["players"]["b"]["raw"]=None
    if kind=="status":f["players"]["b"]["visibility"]="ESTIMATED"
    assert pn.trail_break(c["frames"][0],f,"b",pn.NetworkConfig())
    assert len(pn.build_replay(c,pn.NetworkConfig())["frames"])==4
    if kind=="jump":
        r=pn.frame_geometry(c,1,pn.NetworkConfig(layer="smooth"))
        assert "coordinate_jump" in r["warnings"] and "b" in r["quality_excluded_ids"]
        assert "b" not in {p["id"] for p in r["graph"]["nodes"]}


def test_future_invariance_and_role_origin():
    """Post-origin features do not depend on outcomes or future frames."""
    c=case_fixture();original=deepcopy(c)
    expected=pn.frame_geometry(c,1,pn.NetworkConfig())
    c["receiver_name"]="different"
    c["frames"][2]["players"]={};c["frames"][3]["ball"]=None
    assert pn.frame_geometry(c,1,pn.NetworkConfig())==expected
    original["assessment"]["roles"]["origin_time"]=.02
    assert pn.frame_geometry(original,0,pn.NetworkConfig())["status"]=="before_role_selection"


def test_missing_ball_and_coverage_changes_are_explicit():
    """A graph can remain available without ball data; coverage changes are not motion."""
    c=case_fixture();c["frames"][1]["ball"]=None
    c["frames"][1]["players"]["e"]["visibility"]="ESTIMATED"
    r=pn.build_replay(c,pn.NetworkConfig())["frames"][1]
    assert r["graph"] and r["lane"] is None and r["carrier_ball_distance_m"] is None
    assert r["change_status"]=="coverage_or_identity_change"


def test_same_coordinates_and_frame_hashes_preserved():
    """No coordinate transforms, smoothing, resampling or source mutation."""
    c=case_fixture();before=deepcopy(c);result=pn.build_replay(c,pn.NetworkConfig())
    assert c==before and result["review_status"]=="pending" and result["training"] is False
    for f,g in zip(c["frames"],result["frames"]):
        assert f["time"]==g["time"] and not g["is_interpolated"]
        assert f["ball"]==g["ball"]
        for p in g["players"]:assert [p["x"],p["y"]]==f["players"][p["id"]]["raw"]


@pytest.fixture
def client(tmp_path,monkeypatch):
    """Use a minimal read-only API fixture, no real database or review store."""
    monkeypatch.setenv("FOOTBALL_ANALYTICS_PFF_LOCAL","true");monkeypatch.delenv("VERCEL",raising=False)
    root=tmp_path/"outputs/pff_local_audit";source=root/pn.SOURCE_RUN/"clips";source.mkdir(parents=True)
    c=case_fixture();hashes={}
    for key in pn.CASE_IDS:
        raw=json.dumps(c|{"case_id":key}).encode();(source/f"{key}.json").write_bytes(raw)
        hashes[key]=hashlib.sha256(raw).hexdigest()
    target=root/pn.RUN;target.mkdir();(target/"manifest.json").write_text(json.dumps({"clip_sha256":hashes}))
    app=FastAPI();app.state.settings=SimpleNamespace(project_root=tmp_path,serverless=False);app.include_router(pff_local.router)
    with TestClient(app,base_url="http://127.0.0.1",client=("127.0.0.1",40000)) as c:
        yield c,app,source


def test_api_catalog_native_frames_and_read_only(client):
    """Expose all four IDs with private cache headers, never a write endpoint."""
    c,_,_=client;base="/api/football/research/pff-local"
    r=c.get(base);assert r.status_code==200 and len(r.json()["cases"])==4
    assert "no-store" in r.headers["cache-control"]
    r=c.get(base+"/cases/"+pn.CASE_IDS[0]+"?radius=20")
    assert r.status_code==200 and r.json()["frame_count"]==4
    assert c.post(base+"/cases/"+pn.CASE_IDS[0],json={"review":"yes"}).status_code==405
    assert c.get(base+"/cases/unknown").status_code==404
    assert c.get(base+"/cases/"+pn.CASE_IDS[0]+"?radius=99").status_code==422


@pytest.mark.parametrize("headers",[{"host":"public.example"},{"origin":"https://public.example"},
                                    {"x-forwarded-for":"8.8.8.8"},{"forwarded":"for=8.8.8.8"}])
def test_api_rejects_public_access(client,headers):
    """Reject host spoofing via proxy/origin and do not read or expose private data."""
    c,_,_=client
    assert c.get("/api/football/research/pff-local",headers=headers).status_code==404


def test_disabled_serverless_and_corruption_fail_closed(client,monkeypatch):
    """Existing cache cannot bypass disablement or changed source hashes."""
    c,app,source=client;url="/api/football/research/pff-local/cases/"+pn.CASE_IDS[0]
    assert c.get(url).status_code==200
    app.state.settings.serverless=True;assert c.get(url).status_code==404
    app.state.settings.serverless=False;monkeypatch.delenv("FOOTBALL_ANALYTICS_PFF_LOCAL");assert c.get(url).status_code==404
    monkeypatch.setenv("FOOTBALL_ANALYTICS_PFF_LOCAL","true")
    (source/f"{pn.CASE_IDS[0]}.json").write_text("{}")
    assert c.get(url).status_code==409


def test_private_artifacts_remain_excluded_from_publication():
    """The new batch inherits explicit Git and both deployment exclusions."""
    assert "outputs/pff_local_audit/" in (ROOT/".gitignore").read_text().splitlines()
    assert "outputs/pff_local_audit/" in (ROOT/".vercelignore").read_text().splitlines()
    assert "**/outputs/pff_local_audit/**" in (ROOT.parent/".vercelignore").read_text().splitlines()


@pytest.mark.parametrize("case_id",pn.CASE_IDS)
def test_real_native_excerpts_and_exact_bridges(case_id):
    """All frozen native rows and counterexample warnings survive both radii."""
    path=ROOT/"outputs/pff_local_audit"/pn.SOURCE_RUN/"clips"/f"{case_id}.json"
    if not path.exists():pytest.skip("Private local excerpt absent")
    c=json.loads(path.read_text())
    for radius in (15,20):
        r=pn.build_replay(c,pn.NetworkConfig(radius_m=radius));assert r["frame_count"]==149
        for f,g in zip(c["frames"],r["frames"]):
            assert f["time"]==g["time"] and g["is_interpolated"] is False
            for p in g["players"]:assert [p["x"],p["y"]]==f["players"][p["id"]]["raw"]
            if g["graph"]:
                graph=nx.Graph();graph.add_nodes_from(p["id"] for p in g["graph"]["nodes"])
                graph.add_edges_from((e["source"],e["target"]) for e in g["graph"]["edges"])
                assert g["graph"]["bridge_ids"]==sorted("|".join(sorted(e)) for e in nx.bridges(graph))
        assert all("coordinate_diagnostics" in f for f in r["frames"])
        if case_id=="pff-3813-8":
            assert r["frames"][40]["coordinate_diagnostics"]["home:5"]["raw"]["cadence_supported"]
            assert r["frames"][40]["status"]=="ok"
