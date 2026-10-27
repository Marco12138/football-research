"""Coordinate, membership and threshold changes are separate local diagnostics."""
from copy import deepcopy
import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest

from football_analytics import pff_dynamics as pd, pff_network as pn
from test_pff_network import case_fixture, client


def test_dynamic_frontend_native_timeline_and_radius_navigation():
    """Exercise the frontend module without browser or opinion-storage side effects."""
    node=os.environ.get("NODE_BINARY") or shutil.which("node")
    if not node: pytest.skip("Node runtime unavailable")
    subprocess.run([node,str(Path(__file__).with_name("pff_dynamics.test.mjs"))],check=True,capture_output=True,text=True)


def build(c: dict, **kwargs) -> dict:
    """Run the real replay/quality path on synthetic coordinates."""
    return pd.build_diagnostics(c, pn.NetworkConfig(**kwargs))


def test_held_positions_are_not_motion_or_threshold_effects():
    result = build(case_fixture())
    f = result["frames"][-1]
    assert f["comparison_status"] == "ok"
    assert all(m["distance_m"] == 0 for m in f["movements"])
    assert f["lane"]["common_delta_m"] == 0
    assert not f["causes"]
    assert f["radius_comparison"]["added"]
    assert f["radius_comparison"]["ceased_bridge"] == ["a|b", "b|c"]
    assert not f["temporal"]["15"]["common_change"]["added"]


def test_visibility_change_is_not_coordinate_clearance_gain():
    c = case_fixture()
    for f in c["frames"]:
        f["players"]["z"] = deepcopy(f["players"]["d"])
        f["players"]["z"].update(id="z", player_id="z", raw=[5, 1])
    c["frames"][-1]["players"]["z"]["visibility"] = "ESTIMATED"
    f = build(c)["frames"][-1]
    assert f["lane"]["display_delta_m"] == 2
    assert f["lane"]["common_delta_m"] == 0
    assert f["lane"]["common_count"] == 1
    assert "visibility_change" in f["causes"]
    assert "z" not in f["common_ids"]
    assert not f["lane"]["is_additive_attribution"]


def test_smooth_source_switch_and_transient_visibility_not_silently_joined():
    c = case_fixture()
    c["frames"][1]["players"]["b"]["smooth_visibility"] = "ESTIMATED"
    f = build(c, layer="smooth", include_estimated=True)["frames"][-1]
    assert "b" not in f["common_ids"] and f["lane"] is None
    assert any(m["role"] == "offball" and m["distance_m"] is None for m in f["movements"])


def test_recorded_motion_crossing_and_two_hop_expansion():
    c = case_fixture()
    for i, f in enumerate(c["frames"]):
        f["players"]["b"]["raw"] = [15.1-i*.1, 0]
        f["players"]["c"]["raw"] = [25, 0]
    f = build(c)["frames"][-1]
    readings = {e["edge_id"]: e for e in f["temporal"]["15"]["edge_readings"]}
    assert readings["a|b"]["cause"] == "distance_threshold_crossing"
    assert readings["b|c"]["cause"] == "two_hop_scope_change"
    assert f["movements"][1]["distance_m"] == pytest.approx(.3)
    assert "recorded_coordinate_movement" in f["causes"]


@pytest.mark.parametrize("kind", ["jump", "missing", "identity", "ball"])
def test_quality_and_identity_failures_preserved(kind):
    c = case_fixture()
    if kind == "jump": c["frames"][1]["players"]["b"]["raw"] = [50,0]
    if kind == "missing": c["frames"][1]["players"]["b"]["raw"] = None
    if kind == "identity": c["frames"][1]["players"]["b"]["player_id"] = "other"
    if kind == "ball": c["frames"][1]["ball"] = None
    f = build(c)["frames"][-1]
    assert f["lane"] is None and len(build(c)["frames"]) == 4
    assert f["membership_changes"]


def test_native_time_reference_and_future_invariance():
    c = case_fixture()
    c["frames"] = [deepcopy(c["frames"][0]) for _ in range(42)]
    for i, f in enumerate(c["frames"]): f.update(time=i*.04, frame=i)
    c["assessment"]["roles"]["origin_time"] = .08
    a = build(c)["frames"][30]
    assert a["reference_index"] == 5 and a["elapsed_seconds"] == pytest.approx(1.)
    assert build(c)["frames"][1]["status"] == "before_role_selection"
    c["pass_outcome"] = "failed"; c["receiver_name"] = "different"
    for f in c["frames"][31:]: f["players"] = {}; f["ball"] = None
    assert build(c)["frames"][30] == a


@pytest.mark.parametrize("kind", ["duplicate", "reverse", "gap", "period"])
def test_clock_boundaries_do_not_silently_compare(kind):
    c = case_fixture()
    if kind == "duplicate": c["frames"][1]["time"] = 0
    if kind == "reverse": c["frames"][1]["time"] = -.01
    if kind == "gap": c["frames"][1]["frame"] = 100
    if kind == "period": c["frames"][1]["period"] = 2
    result = build(c)
    assert result["frames"][-1]["comparison_status"] != "ok"
    assert len(result["frames"]) == 4


def test_local_api_remains_read_only_and_private(client, monkeypatch):
    c, app, source = client
    url = f"/api/football/research/pff-local/cases/{pn.CASE_IDS[0]}/dynamics"
    r = c.get(url); assert r.status_code == 200
    assert "no-store" in r.headers["cache-control"]
    assert r.json()["review_status"] == "pending" and not r.json()["training"]
    assert c.get(url, params={"layer":"invalid"}).status_code == 422
    assert c.post(url, json={"review":"not allowed"}).status_code == 405
    assert c.get(url.replace(pn.CASE_IDS[0], "unknown")).status_code == 404
    for headers in ({"host":"example.com"}, {"x-forwarded-for":"127.0.0.1"}, {"origin":"https://example.com"}):
        assert c.get(url, headers=headers).status_code == 404
    monkeypatch.setenv("VERCEL", "1"); assert c.get(url).status_code == 404
    monkeypatch.delenv("VERCEL"); app.state.settings.serverless=True
    assert c.get(url).status_code == 404
    app.state.settings.serverless=False
    (source/f"{pn.CASE_IDS[0]}.json").write_text("{}")
    assert c.get(url).status_code == 409


@pytest.mark.parametrize("key", pn.CASE_IDS)
def test_real_graphs_match_existing_replay_at_both_radii(key):
    path = Path(__file__).resolve().parents[1]/"outputs/pff_local_audit"/pn.SOURCE_RUN/"clips"/f"{key}.json"
    if not path.exists(): pytest.skip("Private PFF fixture not present")
    c = json.loads(path.read_text()); original = deepcopy(c)
    result = build(c)
    for radius in (15,20):
        old = pn.build_replay(c, pn.NetworkConfig(radius_m=radius))
        for a,b in zip(result["frames"],old["frames"]):
            g=a["graphs"][str(radius)]
            assert a["time"] == b["time"] and a["native_frame"] == b["native_frame"]
            assert (g is None) == (b["graph"] is None)
            if g:
                assert g["bridge_ids"] == b["graph"]["bridge_ids"]
                assert {e["id"] for e in g["edges"]} == {e["id"] for e in b["graph"]["edges"]}
    assert c==original
