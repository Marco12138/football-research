"""Past-only structure readings; coordinate changes are not tactical causes."""
from __future__ import annotations

import math

import networkx as nx

from . import pff_network as pn
from .passing_structure import digest
from .bridge_scope import compare_scopes

VERSION = "pff-dynamic-structure-v2-bridge-scopes"
LOOKBACK_SECONDS = 1.0


def eligible(frame: dict, include_estimated: bool) -> dict[str, dict]:
    """Keep finite, identified, quality-eligible players under the selected policy."""
    excluded = set(frame["quality_excluded_ids"])
    sources = {"VISIBLE", "ESTIMATED"} if include_estimated else {"VISIBLE"}
    return {p["id"]: p for p in frame["players"] if p.get("player_id") and
            p["id"] not in excluded and p["visibility"] in sources and
            math.isfinite(p["x"]) and math.isfinite(p["y"])}


def signature(p: dict | None) -> tuple | None:
    """Identity and source status must remain fixed for coordinate-only comparisons."""
    return (p["player_id"], p["team"], p["visibility"]) if p else None


def network(frame: dict, ids: set[str], root: str, radius: int) -> dict | None:
    """Use the existing radius/two-hop definition, restricted to declared identities."""
    people = {p["id"]: p for p in frame["players"] if p["id"] in ids}
    if root not in people or frame["status"] != "ok":
        return None
    graph = nx.Graph()
    graph.add_nodes_from(sorted(people))
    keys = sorted(people)
    for i, a in enumerate(keys):
        for b in keys[i+1:]:
            distance = math.hypot(people[a]["x"]-people[b]["x"], people[a]["y"]-people[b]["y"])
            if 1e-9 < distance <= radius:
                graph.add_edge(a, b, distance_m=distance)
    depth = nx.single_source_shortest_path_length(graph, root, cutoff=2)
    local = graph.subgraph(depth)
    edges = [{"id": "|".join(sorted((a, b))), "distance_m": d["distance_m"]}
             for a, b, d in local.edges(data=True)]
    return {"node_ids": sorted(depth), "edges": sorted(edges, key=lambda e: e["id"]),
            "bridge_scopes": compare_scopes(graph, root),
            "bridge_ids": sorted("|".join(sorted(e)) for e in nx.bridges(local)),
            "direct_count": sum(v == 1 for v in depth.values()),
            "second_count": sum(v == 2 for v in depth.values())}


def graph_change(before: dict | None, after: dict | None, scope: str = "local") -> dict:
    """Retain edge and bridge-status changes, including alternate-path effects."""
    if before is None or after is None:
        return {"status": "unavailable", "added": [], "removed": [],
                "became_bridge": [], "ceased_bridge": []}
    a, b = (set(g["bridge_scopes"]["full_edge_ids"]) if scope == "full" else
            {e["id"] for e in g["edges"]} for g in (before, after))
    ab, bb = (set(g["bridge_scopes"]["full_bridge_ids"]) if scope == "full" else
              set(g["bridge_ids"]) for g in (before, after))
    return {"status": "ok", "added": sorted(b-a), "removed": sorted(a-b),
            "became_bridge": sorted((bb-ab) & a & b),
            "ceased_bridge": sorted((ab-bb) & a & b)}


def lane(frame: dict, offball: str, opponents: set[str]) -> dict | None:
    """Measure a hypothetical line, not pass success or intended pass destination."""
    people = {p["id"]: p for p in frame["players"]}
    receiver, ball = people.get(offball), frame.get("ball")
    if receiver is None or not ball or not pn.point(ball.get("xy")):
        return None
    readings = [pn.lane_reading(ball["xy"], [receiver["x"], receiver["y"]], people[k])
                for k in sorted(opponents) if k in people]
    return min((r for r in readings if r is not None),
               key=lambda r: (r["distance_m"], r["defender_id"]), default=None)


