"""Causal local geometry for player-centred replay, independent of camera animation."""
from __future__ import annotations

from dataclasses import asdict, dataclass
import math
from typing import Any

import numpy as np

from .pressing_lanes import content_hash


@dataclass(frozen=True)
class PlayerViewConfig:
    """Exploratory geometric thresholds, not learned decision probabilities."""

    version: str = "player-view-geometry-v1"
    minimum_pass_m: float = 3.0
    maximum_pass_m: float = 35.0
    lane_near_m: float = 1.5
    receiver_near_m: float = 2.0
    clearance_cap_m: float = 10.0
    possession_radius_m: float = 2.0
    possession_margin_m: float = 0.25
    velocity_window_s: float = 0.2
    trend_window_s: float = 1.0
    maximum_speed_mps: float = 12.0
    ball_jump_mps: float = 40.0
    airborne_height_m: float = 1.5


CONFIG = PlayerViewConfig()
PRESENTATION = {"eye_height_m": 1.7, "body_height_m": 1.8, "shoulder_half_m": .25,
                "horizontal_fov_degrees": 90, "body_animation": "illustrative_not_observed",
                "interpolation_default": False, "camera_orientation": "viewer_controlled_not_observed"}


def valid_xy(p: Any) -> bool:
    """Accept finite metric coordinates without silently clipping them to the pitch."""
    return isinstance(p, dict) and all(isinstance(p.get(k), (int, float)) and math.isfinite(p[k]) for k in ("x", "y"))


def distance(a: dict, b: dict) -> float:
    """Return Euclidean distance in metres."""
    return math.hypot(a["x"]-b["x"], a["y"]-b["y"])


def segment_distance(p: dict, a: dict, b: dict) -> float:
    """Measure continuous point-to-segment distance, including both endpoints."""
    dx, dy = b["x"]-a["x"], b["y"]-a["y"]
    norm = dx*dx+dy*dy
    u = max(0., min(1., ((p["x"]-a["x"])*dx+(p["y"]-a["y"])*dy)/norm)) if norm else 0.
    return math.hypot(p["x"]-a["x"]-u*dx, p["y"]-a["y"]-u*dy)


def validate_case(case: dict) -> None:
    """Reject ambiguous clocks, duplicate identities and invalid source geometry."""
    previous = None
    for f in case["frames"]:
        if not math.isfinite(f["timestamp"]) or (previous is not None and f["timestamp"] <= previous):
            raise ValueError("Duplicate, unordered or nonfinite timestamps")
        previous = f["timestamp"]
        if f["period"] != case["period"]:
            raise ValueError("A case cannot cross periods")
        ids = [p["id"] for p in f["players"]]
        if len(ids) != len(set(ids)) or any(not valid_xy(p) for p in f["players"]):
            raise ValueError("Duplicate IDs or invalid player coordinates")
    if not any(abs(f["timestamp"]-case["t0"]) < 1e-8 for f in case["frames"]):
        raise ValueError("Exact pause observation missing")


def origin_packet(case: dict) -> dict:
    """Whitelist origin history; future labels, roster additions and statistics stay out."""
    frames = [f for f in case["frames"] if f["timestamp"] <= case["t0"]]
    ids = {p["id"] for f in frames for p in f["players"]}
    keys = ("case_id", "run_id", "revision", "source", "match_id", "period", "t0", "pitch", "teams",
            "carrier_id", "nominal_interval_s", "direction_source", "selection_note")
    packet = {k: case[k] for k in keys}
    packet.update(frames=frames, roster={k: v for k, v in case["roster"].items() if k in ids},
                  model_version=CONFIG.version, parameters=asdict(CONFIG), presentation=PRESENTATION,
                  limitations=["镜头方向和跑姿为展示设定，不是真实视线或身体姿态。",
                               "几何规则不是成功概率、最佳战术或球商评分。",
                               "供应商平滑参数未知；重建位置并非直接检测。"])
    return packet


