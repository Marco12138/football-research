"""Retrospective actual-pair topology; never a pass choice or blockage predictor."""
from __future__ import annotations

from dataclasses import asdict
import hashlib
import math
from pathlib import Path

import networkx as nx

from . import lane_evidence, partition_network, passing_structure, reception_network

VERSION = "pass-network-comparison-v1"
CASE_IDS = ("81f26dd0c73b35ecfbf8", "5ad41431ee0760790fb6", "1b40e8895a7d08f3e750")
MAX_PATH_EDGES = 3
DISPLAY_PATHS = 5


def pair_topology(graph: dict, source: str, target: str | None, rule: str) -> dict:
    """Query observed identities after building a receiver-independent graph."""
    variant = graph["variants"][rule]
    nodes = {n["id"]: n for n in graph["nodes"]}
    result = {"status": "unknown_receiver", "rule": rule, "pair": None,
              "edge_present": None, "edge_retained": None, "is_bridge": None,
              "crosses_partition": None, "sole_crossing_edge": None,
              "crossing_count": variant["cut_size"], "edge_connectivity": None,
              "alternative_exists": None, "shortest_alternative_hops": None,
              "bounded_path_count": 0, "paths": [], "paths_truncated": False}
    if target not in nodes or source not in nodes or target == source:
        return result | {"status": "missing_pair_identity"}
    start, end = ([nodes[k]["x"], nodes[k]["y"]] for k in (source, target))
    readings = [reception_network.proximity(start, end, [d]) for d in graph["opponents"]]
    readings = [r for r in readings if r is not None]
    closest = lambda rows: min(rows, key=lambda r: (r["distance_m"], r["defender_id"]), default=None)
    edge_id = "|".join(sorted((source, target)))
    edges = {e["id"]: e for e in graph["edges"]}
    pair = {"id": edge_id, "source": source, "target": target, "start": start, "end": end,
            "distance_m": math.dist(start, end), "nearest_opponent": closest(readings),
            "nearest_interior": closest([r for r in readings if r["region"] == "interior"])}
    present = edge_id in edges
    retained = present and edge_id not in variant["excluded_ids"]
    g = nx.Graph(); g.add_nodes_from(sorted(nodes))
    g.add_edges_from((e["source"], e["target"]) for e in sorted(edges.values(), key=lambda e: e["id"])
                     if e["id"] not in variant["excluded_ids"])
    connectivity = nx.edge_connectivity(g, source, target)
    if retained:
        g.remove_edge(source, target)
    reachable = nx.has_path(g, source, target)
    routes = list(nx.all_simple_paths(g, source, target, cutoff=MAX_PATH_EDGES)) if reachable else []
    def path_length(path: list[str]) -> float:
        """Sum current-frame geometric edge lengths without inferring ball flight."""
        return sum(edges["|".join(sorted((a,b)))]["distance_m"] for a,b in zip(path,path[1:]))
    routes.sort(key=lambda p: (len(p), path_length(p), tuple(p)))
    paths = [{"node_ids": p, "hops": len(p)-1, "length_m": path_length(p),
              "legs": [edges["|".join(sorted((a,b)))] for a,b in zip(p,p[1:])]} for p in routes[:DISPLAY_PATHS]]
    crossing = (source in graph["group_a_ids"]) != (target in graph["group_a_ids"])
    return result | {"status": "retained" if retained else "rule_excluded" if present else "outside_edge_limit",
        "pair": pair, "edge_present": present, "edge_retained": retained,
        "is_bridge": edge_id in variant["bridge_ids"] if retained else None,
        "crosses_partition": crossing if variant["cut_size"] is not None else None,
        "sole_crossing_edge": bool(retained and crossing and variant["cut_size"] == 1) if variant["cut_size"] is not None else None,
        "edge_connectivity": connectivity, "alternative_exists": reachable,
        "shortest_alternative_hops": nx.shortest_path_length(g, source, target) if reachable else None,
        "bounded_path_count": len(routes), "paths": paths, "paths_truncated": len(routes)>DISPLAY_PATHS}


def pre_event_network(case: dict, evidence: dict, config: partition_network.PartitionConfig) -> dict:
    """Use the fixed strictly preceding native frame; retain unsupported comparisons."""
    pre = evidence.get("pre_action") or {}
    row = {"parameters": asdict(config), "frame_index": pre.get("frame_index"),
           "timestamp": pre.get("timestamp"), "status": evidence["status"], "variants": {}, "snapshot": None}
    if evidence["status"] != "comparable":
        return row
    frame = partition_network.partition_frame(case, pre["frame_index"], config)
    row.update({"status": frame["status"], "geometry_input_sha256": frame["input_sha256"]})
    if frame["status"] != "ok" or frame["local_status"] != "ok":
        return row | {"status": frame["local_reason"] or frame["status"]}
    graph = frame["graph"]
    row["snapshot"] = {"nodes": graph["nodes"], "opponents": graph["opponents"], "ball": frame["ball"],
                       "quality": frame["quality"], "partition_status": graph["partition_status"]}
    row["variants"] = {rule: pair_topology(graph, case["player_id"], evidence["receiver_id"], rule)
                       for rule in ("original", "0.5", "2")}
    return row


def compare_case(case: dict) -> dict:
    """Compare all declared settings after reveal, without changing source labels or judgments."""
    evidence = lane_evidence.compare_case(case)
    configurations = [partition_network.PartitionConfig(grouping=group, group_radius_m=radius, edge_length_m=length)
                      for group, radii in (("local", (15.,20.)), ("goal", (30.,40.,50.)))
                      for radius in radii for length in (15.,20.)]
    comparisons = [{"evidence": event, "networks": [pre_event_network(case, event, c) for c in configurations]}
                   for event in evidence["comparisons"]]
    modules = (__file__, lane_evidence.__file__, partition_network.__file__,
               reception_network.__file__, passing_structure.__file__)
    return {"version": VERSION, "case_id": case["case_id"], "source_run": case["run_id"],
            "match_id": case["match_id"], "revision": case["revision"], "carrier_id": case["player_id"],
            "presser_id": case["defender_id"], "source_sha256": passing_structure.digest(case),
            "implementation_sha256": hashlib.sha256(b"".join(Path(p).read_bytes() for p in modules)).hexdigest(),
            "comparisons": comparisons, "review_status": "pending_not_automatically_assessed",
            "path_policy": {"max_edges": MAX_PATH_EDGES, "display_limit": DISPLAY_PATHS,
                            "order": "hops_then_length_then_ids", "remove_actual_edge": True},
            "limitations": ["Post-reveal matching, not prediction or best-pass judgment.",
                "A bridge and a fixed-partition crossing are different quantities.",
                "Static alternative routes do not establish feasible future passing sequences.",
                "Player-centre segments differ from ball-to-receiver lane readings.",
                "Proximity and hypothetical exclusion do not demonstrate a block.",
                "No synchronized video; original ambiguity and unknown outcomes retained."]}
