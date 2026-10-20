"""Deterministic observed passing structure; no pass ranking or counterfactual claims."""
from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
import math

import networkx as nx

from .pressing_dynamics import current_geometry


@dataclass(frozen=True)
class StructureConfig:
    """Metre-based display diagnostics, independent of frozen prediction parameters."""

    version: str = "passing-structure-v1"
    length_m: float = 105.0
    width_m: float = 68.0
    display_radius_m: float = 20.0
    lane_near_m: float = 1.5
    receiver_near_m: float = 2.0
    history_seconds: float = 1.0
    maximum_gap_seconds: float = 0.08000001
    chunk_size: int = 25


CONFIG = StructureConfig()


def digest(value: object) -> str:
    """Hash strict canonical values, excluding future outcomes by construction."""
    def canonical(item: object) -> object:
        """Retain invalid-number identity for hashing without emitting non-JSON NaN values."""
        if isinstance(item, float) and not math.isfinite(item):
            return {"invalid_number": str(item)}
        if isinstance(item, dict):
            return {k: canonical(v) for k, v in item.items()}
        if isinstance(item, (list, tuple)):
            return [canonical(v) for v in item]
        return item
    return hashlib.sha256(json.dumps(canonical(value), sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def valid_point(p: list | tuple, config: StructureConfig = CONFIG) -> bool:
    """Reject invalid/out-of-pitch points rather than clipping observations."""
    return (len(p) == 2 and all(isinstance(v, (float, int)) and math.isfinite(v) for v in p)
            and 0 <= p[0] <= config.length_m and 0 <= p[1] <= config.width_m)


def segment_distance(a: list, b: list, d: list) -> tuple[float | None, float | None]:
    """Return continuous segment clearance and legacy interior-only clearance, in metres."""
    dx, dy = b[0]-a[0], b[1]-a[1]
    norm = dx*dx+dy*dy
    if norm <= 1e-12:
        return None, None
    raw = ((d[0]-a[0])*dx+(d[1]-a[1])*dy)/norm
    u = max(0.0, min(1.0, raw))
    clearance = math.hypot(d[0]-a[0]-u*dx, d[1]-a[1]-u*dy)
    return clearance, clearance if 0 < raw < 1 else None


def team_structure(players: list[dict], radius_m: float = 20.0) -> dict:
    """Compute exact Euclidean MST and finite-radius components with deterministic ties."""
    graph = nx.Graph()
    people = sorted(players, key=lambda p: p["id"])
    graph.add_nodes_from(p["id"] for p in people)
    for i, a in enumerate(people):
        for b in people[i+1:]:
            graph.add_edge(a["id"], b["id"], weight=math.hypot(a["x"]-b["x"], a["y"]-b["y"]))
    n = len(people)
    if n < 2:
        return {"status": "insufficient_players", "node_count": n, "radius_m": None, "mst": [], "components": [],
                "depth_m": None, "width_m": None, "centroid_rms_m": None}
    tree = nx.minimum_spanning_tree(graph, algorithm="kruskal")
    radius = max(e["weight"] for _, _, e in tree.edges(data=True))
    edges = [{"source": a, "target": b, "distance_m": e["weight"],
              "bottleneck": math.isclose(e["weight"], radius, rel_tol=0, abs_tol=1e-9)}
             for a, b, e in tree.edges(data=True)]
    near = nx.Graph(); near.add_nodes_from(graph.nodes)
    near.add_edges_from((a, b) for a, b, e in graph.edges(data=True) if e["weight"] <= radius_m)
    components = sorted((sorted(c) for c in nx.connected_components(near)), key=lambda c: c[0])
    cx, cy = sum(p["x"] for p in people)/n, sum(p["y"] for p in people)/n
    return {"status": "ok", "node_count": n, "radius_m": radius, "mst": edges, "components": components,
            "display_radius_m": radius_m, "depth_m": max(p["x"] for p in people)-min(p["x"] for p in people),
            "width_m": max(p["y"] for p in people)-min(p["y"] for p in people),
            "centroid_rms_m": math.sqrt(sum((p["x"]-cx)**2+(p["y"]-cy)**2 for p in people)/n)}


def frame_structure(case: dict, index: int, config: StructureConfig = CONFIG) -> dict:
    """Use one native frame and causal control gate, never future labels or paths."""
    f = case["frames"][index]
    result = {"version": config.version, "frame_index": index, "timestamp": f["timestamp"],
              "input_cutoff": f["timestamp"], "team": case["team"], "carrier_id": case["player_id"],
              "presser_id": case["defender_id"], "status": "ok", "is_interpolated": False,
              "structure": None, "nodes": [], "local_status": "unavailable", "lanes": [],
              "parameters": asdict(config), "quality": {"expected_team_count": 11, "keeper_handling": "included_roles_unknown",
              "provider_detection_flags": "unavailable", "provider_smoothing": "unknown",
              "coordinate_source": "frozen_metrica_tracking_extract", "units": "metres"}}
    people = f.get("players", [])
    ids = [p.get("id") for p in people]
    if any(not isinstance(i, str) or not i for i in ids) or len(ids) != len(set(ids)):
        return result | {"status": "invalid_identity", "local_reason": "invalid_identity"}
    valid = sorted((p for p in people if valid_point([p.get("x"), p.get("y")], config)), key=lambda p: p["id"])
    mates = [p for p in valid if p["team"] == case["team"]]
    opponents = [p for p in valid if p["team"] != case["team"]]
    result["nodes"] = [{k: p[k] for k in ("id", "team", "x", "y")} for p in valid]
    result["quality"].update({"team_count": len(mates), "opponent_count": len(opponents),
                              "invalid_position_count": len(people)-len(valid),
                              "complete_team": len(mates) == 11, "observed_subgraph_only": len(mates) != 11})
    result["structure"] = team_structure(mates, config.display_radius_m)
    if index and (f["timestamp"] <= case["frames"][index-1]["timestamp"] or
                  f["timestamp"]-case["frames"][index-1]["timestamp"] > config.maximum_gap_seconds):
        return result | {"status": "time_gap", "local_reason": "time_gap"}
    if result["quality"]["invalid_position_count"] or not opponents:
        return result | {"local_reason": "incomplete_positions"}
    gate = current_geometry(case, index)
    result["control_proxy"] = gate["control_proxy"]
    if gate["status"] != "ok":
        return result | {"local_reason": gate["reason_code"]}
    ball = f.get("ball")
    if not isinstance(ball, list) or not valid_point(ball, config):
        return result | {"local_reason": "missing_ball"}
    for receiver in mates:
        if receiver["id"] == case["player_id"]:
            continue
        end = [receiver["x"], receiver["y"]]
        measures = [(d["id"], *segment_distance(ball, end, [d["x"], d["y"]])) for d in opponents]
        measures = [r for r in measures if r[1] is not None]
        if not measures:
            continue
        nearest = min(measures, key=lambda r: (r[1], r[0]))
        legacy = [r[2] for r in measures if r[2] is not None]
        endpoint = min((math.dist(end, [d["x"], d["y"]]), d["id"]) for d in opponents)
        presser = next((r[1] for r in measures if r[0] == case["defender_id"]), None)
        result["lanes"].append({"receiver_id": receiver["id"], "start": ball, "end": end,
            "length_m": math.dist(ball, end), "clearance_m": nearest[1], "nearest_defender_id": nearest[0],
            "receiver_clearance_m": endpoint[0], "presser_clearance_m": presser,
            "near_lane": nearest[1] <= config.lane_near_m, "near_receiver": endpoint[0] <= config.receiver_near_m,
            "legacy_interior_clearance_m": min(legacy) if legacy else None,
            "delta_x_m": end[0]-ball[0],
            "delta_center_m": abs(ball[1]-config.width_m/2)-abs(end[1]-config.width_m/2)})
    result["local_status"] = "ok"
    result["local_reason"] = None
    return result


def diagnostic_frame(case: dict, index: int, config: StructureConfig = CONFIG,
                     cache: dict[int, dict] | None = None) -> dict:
    """Add one-second same-identity changes only over fully eligible historical observations."""
    cache = {} if cache is None else cache
    def get(i: int) -> dict:
        """Cache frame-local computation only within this request and immutable case."""
        if i not in cache:
            cache[i] = frame_structure(case, i, config)
        return cache[i]
    row = get(index) | {"lanes": [dict(l) for l in get(index)["lanes"]]}
    row["history_status"] = "insufficient_history"
    row["history_seconds"] = None
    target = row["timestamp"]-config.history_seconds
    indices = [i for i in range(index) if abs(case["frames"][i]["timestamp"]-target) < .021]
    previous = None
    if indices:
        previous_index = min(indices, key=lambda i: (abs(case["frames"][i]["timestamp"]-target), i))
        history = [get(i) for i in range(previous_index, index+1)]
        same_ids = all([p["id"] for p in r["nodes"]] == [p["id"] for p in row["nodes"]] for r in history)
        if same_ids and all(r["local_status"] == "ok" and r["status"] == "ok" for r in history):
            previous = {l["receiver_id"]: l for l in history[0]["lanes"]}
            row["history_seconds"] = row["timestamp"]-history[0]["timestamp"]
            row["history_status"] = "ok"
        else:
            row["history_status"] = "interrupted_or_ambiguous"
    for lane in row["lanes"]:
        before = previous.get(lane["receiver_id"]) if previous else None
        lane["clearance_change_m"] = lane["clearance_m"]-before["clearance_m"] if before else None
        lane["presser_change_m"] = (lane["presser_clearance_m"]-before["presser_clearance_m"]
                                   if before and before["presser_clearance_m"] is not None and lane["presser_clearance_m"] is not None else None)
    row["input_sha256"] = digest({"frames": case["frames"][:index+1],
        "team": case["team"], "carrier_id": case["player_id"], "presser_id": case["defender_id"], "config": asdict(config)})
    return row


def structure_chunk(case: dict, start: int, limit: int = 25) -> dict:
    """Return consecutive frames, preserving failures and native clocks."""
    if not 0 <= start < len(case["frames"]) or not 1 <= limit <= CONFIG.chunk_size:
        raise ValueError("Invalid structure frame range")
    stop = min(start+limit, len(case["frames"]))
    cache: dict[int, dict] = {}
    return {"version": CONFIG.version, "start": start, "stop": stop, "total_frames": len(case["frames"]),
            "next_start": stop if stop < len(case["frames"]) else None,
            "frames": [diagnostic_frame(case, i, cache=cache) for i in range(start, stop)]}