def historical_velocity(case: dict, index: int, player_id: str) -> list[float] | None:
    """Fit causal OLS with native timestamps and no reconstructed-position derivatives."""
    f = case["frames"][index]
    rows = [r for r in case["frames"][:index+1] if r["timestamp"] >= f["timestamp"]-CONFIG.velocity_window_s-1e-8]
    if len(rows) < 3 or rows[-1]["timestamp"]-rows[0]["timestamp"] < CONFIG.velocity_window_s-1e-6:
        return None
    points, times, sources = [], [], []
    for row in rows:
        p = next((p for p in row["players"] if p["id"] == player_id), None)
        if p is None or p["position_source"] in {"provider_reconstructed", "unknown"}:
            return None
        points.append([p["x"], p["y"]]); times.append(row["timestamp"]); sources.append(p["position_source"])
    if len(set(sources)) != 1 or max(np.diff(times)) > 2*case["nominal_interval_s"]+1e-8:
        return None
    t = np.array(times)-np.mean(times)
    v = (t[:, None]*np.array(points)).sum(axis=0)/(t@t)
    speed = float(np.linalg.norm(v))
    if speed > CONFIG.maximum_speed_mps:
        return None
    return v.tolist()


def possession(case: dict, index: int) -> dict:
    """Keep supplier claims, nearest-ball geometry and disagreements distinct."""
    f = case["frames"][index]; ball = f["ball"]
    stated = (f.get("possession") or {}).get("player_id")
    result = {"provider_player_id": stated, "provider_source": (f.get("possession") or {}).get("source", "unknown"),
              "geometric_player_id": None, "carrier_id": None, "status": "unknown", "distance_m": None}
    if not valid_xy(ball):
        return result | {"reason": "球位置缺测"}
    if index:
        prev = case["frames"][index-1]; dt = f["timestamp"]-prev["timestamp"]
        if dt <= 0 or dt > 2*case["nominal_interval_s"]+1e-8:
            return result | {"reason": "观测缺口"}
        if valid_xy(prev["ball"]) and distance(ball, prev["ball"])/dt > CONFIG.ball_jump_mps:
            return result | {"reason": "球坐标跳变，归属暂停"}
    distances = sorted((distance(p, ball), p["id"]) for p in f["players"])
    if not distances:
        return result | {"reason": "球员缺测"}
    result["distance_m"] = distances[0][0]
    if ball.get("z") is not None and ball["z"] > CONFIG.airborne_height_m:
        return result | {"status": "airborne", "reason": "球高超过名义1.5米，暂停近球持球代理"}
    geometric = distances[0][1] if (len(distances) > 1 and distances[0][0] <= CONFIG.possession_radius_m
                      and distances[1][0]-distances[0][0] >= CONFIG.possession_margin_m) else None
    result["geometric_player_id"] = geometric
    if stated and stated != geometric:
        return result | {"status": "conflict", "reason": "供应商持球标签与当前近球几何不一致"}
    if geometric:
        return result | {"carrier_id": geometric, "status": "provider_supported" if stated else "geometry_proxy",
                         "reason": "供应商标签与几何一致" if stated else "近球几何代理，非确认触球"}
    return result | {"status": "unassigned", "reason": "球在运动中或近球归属不明确"}


def lane_rows(case: dict, index: int, control: dict) -> list[dict]:
    """Build simultaneous unique-ID passing candidates from the current observation only."""
    f = case["frames"][index]; people = {p["id"]: p for p in f["players"]}
    carrier = people.get(control["carrier_id"])
    if not carrier:
        return []
    sign = next(t["attack_sign"] for t in case["teams"] if t["id"] == carrier["team"])
    ball, width = f["ball"], case["pitch"]["width"]
    defenders = [p for p in people.values() if p["team"] != carrier["team"]]
    if not defenders:
        return []
    rows = []
    for r in people.values():
        if r["id"] == carrier["id"] or r["team"] != carrier["team"]:
            continue
        length = distance(ball, r)
        if not CONFIG.minimum_pass_m <= length <= CONFIG.maximum_pass_m:
            continue
        lane, defender = min((segment_distance(d, ball, r), d["id"]) for d in defenders)
        receiving = min(distance(d, r) for d in defenders)
        rows.append({"receiver_id": r["id"], "distance_m": length, "lane_clearance_m": lane,
                     "nearest_lane_defender_id": defender, "receiver_clearance_m": receiving,
                     "delta_x_m": sign*(r["x"]-ball["x"]),
                     "delta_center_m": abs(ball["y"]-width/2)-abs(r["y"]-width/2),
                     "geometric_clearance_m": min(lane, receiving, CONFIG.clearance_cap_m),
                     "lane_near": lane <= CONFIG.lane_near_m, "receiver_near": receiving <= CONFIG.receiver_near_m,
                     "position_source": r["position_source"]})
    return sorted(rows, key=lambda x: (-x["geometric_clearance_m"], x["receiver_id"]))


