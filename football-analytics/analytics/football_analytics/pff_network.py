"""Read-only PFF local geometry, preserving native coordinates and identity breaks."""
from __future__ import annotations

from dataclasses import asdict, dataclass
import math

import networkx as nx

from .passing_structure import digest, segment_distance, team_structure
from .coordinate_cadence import diagnose_frames, configuration
from .bridge_scope import compare_scopes

VERSION = "pff-local-network-v3-bridge-scopes"
SOURCE_RUN = "20261021-pff-local-admission-v1"
RUN = "20261021-pff-network-local-v1"
CASE_IDS = ("pff-3813-10", "pff-3819-6", "pff-3827-8", "pff-3813-8")


@dataclass(frozen=True)
class NetworkConfig:
    """Display-only choices; distances are metres and native time is seconds."""

    radius_m: int = 15
    layer: str = "raw"
    include_estimated: bool = False
    centre_role: str = "carrier"
    max_gap_seconds: float = 0.1
    player_jump_mps: float = 12.0

    def validate(self) -> None:
        """Reject undeclared display variants and accidental model tuning."""
        if self.radius_m not in (15, 20) or self.layer not in ("raw", "smooth"):
            raise ValueError("Unsupported radius or coordinate layer")
        if self.centre_role not in ("carrier", "offball"):
            raise ValueError("Unsupported network centre")


def point(value: object) -> bool:
    """Accept finite provider XY without clipping out-of-pitch observations."""
    return isinstance(value, (list, tuple)) and len(value) == 2 and all(
        isinstance(x, (int, float)) and math.isfinite(x) for x in value)


def visibility(player: dict, layer: str) -> str:
    """Keep layer-specific supplier visibility rather than inferring it from XY."""
    return player.get("visibility" if layer == "raw" else "smooth_visibility", "UNKNOWN")


def clock_break(previous: dict, current: dict, config: NetworkConfig) -> bool:
    """Treat duplicate, reversed, skipped and cross-period records as discontinuities."""
    dt = current["time"] - previous["time"]
    return (current["period"] != previous["period"] or not 0 < dt <= config.max_gap_seconds
            or current["frame"] - previous["frame"] != 1)


def trail_break(previous: dict, current: dict, player_id: str, config: NetworkConfig) -> str | None:
    """Never join estimated, missing, identity-changing or jumping player positions."""
    if clock_break(previous, current, config):
        return "clock_or_frame_gap"
    a, b = previous["players"].get(player_id), current["players"].get(player_id)
    if not a or not b or not a.get("player_id") or a.get("player_id") != b.get("player_id"):
        return "identity_or_position_missing"
    if not point(a.get(config.layer)) or not point(b.get(config.layer)):
        return "position_missing"
    if visibility(a, config.layer) != "VISIBLE" or visibility(b, config.layer) != "VISIBLE":
        return "nonvisible_position"
    dt = current["time"] - previous["time"]
    # Even in the smoothed view, a raw jump remains an explicit break.
    layers = {"raw", config.layer}
    if any(point(a.get(k)) and point(b.get(k)) and
           math.dist(a[k], b[k]) / dt > config.player_jump_mps for k in layers):
        return "coordinate_jump"
    return None


def lane_reading(start: list, end: list, defender: dict) -> dict | None:
    """Reuse continuous point-to-segment distance and retain endpoint context."""
    clearance, interior = segment_distance(start, end, [defender["x"], defender["y"]])
    if clearance is None:
        return None
    delta = [end[i] - start[i] for i in range(2)]
    raw_u = sum((defender[k] - start[i]) * delta[i] for i, k in enumerate(("x", "y"))) / sum(v*v for v in delta)
    u = min(1., max(0., raw_u))
    return {"defender_id": defender["id"], "distance_m": clearance,
            "interior_distance_m": interior, "projection": [start[i]+u*delta[i] for i in range(2)],
            "region": "start_endpoint" if raw_u <= 0 else "end_endpoint" if raw_u >= 1 else "interior",
            "visibility": defender["visibility"]}


