"""Fixed spatial partitions and hypothetical lane exclusion, never minimum-cut choices."""
from __future__ import annotations

from dataclasses import asdict, dataclass
import math

import networkx as nx

from . import passing_structure, reception_network


@dataclass(frozen=True)
class PartitionConfig:
    """Metre-based exploratory display settings independent of prediction parameters."""

    version: str = "partition-network-display-v1"
    grouping: str = "local"
    group_radius_m: float = 15.0
    edge_length_m: float = 20.0
    thresholds_m: tuple[float, ...] = (0.5, 2.0)

    def validate(self) -> None:
        """Accept declared display choices only; no implicit parameter fitting."""
        radii = {"local": (15., 20.), "goal": (30., 40., 50.)}
        if self.grouping not in radii or self.group_radius_m not in radii[self.grouping]:
            raise ValueError("Invalid partition or grouping radius")
        if self.edge_length_m not in (15., 20.) or self.thresholds_m != (0.5, 2.0):
            raise ValueError("Invalid edge length or proximity thresholds")


def partition_graph(nodes: list[dict], root_id: str, team: str, centre: list[float],
                    config: PartitionConfig) -> dict:
    """Compare three nested graphs without changing positions or cropping either group."""
    config.validate()
    people = sorted((p for p in nodes if p["team"] == team), key=lambda p: p["id"])
    opponents = sorted((p for p in nodes if p["team"] != team), key=lambda p: p["id"])
    group_a = {p["id"] for p in people if math.dist(centre, [p["x"], p["y"]]) <= config.group_radius_m}
    group_b = {p["id"] for p in people}-group_a
    graph = nx.Graph(); graph.add_nodes_from(p["id"] for p in people)
    edges = []
    for index, a in enumerate(people):
        for b in people[index+1:]:
            start, end = [a["x"], a["y"]], [b["x"], b["y"]]
            length = math.dist(start, end)
            if length > config.edge_length_m:
                continue
            readings = [reception_network.proximity(start, end, [d]) for d in opponents]
            readings = [r for r in readings if r is not None]
            nearest = min(readings, key=lambda r: (r["distance_m"], r["defender_id"]), default=None)
            interior = min((r for r in readings if r["region"] == "interior"),
                           key=lambda r: (r["distance_m"], r["defender_id"]), default=None)
            edge_id = "|".join((a["id"], b["id"]))
            edges.append({"id": edge_id, "source": a["id"], "target": b["id"],
                "start": start, "end": end, "distance_m": length,
                "crosses_partition": (a["id"] in group_a) != (b["id"] in group_a),
                "nearest_opponent": nearest, "nearest_interior": interior,
                "assessment_status": "degenerate_segment" if length <= 1e-6 else
                                     "no_opponents" if not opponents else "observed_geometry_only"})
            graph.add_edge(a["id"], b["id"], id=edge_id)
    original_reachable = set(nx.node_connected_component(graph, root_id))
    variants = {}
    for key, threshold in (("original", None), ("0.5", .5), ("2", 2.)):
        excluded = {e["id"] for e in edges if threshold is not None and e["nearest_interior"] is not None
                    and e["nearest_interior"]["distance_m"] <= threshold}
        reduced = graph.copy()
        reduced.remove_edges_from((e["source"], e["target"]) for e in edges if e["id"] in excluded)
        reachable = set(nx.node_connected_component(reduced, root_id))
        bridges = sorted("|".join(sorted(edge)) for edge in nx.bridges(reduced))
        crossing = [e for e in edges if e["crosses_partition"]]
        variants[key] = {"threshold_m": threshold, "excluded_ids": sorted(excluded),
            "retained_crossing_ids": [e["id"] for e in crossing if e["id"] not in excluded],
            "excluded_crossing_ids": [e["id"] for e in crossing if e["id"] in excluded],
            "cut_size": sum(e["id"] not in excluded for e in crossing) if group_a and group_b else None,
            "retained_edge_count": reduced.number_of_edges(), "bridge_ids": bridges,
            "root_reachable_ids": sorted(reachable-{root_id}),
            "lost_reachable_ids": sorted(original_reachable-reachable)}
    return {"nodes": [p | {"group": "A" if p["id"] in group_a else "B"} for p in people],
            "opponents": opponents, "centre": centre, "edges": edges, "variants": variants,
            "group_a_ids": sorted(group_a), "group_b_ids": sorted(group_b),
            "partition_status": "ok" if group_a and group_b else "empty_group",
            "is_minimum_cut": False, "scope": "all_valid_observed_teammates_including_goalkeeper"}


def partition_frame(case: dict, index: int, config: PartitionConfig = PartitionConfig()) -> dict:
    """Return native-frame geometry using existing historical control and direction provenance."""
    config.validate()
    base = reception_network.reception_frame(case, index)
    row = {k: base[k] for k in ("frame_index", "timestamp", "input_cutoff", "team", "carrier_id",
            "presser_id", "status", "quality", "local_status", "local_reason", "ball", "is_interpolated")}
    row.update({"version": config.version, "parameters": asdict(config), "graph": None,
                "direction_source": case.get("direction_source", "unknown"),
                "pitch": {"length_m": 105., "width_m": 68.},
                "input_sha256": passing_structure.digest({"native_input": base["input_sha256"],
                    "parameters": asdict(config), "direction": case.get("direction_source"),
                    "own_goal_x": case.get("own_goal_x")}),
                "limitations": ["Fixed-partition cut size is not a minimum cut or a pass score.",
                    "Exclusion is an exploratory interior-proximity rule, not an observed block.",
                    "Endpoint pressure is reported separately and never excludes an edge.",
                    "Retained edges are not guaranteed passes; missing defenders can conceal proximity."]})
    if row["status"] != "ok":
        return row
    root = next((p for p in base["nodes"] if p["id"] == row["carrier_id"]), None)
    if root is None:
        return row | {"status": "missing_root"}
    if config.grouping == "goal" and (case.get("own_goal_x") not in (0., 105.) or
            not case.get("direction_source") or case["direction_source"] == "unknown"):
        return row | {"status": "unknown_direction"}
    # Existing playback extracts are already rotated to attack +x, for either original team.
    centre = [105., 34.] if config.grouping == "goal" else [root["x"], root["y"]]
    row["graph"] = partition_graph(base["nodes"], root["id"], row["team"], centre, config)
    return row


def partition_chunk(case: dict, start: int, limit: int = 25,
                    config: PartitionConfig = PartitionConfig()) -> dict:
    """Keep every consecutive native frame, including failures, in bounded responses."""
    config.validate()
    if not 0 <= start < len(case["frames"]) or not 1 <= limit <= 25:
        raise ValueError("Invalid partition-network frame range")
    stop = min(start+limit, len(case["frames"]))
    return {"version": config.version, "parameters": asdict(config), "start": start, "stop": stop,
            "total_frames": len(case["frames"]), "next_start": stop if stop < len(case["frames"]) else None,
            "frames": [partition_frame(case, i, config) for i in range(start, stop)]}
