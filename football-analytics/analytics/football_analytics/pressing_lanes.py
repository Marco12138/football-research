"""Origin-only passing-lane geometry, not calibrated action or interception probabilities."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
import math
from typing import Any

import numpy as np


@dataclass(frozen=True)
class PressingLaneConfig:
    """Fixed engineering probes; no parameters are fitted on these known cases."""

    version: str = "pressing-lanes-local-v1"
    step_m: float = 1.0
    lane_threshold_m: float = 1.5
    receiver_threshold_m: float = 2.0
    minimum_pass_m: float = 3.0
    maximum_pass_m: float = 35.0
    clearance_cap_m: float = 10.0
    history_seconds: float = 0.2
    maximum_gap_seconds: float = 0.08000001
    maximum_speed_mps: float = 12.0


CONFIG = PressingLaneConfig()


def content_hash(value: Any) -> str:
    """Hash strict, canonical JSON rather than a mutable path or request URL."""
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def point_valid(point: Any) -> bool:
    """Require a finite two-dimensional observed position."""
    return isinstance(point, (list, tuple)) and len(point) == 2 and all(
        isinstance(x, (int, float)) and math.isfinite(x) for x in point)


def origin_input(case: dict) -> dict:
    """Whitelist history and metadata; labels, later frames and window summaries are excluded."""
    t0 = float(case["timestamp"])
    history = []
    for frame in case["frames"]:
        if not math.isfinite(frame["timestamp"]) or frame["timestamp"] > t0:
            continue
        if frame["timestamp"] < t0 - 1.00000001:
            continue
        players = [{k: p[k] for k in ("id", "team", "x", "y")}
                   for p in frame["players"] if point_valid([p.get("x"), p.get("y")])]
        if len({p["id"] for p in players}) != len(players):
            raise ValueError("起点历史含重复球员编号，无法可靠计算。")
        history.append({"timestamp": frame["timestamp"], "frame": frame["frame"],
                        "players": sorted(players, key=lambda p: p["id"]),
                        "ball": frame["ball"] if point_valid(frame.get("ball")) else None})
    times = [f["timestamp"] for f in history]
    if any(b <= a for a, b in zip(times, times[1:])):
        raise ValueError("起点历史时间重复或乱序，请先核对数据。")
    if not history or abs(history[-1]["timestamp"] - t0) > 1e-8:
        raise ValueError("缺少准确起点帧，不使用未来帧补位。")
    return {k: case[k] for k in ("run_id", "case_id", "analysis_id", "revision", "match_id", "period",
                                  "timestamp", "player_id", "defender_id", "team", "side",
                                  "direction_source", "protocol_sha256")} | {
        "source": "Metrica", "coordinate_system": "attacking_positive_x_105x68_m",
        "frames": history, "preferred_foot": "unknown", "body_orientation": "unknown",
        "strong_weak_side": "unknown", "supplier_smoothing": "unknown"}


def historical_velocity(frames: list[dict], player_id: str, config: PressingLaneConfig) -> list[float] | None:
    """Estimate endpoint OLS velocity from contiguous history in metres/second only."""
    if not frames:
        return None
    end = frames[-1]["timestamp"]
    rows = [f for f in frames if f["timestamp"] >= end-config.history_seconds-1e-8]
    times, points = [], []
    for frame in rows:
        player = next((p for p in frame["players"] if p["id"] == player_id), None)
        if player is None:
            return None
        times.append(frame["timestamp"])
        points.append([player["x"], player["y"]])
    t = np.asarray(times, float)
    if len(t) < 3 or t[-1]-t[0] < config.history_seconds-1e-6:
        return None
    if np.any(np.diff(t) <= 0) or np.any(np.diff(t) > config.maximum_gap_seconds):
        return None
    t = t-t.mean()
    v = (t[:, None]*np.asarray(points)).sum(axis=0)/(t@t)
    v *= min(1., config.maximum_speed_mps/max(float(np.linalg.norm(v)), 1e-12))
    return v.tolist()


def lane_measurement(ball: list[float], receiver: dict, defenders: list[dict],
                     presser_id: str, config: PressingLaneConfig) -> dict:
    """Measure interior straight-lane and receiving-point clearance, not flight-time control."""
    a, b = np.array(ball), np.array([receiver["x"], receiver["y"]])
    delta = b-a
    length = float(np.linalg.norm(delta))
    lane, endpoint = [], []
    presser_distance = None
    for p in defenders:
        q = np.array([p["x"], p["y"]])
        u = float((q-a)@delta/(delta@delta))
        if 0 < u < 1:
            distance = float(np.linalg.norm(q-(a+u*delta)))
            lane.append((distance, p["id"]))
            if p["id"] == presser_id:
                presser_distance = distance
        endpoint.append((float(np.linalg.norm(q-b)), p["id"]))
    closest = min(lane) if lane else None
    nearest_receiver = min(endpoint) if endpoint else None
    score = min(config.clearance_cap_m, closest[0] if closest else config.clearance_cap_m,
                nearest_receiver[0] if nearest_receiver else config.clearance_cap_m)
    return {"receiver_id": receiver["id"], "end": b.tolist(), "length_m": length,
            "delta_x_m": float(delta[0]), "delta_center_m": float(abs(a[1]-34)-abs(b[1]-34)),
            "lane_clearance_m": closest[0] if closest else None,
            "nearest_lane_defender_id": closest[1] if closest else None,
            "presser_clearance_m": presser_distance,
            "receiver_clearance_m": nearest_receiver[0] if nearest_receiver else None,
            "presser_near_lane": presser_distance is not None and presser_distance <= config.lane_threshold_m,
            "lane_near_defender": closest is not None and closest[0] <= config.lane_threshold_m,
            "receiver_near_defender": nearest_receiver is not None and nearest_receiver[0] <= config.receiver_threshold_m,
            "geometric_clearance_score_m": score}


def judge_origin(origin: dict, config: PressingLaneConfig = CONFIG) -> dict:
    """Compare three fixed snapshots with the exact same receiver set, using no outcomes."""
    frame = origin["frames"][-1]
    people = {p["id"]: p for p in frame["players"]}
    carrier, presser, ball = people.get(origin["player_id"]), people.get(origin["defender_id"]), frame["ball"]
    if carrier is None or presser is None or ball is None:
        return {"status": "unavailable", "reason": "起点持球者、防守者或球缺测。", "scenarios": []}
    if presser["team"] == origin["team"] or carrier["team"] != origin["team"]:
        return {"status": "unavailable", "reason": "起点攻防身份不一致。", "scenarios": []}
    if any(not (0 <= x <= 105 and 0 <= y <= 68) for x, y in (
            ball, [carrier["x"], carrier["y"]], [presser["x"], presser["y"]])):
        return {"status": "unavailable", "reason": "实际起点的球或对位球员越界，保留原值，不裁剪计算。", "scenarios": []}
    receiver_pool = [p for p in people.values() if p["team"] == origin["team"] and p["id"] != carrier["id"]
                     and 0 <= p["x"] <= 105 and 0 <= p["y"] <= 68
                     and config.minimum_pass_m <= math.dist(ball, [p["x"], p["y"]]) <= config.maximum_pass_m]
    defenders = [p for p in people.values() if p["team"] != origin["team"]]
    scenarios = []
    for name, dy in (("actual", 0.), ("left", -config.step_m), ("right", config.step_m)):
        position = [presser["x"], presser["y"]+dy]
        if not (0 <= position[0] <= 105 and 0 <= position[1] <= 68):
            scenarios.append({"id": name, "status": "unavailable", "reason": "假设位置越过边线，不裁剪。",
                              "presser_position": position, "lanes": [], "first_choice_id": None})
            continue
        changed = [p | {"x": position[0], "y": position[1]} if p["id"] == presser["id"] else p for p in defenders]
        lanes = [lane_measurement(ball, r, changed, presser["id"], config) for r in receiver_pool]
        lanes.sort(key=lambda lane: (-lane["geometric_clearance_score_m"], lane["receiver_id"]))
        scenarios.append({"id": name, "status": "ok" if lanes else "unavailable",
                          "reason": None if lanes else "3–35米内没有合格接应点。",
                          "presser_position": position, "lanes": lanes,
                          "first_choice_id": lanes[0]["receiver_id"] if lanes else None,
                          "near_lanes": [r["receiver_id"] for r in lanes if r["presser_near_lane"]]})
    actual = {r["receiver_id"]: r for r in scenarios[0]["lanes"]}
    for scenario in scenarios:
        for lane in scenario["lanes"]:
            lane["clearance_change_m"] = lane["geometric_clearance_score_m"]-actual[lane["receiver_id"]]["geometric_clearance_score_m"]
        scenario["newly_near_lanes"] = [r["receiver_id"] for r in scenario["lanes"]
                                         if r["presser_near_lane"] and not actual[r["receiver_id"]]["presser_near_lane"]]
        scenario["released_lanes"] = [r["receiver_id"] for r in scenario["lanes"]
                                      if not r["presser_near_lane"] and actual[r["receiver_id"]]["presser_near_lane"]]
    va = historical_velocity(origin["frames"], carrier["id"], config)
    vd = historical_velocity(origin["frames"], presser["id"], config)
    relative = np.array([presser["x"]-carrier["x"], presser["y"]-carrier["y"]])
    closing = -float(relative@(np.array(vd)-np.array(va)))/float(np.linalg.norm(relative)) if (
        va is not None and vd is not None and np.linalg.norm(relative) > 1e-9) else None
    return {"status": scenarios[0]["status"], "scenarios": scenarios, "candidate_count": len(receiver_pool),
            "carrier_velocity_mps": va, "presser_velocity_mps": vd, "closing_speed_mps": closing,
            "visible_player_count": len(people), "hypothesis_scope": "receiver_rank_conditional_on_pass",
            "limitations": ["只衡量起点直线几何，不是传球成功概率或最优战术。",
                            "无惯用脚、身体朝向和已验证强弱侧，不推断这些能力。",
                            "假设只移动一名防守者1米；其余位置冻结，不预测对手回应。",
                            "既有案例已被查看；先锁定后揭示是流程演示，不是新的前瞻验证。"]}


def origin_packet(case: dict, protocol_hash: str, code_hash: str) -> dict:
    """Return the reproducible origin-only packet to be frozen before outcome access."""
    origin = origin_input(case)
    config = asdict(CONFIG)
    return {"origin": origin, "parameters": config, "model_version": CONFIG.version,
            "protocol_sha256": protocol_hash, "code_sha256": code_hash,
            "input_sha256": content_hash(origin), "judgment": judge_origin(origin)}


def observed_outcome(case: dict, frozen: dict) -> dict:
    """Expose provisional future evidence separately; no outcome enters the origin judgment."""
    label = case["label"]
    ranking = frozen["judgment"]["scenarios"][0]["lanes"]
    ids = [r["receiver_id"] for r in ranking]
    observed_receiver = label.get("receiver_id")
    eligible = label["action"] == "pass" and label["action_source"] == "original_event" and observed_receiver is not None
    status = "not_applicable"
    if eligible:
        status = "outside_candidate_set" if observed_receiver not in ids else "match" if ids[0] == observed_receiver else "different"
    event = next((e for e in label.get("evidence", []) if e["event_id"] == label.get("event_id")), None)
    event_line = None
    if event and point_valid(event.get("start")) and point_valid(event.get("end")):
        def oriented(point: list[float]) -> list[float]:
            """Map provider event coordinates into the existing case display frame."""
            return point if case["own_goal_x"] == 0 else [105-point[0], 68-point[1]]
        event_line = {"start": oriented(event["start"]), "end": oriented(event["end"]),
                      "kind": "provider_event_endpoint_not_intent"}
    return {"label": label, "comparison_status": status,
            "origin_first_choice": ids[0] if ids else None, "observed_receiver_id": observed_receiver,
            "observed_receiver_rank": ids.index(observed_receiver)+1 if observed_receiver in ids else None,
            "event_line": event_line, "tactical_quality": "not_evaluated", "human_review": "pending",
            "comparison_scope": "conditional_pass_receiver_only"}