def frame_geometry(case: dict, index: int, config: NetworkConfig, diagnostics: dict | None = None) -> dict:
    """Build a two-hop observed graph and readings using only this frame and its past."""
    config.validate()
    f = case["frames"][index]
    roles = case["assessment"]["roles"]
    if diagnostics is None:
        diagnostics = diagnose_frames(case["frames"][:index+1], config.layer,
                                      config.player_jump_mps, config.max_gap_seconds)[-1]
    warnings = []
    breaks = {}
    for role in ("carrier", "offball", "defender"):
        data = diagnostics.get(roles[role], {})
        breaks[role] = (data.get("raw", {}).get("break_reason") or
                        data.get("selected", {}).get("break_reason"))
    if any(d["raw"]["suspected_jump"] or d["selected"]["suspected_jump"] for d in diagnostics.values()):
        warnings.append("coordinate_jump")
    quality_excluded = sorted(k for k, d in diagnostics.items() if d["excluded_for_quality"])
    if index and clock_break(case["frames"][index-1], f, config):
        warnings.append("clock_or_frame_gap")
    if f.get("duplicate_id_count") or f.get("missing_id_count"):
        warnings.append("identity_ambiguous")
    people = [{"id": k, "player_id": p.get("player_id"), "name": p.get("name"),
               "shirt": p.get("shirt"), "team": p["side"], "x": p[config.layer][0],
               "y": p[config.layer][1], "visibility": visibility(p, config.layer)}
              for k, p in sorted(f["players"].items()) if point(p.get(config.layer))]
    eligible = [p for p in people if p["id"] not in quality_excluded and (p["visibility"] == "VISIBLE" or
                (config.include_estimated and p["visibility"] == "ESTIMATED"))]
    by_id = {p["id"]: p for p in eligible}
    root_id = roles[config.centre_role]
    root = by_id.get(root_id)
    blocking = (root_id in quality_excluded or "clock_or_frame_gap" in warnings or "identity_ambiguous" in warnings)
    origin_known = f["time"] >= roles["origin_time"]
    row = {"frame_index": index, "time": f["time"], "clock": f.get("clock"),
           "native_frame": f["frame"], "period": f["period"], "players": people,
           "ball": f.get("ball" if config.layer == "raw" else "ball_smooth"),
           "breaks": breaks, "warnings": warnings, "graph": None, "lane": None,
           "pair_distance_m": None, "carrier_ball_distance_m": None,
           "visible_player_count": sum(p["visibility"] == "VISIBLE" for p in people),
           "estimated_player_count": sum(p["visibility"] == "ESTIMATED" for p in people),
           "origin_available": origin_known, "is_interpolated": False,
           "coordinate_diagnostics": diagnostics, "quality_excluded_ids": quality_excluded,
           "status": "ok" if root and origin_known and not blocking else
                     "before_role_selection" if not origin_known else
                     "quality_warning" if blocking else "root_unavailable"}
    # Roles are selected at origin_time. Earlier animation is context, not causal geometry.
    if row["status"] != "ok":
        return row
    mates = [p for p in eligible if p["team"] == case["side"]]
    opponents = [p for p in eligible if p["team"] != case["side"]]
    graph = nx.Graph()
    graph.add_nodes_from(p["id"] for p in mates)
    for i, a in enumerate(mates):
        for b in mates[i+1:]:
            distance = math.hypot(a["x"]-b["x"], a["y"]-b["y"])
            if 1e-9 < distance <= config.radius_m:
                graph.add_edge(a["id"], b["id"], distance_m=distance)
    depth = nx.single_source_shortest_path_length(graph, root_id, cutoff=2)
    local = graph.subgraph(depth).copy()
    bridge_ids = sorted("|".join(sorted(e)) for e in nx.bridges(local))
    scopes = compare_scopes(graph, root_id)
    edges = []
    for a, b, values in sorted(graph.edges(data=True)):
        a, b = sorted((a, b))
        start, end = [by_id[a]["x"], by_id[a]["y"]], [by_id[b]["x"], by_id[b]["y"]]
        readings = [lane_reading(start, end, d) for d in opponents]
        readings = [r for r in readings if r is not None]
        key = "|".join((a, b))
        edges.append({"id": key, "source": a, "target": b, **values,
                      "bridge": key in bridge_ids, "direct": root_id in (a, b),
                      "full_bridge": key in scopes["full_bridge_ids"],
                      "local_bridge": key in bridge_ids, "local_only_bridge": key in scopes["local_only_bridge_ids"],
                      "uses_estimated": any(by_id[k]["visibility"] != "VISIBLE" for k in (a, b)),
                      "nearest_opponent": min(readings, key=lambda r: (r["distance_m"], r["defender_id"]), default=None)})
    local_people = [p | {"depth": depth[p["id"]]} for p in mates if p["id"] in depth]
    row["graph"] = {"root_id": root_id, "nodes": local_people,
                    "edges": [e for e in edges if e["id"] in scopes["local_edge_ids"]], "bridge_ids": bridge_ids,
                    "full_nodes": [p | {"depth": depth.get(p["id"])} for p in mates],
                    "full_edges": edges, "bridge_scopes": scopes,
                    "legacy_bridge_scope": "two_hop_induced_subgraph",
                    "direct_count": sum(d == 1 for d in depth.values()),
                    "second_count": sum(d == 2 for d in depth.values()),
                    "critical_radius_m": team_structure(local_people, config.radius_m)["radius_m"],
                    "scope": "two_hop_provider_visible_subgraph" if not config.include_estimated else "two_hop_including_estimates_comparison",
                    "is_minimum_cut": False, "excluded_by_opponent_proximity": 0}
    offball, defender, carrier = (by_id.get(roles[k]) for k in ("offball", "defender", "carrier"))
    if offball and defender:
        row["pair_distance_m"] = math.hypot(offball["x"]-defender["x"], offball["y"]-defender["y"])
    ball = row["ball"]
    ball_eligible = "__ball__" not in quality_excluded and ball and point(ball.get("xy")) and (ball.get("visibility") == "VISIBLE" or
                    (config.include_estimated and ball.get("visibility") == "ESTIMATED"))
    if ball_eligible and carrier:
        row["carrier_ball_distance_m"] = math.dist(ball["xy"], [carrier["x"], carrier["y"]])
    if ball_eligible and offball:
        end = [offball["x"], offball["y"]]
        readings = [lane_reading(ball["xy"], end, d) for d in opponents]
        readings = [r for r in readings if r is not None]
        row["lane"] = {"start": ball["xy"], "end": end, "hypothetical": True,
                       "fixed_defender": lane_reading(ball["xy"], end, defender) if defender else None,
                       "nearest_opponent": min(readings, key=lambda r: (r["distance_m"], r["defender_id"]), default=None)}
    return row


