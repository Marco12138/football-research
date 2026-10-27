"""Local, separated spatial diagnostics; no pass ranking or learned parameters."""
from __future__ import annotations

from dataclasses import asdict, dataclass
import math

import networkx as nx
import numpy as np

from . import pff_network as pn
from .passing_structure import digest

VERSION = "receiving-space-local-v1a"
RUN = "20261022-receiving-space-local-v1a"
CHUNK_SIZE = 8
CAPACITY_SCALE = 1_000_000


@dataclass(frozen=True)
class SpaceConfig:
    """Fixed illustrative assumptions, separate from every existing fitted model."""

    cell_m: float = 3.0
    reaction_seconds: float = 0.4
    speed_mps: float = 6.0
    clearance_cap_m: float = 10.0
    capacity_floor_m2: float = 0.001


def grid(length: float, width: float, config: SpaceConfig) -> dict:
    """Cover the measured pitch with equal cells and explicit actual spacing."""
    if not (math.isfinite(length) and math.isfinite(width) and 20 <= length <= 150 and 20 <= width <= 100):
        raise ValueError("Invalid pitch dimensions")
    nx_, ny = math.ceil(length/config.cell_m), math.ceil(width/config.cell_m)
    dx, dy = length/nx_, width/ny
    return {"nx": nx_, "ny": ny, "dx": dx, "dy": dy, "length": length, "width": width,
            "x": [-length/2 + (i+.5)*dx for i in range(nx_)],
            "y": [-width/2 + (j+.5)*dy for j in range(ny)]}


def nearest(points: np.ndarray, people: list[dict]) -> tuple[np.ndarray | None, list[str | None]]:
    """Return metric nearest distances and stable IDs, or explicit absence."""
    if not people:
        return None, [None]*len(points)
    distance = np.linalg.norm(points[:, None, :] - np.array([[p["x"], p["y"]] for p in people])[None, :, :], axis=2)
    indices = distance.argmin(axis=1)
    return distance[np.arange(len(points)), indices], [people[i]["id"] for i in indices]


def attack_sign(case: dict, period: int) -> int | None:
    """Use supplied start-side metadata only, never future median positions."""
    values = case["metadata"].get("home_team_start_left", [])
    if len(values) != 1 or not isinstance(values[0], bool) or period not in (1, 2):
        return None
    home_left = values[0] if period == 1 else not values[0]
    return (1 if home_left else -1) * (1 if case["side"] == "home" else -1)


def cut_graph(g: dict, clearance: np.ndarray, config: SpaceConfig) -> nx.Graph:
    """Build the declared undirected grid using geometric, not physical capacities."""
    graph = nx.Graph()
    graph.add_nodes_from(range(g["nx"]*g["ny"]))
    for j in range(g["ny"]):
        for i in range(g["nx"]):
            u = j*g["nx"]+i
            for v, face in ((u+1, g["dy"]) if i+1 < g["nx"] else (None, 0),
                            (u+g["nx"], g["dx"]) if j+1 < g["ny"] else (None, 0)):
                if v is not None:
                    capacity = config.capacity_floor_m2 + face*min(clearance[u], clearance[v], config.clearance_cap_m)
                    graph.add_edge(u, v, capacity=int(round(capacity*CAPACITY_SCALE)))
    return graph


def minimum_cut(g: dict, clearance: np.ndarray, ball: list[float], sign: int,
                config: SpaceConfig) -> dict:
    """Return an exact cut including terminal-isolating failures, not a defensive line."""
    if abs(ball[0]) > g["length"]/2 or abs(ball[1]) > g["width"]/2:
        return {"status": "ball_outside_pitch"}
    graph = cut_graph(g, clearance, config)
    ix = min(range(g["nx"]), key=lambda i: abs(g["x"][i]-ball[0]))
    iy = min(range(g["ny"]), key=lambda i: abs(g["y"][i]-ball[1]))
    source = iy*g["nx"]+ix
    targets = [j*g["nx"]+(g["nx"]-1 if sign == 1 else 0) for j, y in enumerate(g["y"]) if abs(y) <= 3.66]
    if source in targets:
        return {"status": "source_in_goal_terminal"}
    sink = len(graph)
    infinity = 1+sum(e["capacity"] for _, _, e in graph.edges(data=True))
    for target in targets:
        graph.add_edge(target, sink, capacity=infinity)
    value, (left, right) = nx.minimum_cut(graph, source, sink,
                                        flow_func=nx.algorithms.flow.shortest_augmenting_path)
    if source not in left or sink not in right:
        raise ArithmeticError("Invalid source-target partition")
    edges, segments = [], []
    for u, v, data in graph.edges(data=True):
        if (u in left) == (v in left):
            continue
        if sink in (u, v):
            raise ArithmeticError("Terminal capacity crossed")
        edges.append({"u": u, "v": v, "capacity": data["capacity"]/CAPACITY_SCALE,
                      "integer_capacity": data["capacity"]})
        ju, iu = divmod(u, g["nx"])
        jv, iv = divmod(v, g["nx"])
        if ju == jv:
            x = (g["x"][iu]+g["x"][iv])/2
            segments.append([[x, g["y"][ju]-g["dy"]/2], [x, g["y"][ju]+g["dy"]/2]])
        else:
            y = (g["y"][ju]+g["y"][jv])/2
            segments.append([[g["x"][iu]-g["dx"]/2, y], [g["x"][iu]+g["dx"]/2, y]])
    if sum(e["integer_capacity"] for e in edges) != value:
        raise ArithmeticError("Cut capacity does not match maximum flow")
    return {"status": "ok", "capacity_m2": value/CAPACITY_SCALE, "crossing_edges": edges,
            "segments": segments, "source_cell": source, "target_cells": targets,
            "source_partition_cells": len(left), "sink_partition_cells": len(right)-1,
            "terminal_local_cut": len(left) <= 4 or len(right)-1 <= len(targets)+4,
            "is_defensive_line": False, "algorithm": "networkx_shortest_augmenting_path",
            "capacity_cap_m": config.clearance_cap_m, "capacity_quantum_m2": 1/CAPACITY_SCALE,
            "cut_rounding_bound_m2": len(edges)*.5/CAPACITY_SCALE}


