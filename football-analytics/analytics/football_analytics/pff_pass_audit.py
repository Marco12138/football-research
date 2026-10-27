"""Retrospective fixed-event checks, separate from causal network generation."""
from __future__ import annotations

from dataclasses import replace
import math

import networkx as nx

from . import pff_network as pn
from .bridge_scope import compare_scopes, edge_id
from .passing_structure import digest

VERSION = "pff-pass-bridge-audit-v1"
MAX_PRE_EVENT_GAP_SECONDS = 0.05


def eligible_people(frame: dict, include_estimated: bool) -> list[dict]:
    """Use the replay's exact identity, provenance and quality eligibility."""
    sources = {"VISIBLE", "ESTIMATED"} if include_estimated else {"VISIBLE"}
    return [p for p in frame["players"] if p.get("player_id") and p["visibility"] in sources
            and p["id"] not in frame["quality_excluded_ids"]
            and math.isfinite(p["x"]) and math.isfinite(p["y"])]


def nearest_lane(start: list | None, end: list, opponents: list[dict]) -> dict:
    """Keep endpoint pressure distinct from internal lane proximity."""
    if start is None:
        return {"status": "ball_unavailable", "start": None, "end": end,
                "nearest": None, "nearest_interior": None}
    readings = [pn.lane_reading(start, end, p) for p in opponents]
    readings = [r for r in readings if r is not None]
    nearest = lambda rows: min(rows, key=lambda r: (r["distance_m"], r["defender_id"]), default=None)
    return {"status": "ok" if readings else "no_eligible_opponents_or_degenerate_segment",
            "start": start, "end": end, "nearest": nearest(readings),
            "nearest_interior": nearest([r for r in readings if r["region"] == "interior"])}


def pass_comparison(case: dict, config: pn.NetworkConfig) -> dict:
    """Match the cached event only after selecting a strict pre-event native frame."""
    replay = pn.build_replay(case, config)
    event_time = case["event_time"]
    prior = [f for f in replay["frames"] if f["period"] == case["period"] and f["time"] < event_time]
    result = {"version": VERSION, "case_id": case["case_id"], "event_id": case["event_id"],
              "event_time": event_time, "period": case["period"], "actor_name": case.get("actor_name"),
              "receiver_name": case.get("receiver_name"), "source_outcome": case.get("pass_outcome"),
              "label_source": "frozen_event_excerpt_not_reread_external_disk", "status": "no_pre_event_frame",
              "pre_frame_index": None, "pre_native_frame": None, "pre_time": None, "event_gap_seconds": None,
              "actor": None, "receiver": None, "receiver_identity_source": "unknown", "variants": {},
              "actual_pair_lane": None, "ball_to_receiver_lane": None, "fixed_offball_lane": None,
              "parameters": {"layer": config.layer, "include_estimated": config.include_estimated,
                             "max_pre_event_gap_seconds": MAX_PRE_EVENT_GAP_SECONDS, "radii_m": [15, 20]},
              "review_status": "pending", "review_writes": 0, "training": False, "public_upload": False,
              "is_prediction": False, "is_observed_ball_trajectory": False,
              "limitations": ["Cached outcome and receiver are retrospective labels, not network features.",
                  "Receiver name is matched exactly within the pre-event same-team roster; original receiver ID is absent.",
                  "The pre-event pair segment is neither an intended endpoint nor an observed ball-flight path.",
                  "Full means all currently eligible teammates, not complete observed truth.",
                  "Proximity is not a block; graph reachability is not pass feasibility.",
                  "No synchronized video or automatic human judgment."]}
    if not prior:
        return result
    f = prior[-1]
    result.update(pre_frame_index=f["frame_index"], pre_native_frame=f["native_frame"], pre_time=f["time"],
                  event_gap_seconds=event_time-f["time"], players=f["players"],
                  quality_excluded_ids=f["quality_excluded_ids"],
                  geometry_input_sha256=digest({"frames": case["frames"][:f["frame_index"]+1],
                      "roles": case["assessment"]["roles"], "side": case["side"],
                      "layer": config.layer, "estimated": config.include_estimated}))
    if event_time-f["time"] > MAX_PRE_EVENT_GAP_SECONDS:
        return result | {"status": "event_clock_gap"}
    if f["status"] != "ok":
        return result | {"status": f["status"]}
    roster = [p for p in f["players"] if p["team"] == case["side"]]
    actors = [p for p in roster if p["player_id"] == str(case.get("actor_id"))]
    receivers = [p for p in roster if case.get("receiver_name") and p.get("name") == case["receiver_name"]]
    if len(actors) != 1 or len(receivers) != 1:
        return result | {"status": "ambiguous_or_missing_event_identity"}
    actor, receiver = actors[0], receivers[0]
    result.update(actor=actor, receiver=receiver, receiver_identity_source="exact_unique_same_team_name_in_pre_frame")
    people = eligible_people(f, config.include_estimated)
    ids = {p["id"] for p in people}
    if actor["id"] not in ids or receiver["id"] not in ids or actor["id"] == receiver["id"]:
        return result | {"status": "event_pair_not_eligible"}
    opponents = [p for p in people if p["team"] != case["side"]]
    start, end = ([p["x"], p["y"]] for p in (actor, receiver))
    ball = f.get("ball")
    valid_ball = (ball and pn.point(ball.get("xy")) and "__ball__" not in f["quality_excluded_ids"]
                  and ball.get("visibility") in ({"VISIBLE", "ESTIMATED"} if config.include_estimated else {"VISIBLE"}))
    result.update(status="ok", actual_pair_lane=nearest_lane(start, end, opponents),
                  ball_to_receiver_lane=nearest_lane(ball["xy"] if valid_ball else None, end, opponents),
                  ball=ball, fixed_offball_lane=f.get("lane"),
                  eligible_opponent_count=len(opponents), pair_distance_m=math.dist(start, end))
    for radius in (15, 20):
        row = pn.build_replay(case, replace(config, radius_m=radius))["frames"][f["frame_index"]]
        data = row["graph"]
        graph = nx.Graph()
        graph.add_nodes_from(p["id"] for p in data["full_nodes"])
        graph.add_edges_from((e["source"], e["target"]) for e in data["full_edges"])
        # The event-pair local scope is centred on the actual actor, not a later nearest-ball proxy.
        scopes = compare_scopes(graph, actor["id"])
        key = edge_id(actor["id"], receiver["id"])
        present = key in scopes["full_edge_ids"]
        local_present = key in scopes["local_edge_ids"]
        reduced = graph.copy()
        if present:
            reduced.remove_edge(actor["id"], receiver["id"])
        path = nx.shortest_path(reduced, actor["id"], receiver["id"]) if nx.has_path(reduced, actor["id"], receiver["id"]) else None
        result["variants"][str(radius)] = {"radius_m": radius, "edge_present": present,
            "pair_bridge_full": key in scopes["full_bridge_ids"] if present else None,
            "pair_bridge_local": key in scopes["local_bridge_ids"] if local_present else None,
            "pair_local_only_bridge": key in scopes["local_only_bridge_ids"] if local_present else None,
            "alternative_path": path, "bridge_scopes": scopes,
            "is_minimum_cut": None, "minimum_cut_status": "not_evaluated",
            "is_blocked": None, "is_best_pass": None}
    return result
