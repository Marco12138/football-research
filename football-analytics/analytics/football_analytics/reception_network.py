"""Two-hop teammate geometry, with bridges checked against the complete observed graph."""
from __future__ import annotations

from dataclasses import asdict, dataclass
import math

import networkx as nx

from . import passing_structure
from .bridge_scope import compare_scopes


@dataclass(frozen=True)
class ReceptionConfig:
    """Exploratory display thresholds in metres, not pass-probability parameters."""

    version: str = "local-reception-network-v1"
    radii_m: tuple[float, ...] = (15.0, 20.0)
    maximum_hops: int = 2
    chunk_size: int = 25


CONFIG = ReceptionConfig()


def proximity(start: list[float], end: list[float], opponents: list[dict]) -> dict | None:
    """Measure a clamped segment and distinguish endpoint proximity from interior proximity."""
    dx, dy = end[0]-start[0], end[1]-start[1]
    norm = dx*dx+dy*dy
    if norm <= 1e-12 or not opponents:
        return None
    readings = []
    for defender in opponents:
        raw = ((defender["x"]-start[0])*dx+(defender["y"]-start[1])*dy)/norm
        u = min(1.0, max(0.0, raw))
        foot = [start[0]+u*dx, start[1]+u*dy]
        readings.append({"defender_id": defender["id"], "distance_m": math.dist(foot, [defender["x"], defender["y"]]),
                         "raw_projection": raw, "closest_point": foot,
                         "region": "start_endpoint" if raw <= 0 else "end_endpoint" if raw >= 1 else "interior"})
    return min(readings, key=lambda r: (r["distance_m"], r["defender_id"]))


def radius_network(nodes: list[dict], root_id: str, team: str, radius_m: float) -> dict:
    """Build a current-position radius graph, then expose two hops without inventing cut edges."""
    if radius_m not in CONFIG.radii_m:
        raise ValueError("Reception radius must be 15 or 20 metres")
    mates = sorted((p for p in nodes if p["team"] == team), key=lambda p: p["id"])
    opponents = [p for p in nodes if p["team"] != team]
    people = {p["id"]: p for p in mates}
    empty = {"radius_m": radius_m, "nodes": [], "edges": [], "direct_ids": [], "second_ids": [],
             "bridge_count": 0, "graph_scope": "all_observed_teammates_including_goalkeeper"}
    if root_id not in people:
        return empty | {"status": "missing_root"}
    graph = nx.Graph()
    graph.add_nodes_from(people)
    for i, a in enumerate(mates):
        for b in mates[i+1:]:
            distance = math.hypot(a["x"]-b["x"], a["y"]-b["y"])
            if distance <= radius_m:
                graph.add_edge(a["id"], b["id"], distance_m=distance)
    hops = dict(nx.single_source_shortest_path_length(graph, root_id, cutoff=CONFIG.maximum_hops))
    component = set(nx.node_connected_component(graph, root_id))
    bridges = {frozenset(edge) for edge in nx.bridges(graph)}
    edges = []
    for a, b, attr in graph.edges(data=True):
        if a not in hops or b not in hops:
            continue
        # Orient display labels outward; graph connectivity remains undirected.
        a, b = sorted((a, b), key=lambda pid: (hops[pid], pid))
        bridge = frozenset((a, b)) in bridges
        cut_off = []
        if bridge:
            reduced = graph.copy()
            reduced.remove_edge(a, b)
            cut_off = sorted(component-set(nx.node_connected_component(reduced, root_id)))
        start, end = [people[a]["x"], people[a]["y"]], [people[b]["x"], people[b]["y"]]
        edges.append({"id": "|".join(sorted((a, b))), "source": a, "target": b, **attr,
                      "is_bridge": bridge, "cut_off_ids": cut_off, "start": start, "end": end,
                      "nearest_opponent": proximity(start, end, opponents)})
    edges.sort(key=lambda e: (hops[e["source"]], e["source"], hops[e["target"]], e["target"]))
    return empty | {"status": "ok", "nodes": [people[pid] | {"hop": hops[pid]} for pid in sorted(hops)],
                    "bridge_scopes": compare_scopes(graph, root_id),
                    "edges": edges, "direct_ids": sorted(p for p, h in hops.items() if h == 1),
                    "second_ids": sorted(p for p, h in hops.items() if h == 2),
                    "bridge_count": sum(e["is_bridge"] for e in edges),
                    "full_node_count": len(mates), "full_edge_count": graph.number_of_edges(),
                    "root_component_count": len(component), "outside_two_hops_count": len(component)-len(hops),
                    "unreachable_ids": sorted(set(people)-component)}


def reception_frame(case: dict, index: int) -> dict:
    """Return both radii at the same native time; future outcomes never enter this diagnostic."""
    original = passing_structure.frame_structure(case, index)
    row = {k: original[k] for k in ("frame_index", "timestamp", "input_cutoff", "team", "carrier_id",
                                   "presser_id", "status", "quality", "local_status", "nodes")}
    row.update({"version": CONFIG.version, "parameters": asdict(CONFIG), "is_interpolated": False,
                "local_reason": original.get("local_reason"), "networks": {}, "ball_lanes": [],
                "limitations": ["Geometric connections are not observed passes or success predictions.",
                                "Opponent proximity does not remove graph edges or establish a blocked pass.",
                                "Bridges are conditional on radius and observed players, not tactical value."]})
    ball = case["frames"][index].get("ball")
    row["ball"] = ball if isinstance(ball, list) and passing_structure.valid_point(ball) else None
    row["input_sha256"] = passing_structure.digest({"frames": case["frames"][:index+1], "team": case["team"],
        "root": case["player_id"], "presser": case["defender_id"], "parameters": asdict(CONFIG)})
    if original["status"] != "ok":
        return row
    opponents = [p for p in original["nodes"] if p["team"] != case["team"]]
    row["ball_lanes"] = [lane | {"nearest_opponent": proximity(lane["start"], lane["end"], opponents)}
                         for lane in original["lanes"]]
    row["networks"] = {str(int(radius)): radius_network(original["nodes"], case["player_id"], case["team"], radius)
                       for radius in CONFIG.radii_m}
    if any(n["status"] == "missing_root" for n in row["networks"].values()):
        row["status"] = "missing_root"
    return row


def reception_chunk(case: dict, start: int, limit: int = 25) -> dict:
    """Keep every native frame and retain unavailable frames in a bounded response."""
    if not 0 <= start < len(case["frames"]) or not 1 <= limit <= CONFIG.chunk_size:
        raise ValueError("Invalid reception-network frame range")
    stop = min(start+limit, len(case["frames"]))
    return {"version": CONFIG.version, "start": start, "stop": stop, "total_frames": len(case["frames"]),
            "next_start": stop if stop < len(case["frames"]) else None,
            "frames": [reception_frame(case, i) for i in range(start, stop)]}