def space_frame(case: dict, frame: dict, include_estimated: bool = False,
                include_cut: bool = False, config: SpaceConfig = SpaceConfig()) -> dict:
    """Separate raw-frame openness, nominal arrival and provider support on one grid.

    The caller supplies a past-only quality-audited raw replay frame. Event labels
    and future positions never enter these readings. Frozen role selection is
    retrospective case selection, not a new prospective sampling protocol.
    """
    length, width = case["metadata"]["pitch_dimensions"][0]
    g = grid(length, width, config)
    points = np.array([(x, y) for y in g["y"] for x in g["x"]])
    people = sorted(frame["players"], key=lambda p: p["id"])
    excluded = set(frame["quality_excluded_ids"])
    context = [p for p in people if p["id"] not in excluded and p.get("player_id") and
               p["visibility"] in ("VISIBLE", "ESTIMATED")]
    eligible = [p for p in context if p["visibility"] == "VISIBLE" or include_estimated]
    opponents = [p for p in eligible if p["team"] != case["side"]]
    teammates = [p for p in eligible if p["team"] == case["side"] and
                 p["id"] != case["assessment"]["roles"]["carrier"]]
    context_opponents = [p for p in context if p["team"] != case["side"]]
    all_opponents = [p for p in people if p["team"] != case["side"]]
    roster = [{k: p[k] for k in ("id", "name", "shirt", "team", "visibility")} for p in people]
    roster_index = {p["id"]: i for i, p in enumerate(people)}
    support_distance, support_id = nearest(points, context_opponents)
    by_id = {p["id"]: p for p in people}
    support = [0 if key and by_id[key]["visibility"] == "VISIBLE" else 1 if key else 2 for key in support_id]
    support_counts = {"visible_opponents": sum(p["visibility"] == "VISIBLE" for p in context_opponents),
                      "estimated_opponents": sum(p["visibility"] == "ESTIMATED" for p in context_opponents),
                      "quality_excluded_ids": sorted(excluded), "listed_opponents": len(all_opponents),
                      "eligible_receivers": len(teammates),
                      "unknown_or_missing_opponents_at_least": max(0, 11-len(context_opponents)),
                      "is_camera_footprint": False, "complete_truth": False}
    row = {"frame_index": frame["frame_index"], "native_frame": frame["native_frame"],
           "time": frame["time"], "period": frame["period"], "status": frame["status"],
           "grid": g, "roster": roster, "support": support, "support_counts": support_counts,
           "support_nearest_index": [roster_index.get(k, -1) for k in support_id],
           "clearance_m": None, "arrival_seconds": None, "defender_seconds": None,
           "arrival_margin_seconds": None, "receiver_index": None, "opponent_index": None,
           "minimum_cut": {"status": "not_requested"}, "is_interpolated": False,
           "coordinate_layer": "raw", "include_estimated": include_estimated,
           "input_sha256": digest({"frame": frame, "side": case["side"],
               "roles": case["assessment"]["roles"], "sign": attack_sign(case, frame["period"]),
               "config": asdict(config), "estimated": include_estimated})}
    if frame["status"] != "ok":
        row["minimum_cut"] = {"status": "frame_unavailable"}
        return row
    clearance, defender_ids = nearest(points, opponents)
    receiver_distance, receiver_ids = nearest(points, teammates)

    def rounded(values: np.ndarray | None) -> list[float] | None:
        """Round output presentation only, after calculations and cut construction."""
        return np.round(values, 4).tolist() if values is not None else None

    arrival = config.reaction_seconds + receiver_distance/config.speed_mps if receiver_distance is not None else None
    defender = config.reaction_seconds + clearance/config.speed_mps if clearance is not None else None
    row.update(clearance_m=rounded(clearance), arrival_seconds=rounded(arrival),
               defender_seconds=rounded(defender),
               arrival_margin_seconds=rounded(defender-arrival) if arrival is not None and defender is not None else None,
               receiver_index=[roster_index.get(k, -1) for k in receiver_ids],
               opponent_index=[roster_index.get(k, -1) for k in defender_ids])
    if clearance is None or arrival is None:
        row["status"] = "partial_missing_inputs"
    if include_cut:
        ball = frame.get("ball")
        sign = attack_sign(case, frame["period"])
        valid_ball = (ball and pn.point(ball.get("xy")) and "__ball__" not in excluded and
                      (ball.get("visibility") == "VISIBLE" or include_estimated and ball.get("visibility") == "ESTIMATED"))
        if clearance is None:
            row["minimum_cut"] = {"status": "opponents_unavailable"}
        elif sign is None:
            row["minimum_cut"] = {"status": "direction_unknown"}
        elif not valid_ball:
            row["minimum_cut"] = {"status": "ball_unavailable"}
        else:
            row["minimum_cut"] = minimum_cut(g, clearance, ball["xy"], sign, config)
    return row