def diagnose_frame(case: dict, frames: list[dict], index: int, include_estimated: bool,
                   centre: str) -> dict:
    """Compare one native frame with at most one second of eligible past context."""
    current = frames[index]
    roles = case["assessment"]["roles"]
    root, offball = roles[centre], roles["offball"]
    now = eligible(current, include_estimated)
    teammates = {k for k, p in now.items() if p["team"] == case["side"]}
    graphs = {str(r): network(current, teammates, root, r) for r in (15, 20)}
    result = {"frame_index": index, "time": current["time"], "native_frame": current["native_frame"],
              "period": current["period"], "status": current["status"], "graphs": graphs,
              "radius_comparison": graph_change(graphs["15"], graphs["20"]),
              "radius_comparison_full": graph_change(graphs["15"], graphs["20"], "full"),
              "reference_index": None, "reference_time": None, "elapsed_seconds": None,
              "movements": [], "membership_changes": [], "common_ids": [],
              "lane": None, "temporal": {}, "causes": [], "comparison_status": "unavailable"}
    if current["status"] != "ok":
        return result
    candidates = [j for j in range(index+1) if frames[j]["period"] == current["period"] and
                  roles["origin_time"] <= frames[j]["time"] <= current["time"]]
    if not candidates:
        return result
    past = [j for j in candidates if frames[j]["time"] <= current["time"]-LOOKBACK_SECONDS+1e-9]
    ref = past[-1] if past else candidates[0]
    before, interval = frames[ref], frames[ref:index+1]
    result.update(reference_index=ref, reference_time=before["time"],
                  elapsed_seconds=current["time"]-before["time"])
    if ref == index:
        result["comparison_status"] = "reference_only"
        return result
    if any(b["period"] != a["period"] or not 0 < b["time"]-a["time"] <= .1 or
           b["native_frame"] != a["native_frame"]+1 or "identity_ambiguous" in b["warnings"]
           for a, b in zip(interval, interval[1:])) or before["status"] != "ok":
        result["comparison_status"] = "time_or_identity_gap"
        return result
    policies = [eligible(f, include_estimated) for f in interval]
    old = policies[0]
    common = {k for k, p in old.items() if all(signature(s.get(k)) == signature(p) for s in policies)}
    result["common_ids"] = sorted(common)
    all_people = [{p["id"]: p for p in f["players"]} for f in interval]
    for key in sorted(set().union(*(set(p) for p in all_people))):
        signatures = [signature(p.get(key)) for p in all_people]
        reasons = []
        if any(p is None for p in signatures) or len({p[:2] for p in signatures if p}) > 1:
            reasons.append("identity_or_position_missing")
        if len({p[2] for p in signatures if p}) > 1:
            reasons.append("visibility_change")
        if any(key in f["quality_excluded_ids"] for f in interval):
            reasons.append("data_quality")
        if reasons:
            result["membership_changes"].append({"id": key, "before": signatures[0],
                                                  "after": signatures[-1], "reasons": reasons})
    for role in ("carrier", "offball", "defender"):
        key = roles[role]
        p, q = old.get(key), now.get(key)
        valid = key in common
        result["movements"].append({"role": role, "id": key, "status": "ok" if valid else "source_or_quality_changed",
            "start": [p["x"], p["y"]] if valid else None, "end": [q["x"], q["y"]] if valid else None,
            "distance_m": math.hypot(q["x"]-p["x"], q["y"]-p["y"]) if valid else None,
            "source": q["visibility"] if valid else None})
    allowed = {"VISIBLE", "ESTIMATED"} if include_estimated else {"VISIBLE"}
    balls = [f.get("ball") for f in interval]
    valid_ball = all(b and pn.point(b.get("xy")) and b.get("visibility") in allowed and
                     "__ball__" not in f["quality_excluded_ids"] for b, f in zip(balls, interval))
    ball_same_source = valid_ball and len({b["visibility"] for b in balls}) == 1
    if not ball_same_source:
        result["membership_changes"].append({"id": "__ball__", "before": None, "after": None,
                                             "reasons": ["ball_source_or_quality_changed"]})
    common_opponents = {k for k in common if now[k]["team"] != case["side"]}
    if offball in common and ball_same_source:
        a, b = lane(before, offball, common_opponents), lane(current, offball, common_opponents)
        displayed = [f.get("lane", {}).get("nearest_opponent") if f.get("lane") else None for f in (before, current)]
        result["lane"] = {"common_count": len(common_opponents), "common_before": a, "common_after": b,
                          "common_delta_m": b["distance_m"]-a["distance_m"] if a and b else None,
                          "display_before": displayed[0], "display_after": displayed[1],
                          "display_delta_m": displayed[1]["distance_m"]-displayed[0]["distance_m"] if all(displayed) else None,
                          "is_additive_attribution": False}
    common_mates = {k for k in common if now[k]["team"] == case["side"]}
    for radius in (15, 20):
        a = network(before, {k for k, p in old.items() if p["team"] == case["side"]}, root, radius)
        stable_a, stable_b = (network(f, common_mates, root, radius) for f in (before, current))
        change = graph_change(stable_a, stable_b)
        full_change = graph_change(stable_a, stable_b, "full")
        full_crossings = []
        for edge in sorted(set(full_change["added"]+full_change["removed"])):
            x, y = edge.split("|")
            distances = [math.hypot(s[x]["x"]-s[y]["x"], s[x]["y"]-s[y]["y"]) for s in (old, now)]
            full_crossings.append({"edge_id": edge, "before_m": distances[0], "after_m": distances[1],
                                   "cause": "distance_threshold_crossing"})
        crossings = []
        for edge in sorted(set(change["added"]+change["removed"])):
            x, y = edge.split("|")
            distances = [math.hypot(s[x]["x"]-s[y]["x"], s[x]["y"]-s[y]["y"]) for s in (old, now)]
            crossed = (1e-9 < distances[0] <= radius) != (1e-9 < distances[1] <= radius)
            crossings.append({"edge_id": edge, "before_m": distances[0], "after_m": distances[1],
                              "cause": "distance_threshold_crossing" if crossed else "two_hop_scope_change"})
        result["temporal"][str(radius)] = {"display_before": a, "display_change": graph_change(a, graphs[str(radius)]),
            "full_display_change": graph_change(a, graphs[str(radius)], "full"),
            "full_common_change": full_change, "full_edge_readings": full_crossings,
            "common_before": stable_a, "common_after": stable_b, "common_change": change, "edge_readings": crossings}
    result["causes"] = sorted({r for m in result["membership_changes"] for r in m["reasons"]})
    if any(m["distance_m"] is not None and m["distance_m"] > 1e-9 for m in result["movements"]):
        result["causes"].append("recorded_coordinate_movement")
    if any(r["cause"] == "distance_threshold_crossing" for v in result["temporal"].values() for r in v["edge_readings"]):
        result["causes"].append("distance_threshold_crossing")
    result["comparison_status"] = "ok"
    return result


def build_diagnostics(case: dict, config: pn.NetworkConfig, replay: dict | None = None) -> dict:
    """Return both radii without new sampling, review writes or outcome-derived inputs."""
    replay = replay or pn.build_replay(case, config)
    frames = [diagnose_frame(case, replay["frames"], i, config.include_estimated, config.centre_role)
              for i in range(len(replay["frames"]))]
    return {"version": VERSION, "case_id": case["case_id"], "layer": config.layer,
            "include_estimated": config.include_estimated, "centre": config.centre_role,
            "lookback_seconds": LOOKBACK_SECONDS, "frames": frames, "frame_count": len(frames),
            "input_sha256": digest({"frames": case["frames"], "roles": case["assessment"]["roles"],
                "side": case["side"], "layer": config.layer, "estimated": config.include_estimated,
                "centre": config.centre_role, "version": VERSION}),
            "review_status": "pending", "training": False, "public_upload": False,
            "is_tactical_causal_attribution": False}