def build_replay(case: dict, config: NetworkConfig) -> dict:
    """Preserve all native frames, retaining warnings instead of smoothing or sampling."""
    config.validate()
    diagnostics = diagnose_frames(case["frames"], config.layer, config.player_jump_mps, config.max_gap_seconds)
    frames = [frame_geometry(case, i, config, diagnostics[i]) for i in range(len(case["frames"]))]
    for i, row in enumerate(frames):
        row["change_status"] = "no_comparable_previous"
        row["added_edge_ids"], row["removed_edge_ids"] = [], []
        row["edge_changes"] = []
        row["change_categories"] = []
        if i:
            before = frames[i-1]
            old = {p["id"]: p for p in before["players"]}; new = {p["id"]: p for p in row["players"]}
            if any(k not in old or k not in new or old[k]["player_id"] != new[k]["player_id"] or
                   old[k]["visibility"] != new[k]["visibility"] for k in old.keys() | new.keys()):
                row["change_categories"].append("visibility_or_identity_change")
            if row["quality_excluded_ids"] != before["quality_excluded_ids"] or row["status"] == "quality_warning":
                row["change_categories"].append("data_quality_change")
        if i and row["graph"] and frames[i-1]["graph"]:
            before = frames[i-1]
            old_nodes = {p["id"]: (p["player_id"], p["visibility"]) for p in before["players"]}
            new_nodes = {p["id"]: (p["player_id"], p["visibility"]) for p in row["players"]}
            row["change_status"] = "geometry_change" if old_nodes == new_nodes else "coverage_or_identity_change"
            a, b = {e["id"] for e in before["graph"]["edges"]}, {e["id"] for e in row["graph"]["edges"]}
            row["added_edge_ids"], row["removed_edge_ids"] = sorted(b-a), sorted(a-b)
            for edge in sorted(a ^ b):
                ids = edge.split('|'); causes=[]
                distances=[]
                for people in (old, new):
                    distances.append(math.hypot(people[ids[0]]["x"]-people[ids[1]]["x"],people[ids[0]]["y"]-people[ids[1]]["y"])
                        if all(k in people for k in ids) else None)
                if any(k not in old or k not in new or old[k]["visibility"] != new[k]["visibility"] or
                       old[k]["player_id"] != new[k]["player_id"] for k in ids): causes.append("visibility_or_identity_change")
                if any(k in set(row["quality_excluded_ids"]) ^ set(before["quality_excluded_ids"]) for k in ids):
                    causes.append("data_quality_change")
                if all(d is not None for d in distances) and (0 < distances[0] <= config.radius_m) != (0 < distances[1] <= config.radius_m):
                    causes.append("distance_threshold_crossing")
                if not causes: causes.append("two_hop_scope_change")
                row["edge_changes"].append(dict(edge_id=edge,change="added" if edge in b else "removed",
                    before_distance_m=distances[0],after_distance_m=distances[1],radius_m=config.radius_m,causes=causes))
                row["change_categories"].extend(causes)
            row["change_categories"] = sorted(set(row["change_categories"]))
    return {"version": VERSION, "source_run": SOURCE_RUN, "case_id": case["case_id"],
            "parameters": asdict(config), "frames": frames, "frame_count": len(frames),
            "cadence_policy": configuration(),
            "input_sha256": digest({"frames": case["frames"], "roles": case["assessment"]["roles"], "config": asdict(config)}),
            "review_status": "pending", "training": False, "public": False,
            "limitations": ["Local visible graph only; unknown opponents may reduce true clearance.",
                "Full-eligible and two-hop bridges are reported separately; neither proves a tactical weak point.",
                "Proximity is not an observed block; reachable is not a guaranteed pass.",
                "Fixed near-ball and opponent roles are not confirmed possession or marking.",
                "No interpolation, training, automatic review, or causal attribution."]}