def frame_geometry(case: dict, index: int, observer_id: str) -> dict:
    """Expose local relationships without treating the virtual camera as perception data."""
    f = case["frames"][index]; obs = next((p for p in f["players"] if p["id"] == observer_id), None)
    if obs is None:
        return {"status": "unavailable", "reason": "所选球员本帧缺测", "timestamp": f["timestamp"], "lanes": []}
    sign = next(t["attack_sign"] for t in case["teams"] if t["id"] == obs["team"])
    control = possession(case, index); lanes = lane_rows(case, index, control)
    carrier = next((p for p in f["players"] if p["id"] == control["carrier_id"]), None)
    role = "carrier" if observer_id == control["carrier_id"] else "support" if carrier and carrier["team"] == obs["team"] else "defender" if carrier else "unknown"
    earlier = next((j for j in range(index, -1, -1) if f["timestamp"]-case["frames"][j]["timestamp"] >= 1.-1e-8), None)
    previous = {}
    if earlier is not None and abs(f["timestamp"]-case["frames"][earlier]["timestamp"]-1) <= case["nominal_interval_s"]+.000001:
        pc = possession(case, earlier)
        continuous = all(0 < case["frames"][k]["timestamp"]-case["frames"][k-1]["timestamp"] <= 2*case["nominal_interval_s"]+1e-8 for k in range(earlier+1, index+1))
        consistent_control = all(possession(case, k)["carrier_id"] == control["carrier_id"] for k in range(earlier, index+1))
        sources = [{p["id"]: p["position_source"] for p in case["frames"][k]["players"]} for k in range(earlier, index+1)]
        if continuous and consistent_control and pc["carrier_id"] == control["carrier_id"] and all(s == sources[0] for s in sources):
            previous = {r["receiver_id"]: r for r in lane_rows(case, earlier, pc)}
    for row in lanes:
        r = next(p for p in f["players"] if p["id"] == row["receiver_id"])
        row["observer_distance_m"] = distance(obs, r)
        row["bearing_attack_degrees"] = math.degrees(math.atan2(sign*(r["y"]-obs["y"]), sign*(r["x"]-obs["x"])))
        row["observer_lane_distance_m"] = segment_distance(obs, f["ball"], r)
        row["lane_change_1s_m"] = row["lane_clearance_m"]-previous[row["receiver_id"]]["lane_clearance_m"] if row["receiver_id"] in previous else None
    relations = [{"player_id": p["id"], "team_relation": "teammate" if p["team"] == obs["team"] else "opponent",
                  "distance_m": distance(obs, p), "bearing_attack_degrees": math.degrees(math.atan2(sign*(p["y"]-obs["y"]), sign*(p["x"]-obs["x"]))),
                  "sideline_distance_m": min(p["y"], case["pitch"]["width"]-p["y"]), "position_source": p["position_source"]}
                 for p in f["players"] if p["id"] != observer_id]
    relations.sort(key=lambda p: (p["distance_m"], p["player_id"]))
    return {"status": "ok", "timestamp": f["timestamp"], "input_cutoff": f["timestamp"], "observer_id": observer_id,
            "observer_role": role, "sideline_distance_m": min(obs["y"], case["pitch"]["width"]-obs["y"]),
            "velocity_mps": historical_velocity(case, index, observer_id), "possession": control, "lanes": lanes,
            "relations": relations, "model_version": CONFIG.version, "camera_used_as_feature": False, "training": "not_started"}


def judgment(case: dict, observer_id: str) -> dict:
    """Bind an immutable current-player judgment to the origin-only input packet."""
    packet = origin_packet(case)
    index = len(packet["frames"])-1
    if observer_id not in {p["id"] for p in packet["frames"][index]["players"]}:
        raise ValueError("Observer is unavailable at the pause frame")
    value = {"input_sha256": content_hash(packet), "observer_id": observer_id,
             "geometry": frame_geometry(packet, index, observer_id)}
    return value | {"judgment_id": content_hash(value)}
