"""Independent current-frame geometry for observed replay, never a trajectory forecast."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import math

from .pressing_lanes import judge_origin, origin_input, point_valid


@dataclass(frozen=True)
class PressingReplayConfig:
    """Reuse possession geometry and playback warnings without claiming calibrated thresholds."""

    version: str = "pressing-dynamics-display-v1"
    possession_radius_m: float = 2.0
    possession_margin_m: float = 0.25
    maximum_gap_seconds: float = 0.08000001
    ball_jump_speed_mps: float = 40.0
    chunk_size: int = 25


CONFIG = PressingReplayConfig()


def current_geometry(case: dict, index: int) -> dict:
    """Use only the current observation and its causal prefix; preserve unavailable readings."""
    frame = case["frames"][index]
    timestamp = frame["timestamp"]
    result = {"frame_index": index, "timestamp": timestamp, "input_cutoff": timestamp,
              "is_observed": True, "is_interpolated": False, "status": "unavailable",
              "parameters": asdict(CONFIG), "judgment": None, "control_proxy": None}
    if index:
        previous = case["frames"][index-1]
        dt = timestamp-previous["timestamp"]
        if dt <= 0 or dt > CONFIG.maximum_gap_seconds:
            return result | {"reason_code": "time_gap", "reason": "观测时间不连续，本帧不作线路判断。"}
        if point_valid(frame.get("ball")) and point_valid(previous.get("ball")):
            if math.dist(frame["ball"], previous["ball"])/dt > CONFIG.ball_jump_speed_mps:
                return result | {"reason_code": "ball_jump", "reason": "原始球坐标跳变待核对，不用跳点推断线路。"}
    ball = frame.get("ball")
    if not point_valid(ball):
        return result | {"reason_code": "missing_ball", "reason": "本帧球位置缺测，不补画或生成线路。"}
    distances = sorted((math.dist(ball, [p["x"], p["y"]]), p["id"])
                       for p in frame["players"] if point_valid([p.get("x"), p.get("y")]))
    if len(distances) < 2:
        return result | {"reason_code": "insufficient_players", "reason": "可见球员不足，近球关系未知。"}
    first, second = distances[:2]
    proxy = {"nearest_id": first[1], "distance_m": first[0], "margin_m": second[0]-first[0],
             "source": "current_nearest_ball_geometry_not_possession_truth"}
    result["control_proxy"] = proxy
    if first[1] != case["player_id"] or first[0] > CONFIG.possession_radius_m:
        return result | {"reason_code": "carrier_separated", "reason": "球已离开起点持球者的近球范围；保留轨迹，停止其持球线路判断。"}
    if second[0]-first[0] < CONFIG.possession_margin_m:
        return result | {"reason_code": "ambiguous_control", "reason": "多名球员同样接近球，持球归属不清，暂停线路判断。"}
    try:
        prefix = case | {"timestamp": timestamp, "frames": case["frames"][:index+1]}
        judgment = judge_origin(origin_input(prefix))
    except ValueError as exc:
        return result | {"reason_code": "invalid_history", "reason": str(exc)}
    if judgment["status"] != "ok":
        return result | {"reason_code": "geometry_unavailable", "reason": judgment.get("reason", "当前无合格接应线路。")}
    return result | {"status": "ok", "reason_code": None, "reason": "当前帧几何读数，不更新已锁定起点判断。",
                     "judgment": judgment}


def replay_keyframes(case: dict) -> list[dict]:
    """Locate retrospective moments only after reveal; combine markers sharing an index."""
    frames = case["frames"]
    def nearest(t: float) -> int:
        """Break ties by native frame order."""
        return min(range(len(frames)), key=lambda i: (abs(frames[i]["timestamp"]-t), i))

    markers = [(nearest(case["timestamp"]), "起点")]
    distances = []
    for i, frame in enumerate(frames):
        if frame["timestamp"] < case["timestamp"]:
            continue
        people = {p["id"]: p for p in frame["players"]}
        a, d = people.get(case["player_id"]), people.get(case["defender_id"])
        if a and d and point_valid([a.get("x"), a.get("y")]) and point_valid([d.get("x"), d.get("y")]):
            distances.append((math.hypot(a["x"]-d["x"], a["y"]-d["y"]), i))
    if distances:
        markers.append((min(distances)[1], "最接近"))
    action = case.get("label", {}).get("action_time")
    if isinstance(action, (float, int)) and math.isfinite(action) and frames[0]["timestamp"] <= action <= frames[-1]["timestamp"]:
        before = [i for i, f in enumerate(frames) if f["timestamp"] < action]
        if before:
            markers.append((before[-1], "动作前"))
        markers.append((nearest(action), "暂定动作"))
    markers.append((len(frames)-1, "片段末"))
    grouped: dict[int, list[str]] = {}
    for i, label in markers:
        grouped.setdefault(i, []).append(label)
    return [{"frame_index": i, "timestamp": frames[i]["timestamp"], "labels": labels,
             "source": "retrospective_observation_not_prediction"} for i, labels in sorted(grouped.items())]


def geometry_chunk(case: dict, start: int, limit: int) -> dict:
    """Return consecutive native observations with no re-sampling or hidden failure deletion."""
    if start < 0 or start >= len(case["frames"]) or not 1 <= limit <= CONFIG.chunk_size:
        raise ValueError("片段起点或分块大小无效。")
    stop = min(start+limit, len(case["frames"]))
    return {"version": CONFIG.version, "start": start, "stop": stop, "total_frames": len(case["frames"]),
            "next_start": stop if stop < len(case["frames"]) else None,
            "frames": [current_geometry(case, i) for i in range(start, stop)]}
