"""Read-only PFF admission diagnostics; no fitting, imputation or identity matching."""
from __future__ import annotations

from array import array
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
import bz2
import hashlib
import json
import math
from pathlib import Path
from typing import Any, Iterable

import numpy as np


@dataclass(frozen=True)
class AuditConfig:
    """Frozen audit thresholds in seconds/metres, not scientific model parameters."""

    clock_tolerance: float = 0.05
    max_gap: float = 0.1
    min_track_seconds: float = 1.0
    player_jump_rate: float = 12.0
    ball_jump_rate: float = 40.0
    candidates_per_match: int = 12
    before_seconds: float = 2.0
    after_seconds: float = 3.0


CONFIG = AuditConfig()
MATCH_IDS = (3813, 3819, 3827, 3834, 3842, 3848, 3851, 10503, 10506, 10507, 10508, 10511, 10517)


def sha256(path: Path) -> str:
    """Hash exact input bytes with bounded memory and without changing the file."""
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(2**20), b""):
            digest.update(block)
    return digest.hexdigest()


def number(value: Any) -> float | None:
    """Reject booleans, missing values and nonfinite coordinates."""
    if value is None or isinstance(value, bool):
        return None
    try:
        value = float(value)
    except (ValueError, TypeError):
        return None
    return value if math.isfinite(value) else None


def identifier(value: Any) -> str | None:
    """Canonicalize numeric supplier identifiers without inventing missing IDs."""
    if value is None or str(value).strip() == "":
        return None
    numeric = number(value)
    return str(int(numeric)) if numeric is not None and numeric.is_integer() else str(value)


def xy(row: dict | None) -> list[float] | None:
    """Return finite native coordinates, never clipping or filling them."""
    if not isinstance(row, dict):
        return None
    x, y = number(row.get("x")), number(row.get("y"))
    return [x, y] if x is not None and y is not None else None


def ball(row: dict, key: str) -> dict | None:
    """Accept exactly one finite ball; retain ambiguity as unavailable."""
    value = row.get(key)
    if isinstance(value, list):
        value = value[0] if len(value) == 1 else None
    if not isinstance(value, dict) or xy(value) is None:
        return None
    return {"xy": xy(value), "z": number(value.get("z")),
            "visibility": value.get("visibility", "UNKNOWN")}


def summary(values: Iterable[float]) -> dict:
    """Report exact empirical quantiles; an empty population stays explicitly missing."""
    a = np.asarray(values, dtype=float)
    if not a.size:
        return {"n": 0, "mean": None, "p05": None, "median": None, "p95": None, "max": None}
    return {"n": int(a.size), "mean": float(a.mean()), "p05": float(np.quantile(a, .05)),
            "median": float(np.median(a)), "p95": float(np.quantile(a, .95)), "max": float(a.max())}


def inspect_events(path: Path) -> tuple[list[dict], dict, dict]:
    """Read PFF events and audit shirt-to-ID mapping separately from feature availability."""
    events = json.loads(path.read_text())
    if not isinstance(events, list) or not events:
        raise ValueError(f"Expected a nonempty event array: {path}")
    mappings: dict[str, set] = defaultdict(set)
    names: dict[str, set] = defaultdict(set)
    teams: dict[str, set] = defaultdict(set)
    dimensions, directions = set(), set()
    types, invalid, clocks, duplicate_keys = Counter(), Counter(), [], Counter()
    for i, event in enumerate(events):
        event["audit_row"] = i
        ge, pe = event.get("gameEvents") or {}, event.get("possessionEvents") or {}
        types[str(pe.get("possessionEventType") or ge.get("gameEventType"))] += 1
        if ge.get("homeTeam") in (True, False) and ge.get("teamName"):
            teams["home" if ge["homeTeam"] else "away"].add(ge["teamName"])
        for section in (ge, pe, event.get("fouls") or {}):
            for key, value in section.items():
                if key.endswith("Id") and key[:-2] + "Name" in section and value is not None:
                    name = section[key[:-2] + "Name"]
                    if name:
                        names[identifier(value)].add(name)
        for side in ("home", "away"):
            for player in event.get(side + "Players") or []:
                shirt, pid = identifier(player.get("jerseyNum")), identifier(player.get("playerId"))
                if shirt is not None and pid is not None:
                    mappings[f"{side}:{shirt}"].add(pid)
        stadium = event.get("stadiumMetadata") or {}
        if number(stadium.get("pitchLength")) and number(stadium.get("pitchWidth")):
            dimensions.add((stadium["pitchLength"], stadium["pitchWidth"]))
        if stadium.get("homeTeamStartLeft") is not None:
            directions.add(stadium["homeTeamStartLeft"])
        t = number(event.get("eventTime"))
        if t is None:
            invalid["missing_event_time"] += 1
        else:
            clocks.append(t)
        duplicate_keys[(identifier(event.get("gameEventId")), identifier(event.get("possessionEventId")), t)] += 1
    roster = {}
    for key, pids in sorted(mappings.items()):
        pid = next(iter(pids)) if len(pids) == 1 else None
        roster[key] = {"key": key, "player_ids": sorted(pids), "player_id": pid,
                       "name": next(iter(names[pid])) if pid and len(names[pid]) == 1 else None,
                       "mapping_status": "unique" if pid else "ambiguous",
                       "identity_source": "event_roster_same_match_team_shirt_not_spatial_matching"}
    meta = {"match_id": identifier(events[0].get("gameId")), "event_rows": len(events),
            "event_types": dict(types), "teams": {k: sorted(v) for k, v in teams.items()},
            "pitch_dimensions": sorted(dimensions), "home_team_start_left": sorted(directions),
            "invalid_event_fields": dict(invalid), "event_time_backsteps": sum(b < a for a, b in zip(clocks, clocks[1:])),
            "duplicate_event_keys_extra_rows": sum(max(0, n-1) for n in duplicate_keys.values()),
            "roster_keys": len(roster), "ambiguous_roster_keys": sum(r["mapping_status"] != "unique" for r in roster.values()),
            "event_game_ids": sorted({identifier(e.get("gameId")) or "unknown" for e in events})}
    return events, meta, roster


def normalize_frame(row: dict, roster: dict) -> dict:
    """Keep native timestamps and raw/smoothed layers without pretending to have joint motion."""
    players, duplicates, missing_ids = {}, [], 0
    for side in ("home", "away"):
        smoothed = {identifier(p.get("jerseyNum")): p for p in row.get(side + "PlayersSmoothed") or []}
        for p in row.get(side + "Players") or []:
            shirt = identifier(p.get("jerseyNum"))
            if shirt is None:
                missing_ids += 1
                continue
            key = f"{side}:{shirt}"
            if key in players:
                duplicates.append(key)
            s = smoothed.get(shirt)
            players[key] = {"id": key, "side": side, "shirt": shirt,
                            "player_id": roster.get(key, {}).get("player_id"),
                            "name": roster.get(key, {}).get("name"), "raw": xy(p), "smooth": xy(s),
                            "visibility": p.get("visibility", "UNKNOWN"), "confidence": p.get("confidence", "UNKNOWN"),
                            "smooth_visibility": (s or {}).get("visibility", "UNKNOWN"),
                            "supplier_speed": number(p.get("speed"))}
    for key in duplicates:
        players.pop(key, None)
    return {"time": (number(row.get("videoTimeMs")) / 1000 if number(row.get("videoTimeMs")) is not None else None),
            "frame": number(row.get("frameNum")), "period": number(row.get("period")),
            "elapsed": number(row.get("periodElapsedTime")), "clock": number(row.get("periodGameClockTime")),
            "players": players, "ball": ball(row, "balls"), "ball_smooth": ball(row, "ballsSmoothed"),
            "duplicate_id_count": len(duplicates), "missing_id_count": missing_ids,
            "game_event_id": identifier(row.get("game_event_id")),
            "possession_event_id": identifier(row.get("possession_event_id"))}


def break_reason(previous: dict | None, current: dict, config: AuditConfig = CONFIG) -> str | None:
    """Break tracks at missing/nonmonotone time, period changes and skipped native frames."""
    if previous is None:
        return "start"
    if current["period"] != previous["period"]:
        return "period_change"
    if current["time"] is None or previous["time"] is None:
        return "missing_time"
    dt = current["time"] - previous["time"]
    if dt <= 0:
        return "duplicate_time" if dt == 0 else "backward_time"
    if dt > config.max_gap:
        return "time_gap"
    if current["frame"] is None or previous["frame"] is None or current["frame"] - previous["frame"] != 1:
        return "frame_gap"
    return None


def alignment_record(event: dict, frame: dict) -> dict:
    """Measure nearest-clock agreement without shifting clocks to improve spatial agreement."""
    diffs, smooth_diffs, observed_diffs = [], [], []
    for side in ("home", "away"):
        for p in event.get(side + "Players") or []:
            q = frame["players"].get(f"{side}:{identifier(p.get('jerseyNum'))}")
            if q and q["raw"] is not None and xy(p) is not None:
                distance = math.dist(q["raw"], xy(p))
                diffs.append(distance)
                if p.get("visibility") == q["visibility"] == "VISIBLE":
                    observed_diffs.append(distance)
                if q["smooth"] is not None:
                    smooth_diffs.append(math.dist(q["smooth"], xy(p)))
    ge, pe = event.get("gameEvents") or {}, event.get("possessionEvents") or {}
    actor = pe.get("passerPlayerId") or pe.get("shooterPlayerId") or ge.get("playerId")
    actors = [p for p in frame["players"].values() if p["player_id"] == identifier(actor)]
    return {"frame": frame["frame"], "frame_time": frame["time"],
            "delta_seconds": frame["time"] - event["eventTime"],
            "game_id_matches": frame["game_event_id"] == identifier(event.get("gameEventId")),
            "possession_id_matches": (frame["possession_event_id"] == identifier(event.get("possessionEventId"))
                                      if event.get("possessionEventId") is not None else None),
            "coordinate_pairs": len(diffs), "raw_coordinate_delta_median_m": float(np.median(diffs)) if diffs else None,
            "visible_coordinate_delta_median_m": float(np.median(observed_diffs)) if observed_diffs else None,
            "smooth_coordinate_delta_median_m": float(np.median(smooth_diffs)) if smooth_diffs else None,
            "actor_ball_distance_m": (math.dist(actors[0]["raw"], frame["ball"]["xy"])
                                      if len(actors) == 1 and actors[0]["raw"] and frame["ball"] else None)}


def choose_pair(frame: dict, side: str) -> dict:
    """Select fixed-ID local roles from one historical frame, not the eventual receiver."""
    b = frame.get("ball")
    if not b or b["visibility"] != "VISIBLE":
        return {"status": "ball_not_visible_at_origin"}
    players = [p for p in frame["players"].values() if p["raw"] and p["visibility"] == "VISIBLE" and p["player_id"]]
    mates = [p for p in players if p["side"] == side]
    if not mates:
        return {"status": "no_visible_same_team_at_origin"}
    carrier = min(mates, key=lambda p: (math.dist(p["raw"], b["xy"]), p["id"]))
    if math.dist(carrier["raw"], b["xy"]) > 3:
        return {"status": "no_near_ball_proxy_within_3m"}
    attackers = [p for p in mates if p["id"] != carrier["id"] and math.dist(p["raw"], b["xy"]) > 2.5
                 and math.dist(p["raw"], carrier["raw"]) <= 20]
    if not attackers:
        return {"status": "no_visible_offball_teammate_within_20m"}
    a = min(attackers, key=lambda p: (math.dist(p["raw"], carrier["raw"]), p["id"]))
    defenders = [p for p in players if p["side"] != side and math.dist(p["raw"], a["raw"]) <= 10]
    if not defenders:
        return {"status": "no_visible_opponent_within_10m"}
    d = min(defenders, key=lambda p: (math.dist(p["raw"], a["raw"]), p["id"]))
    return {"status": "roles_available", "origin_time": frame["time"], "carrier": carrier["id"],
            "offball": a["id"], "defender": d["id"], "origin_pair_distance_m": math.dist(a["raw"], d["raw"])}


def assess_clip(candidate: dict, alignment: dict, config: AuditConfig = CONFIG) -> dict:
    """Retrospectively assess a preselected window; never change its IDs after origin."""
    frames, t = candidate["frames"], candidate["event_time"]
    base = {k: v for k, v in candidate.items() if k != "frames"}
    history = [f for f in frames if f["time"] <= t-1]
    if not history:
        return base | {"status": "insufficient_history", "frame_count": len(frames)}
    roles = choose_pair(history[-1], candidate["side"])
    base.update(roles=roles, frame_count=len(frames))
    if roles["status"] != "roles_available":
        return base | {"status": roles["status"]}
    ids = [roles[k] for k in ("carrier", "offball", "defender")]
    missing, estimated, jumps, gaps, ball_missing = 0, 0, 0, 0, 0
    for i, f in enumerate(frames):
        if not f["ball"] or f["ball"]["visibility"] != "VISIBLE":
            ball_missing += 1
        for pid in ids:
            p = f["players"].get(pid)
            if not p or not p["raw"]:
                missing += 1
            elif p["visibility"] != "VISIBLE":
                estimated += 1
            if i and break_reason(frames[i-1], f, config) is None:
                prev = frames[i-1]["players"].get(pid)
                if p and prev and p["raw"] and prev["raw"] and math.dist(p["raw"], prev["raw"]) / (f["time"]-frames[i-1]["time"]) > config.player_jump_rate:
                    jumps += 1
        if i and break_reason(frames[i-1], f, config):
            gaps += 1
    reason = []
    if frames[0]["time"] > t-config.before_seconds+config.clock_tolerance or frames[-1]["time"] < t+config.after_seconds-config.clock_tolerance:
        reason.append("window_truncated")
    if alignment.get("status") != "clock_near": reason.append("event_clock_not_aligned")
    if missing: reason.append("missing_role_positions")
    if estimated: reason.append("estimated_role_positions")
    if jumps: reason.append("raw_increment_warning")
    if gaps: reason.append("clock_or_frame_gap")
    if ball_missing: reason.append("ball_not_always_visible")
    actor_match = frames[0]["players"].get(roles["carrier"], {}).get("player_id") == candidate["actor_id"]
    if not actor_match: reason.append("origin_near_ball_proxy_not_event_actor")
    return base | {"status": "quality_candidate" if not reason else "boundary_case", "reasons": reason,
                   "missing_role_entries": missing, "estimated_role_entries": estimated,
                   "player_increment_warnings": jumps, "clock_gaps": gaps, "ball_nonvisible_frames": ball_missing,
                   "origin_near_ball_proxy_matches_event_actor": actor_match}


def scan_match(event_path: Path, tracking_path: Path, config: AuditConfig = CONFIG) -> tuple[dict, list[dict]]:
    """Stream an entire compressed match, retaining only short predetermined candidate windows."""
    events, meta, roster = inspect_events(event_path)
    counts, visibility, confidence, metadata = Counter(), Counter(), Counter(), defaultdict(set)
    metrics = defaultdict(lambda: array("d"))
    times, periods, frame_numbers = array("d"), array("i"), array("q")
    event_by_period = defaultdict(list)
    for e in events:
        if number(e.get("eventTime")) is not None and number((e.get("gameEvents") or {}).get("period")) is not None:
            event_by_period[int(e["gameEvents"]["period"])].append(e)
    for rows in event_by_period.values(): rows.sort(key=lambda e: (e["eventTime"], e["audit_row"]))
    event_times = {p: [e["eventTime"] for e in rows] for p, rows in event_by_period.items()}
    closest, windows, eligible_ids, first_time = {}, [], set(), {}
    segments, visible_runs, active, previous = [], [], {}, None
    global_run = None
    seen_shirts = Counter()

    def close_visible(pid: str) -> None:
        """Preserve all run counts, and keep >=1s intervals for local-study retrieval."""
        run = active.pop(pid)
        duration = run["end_time"] - run["start_time"]
        counts["visible_runs_all"] += 1
        if duration >= config.min_track_seconds:
            visible_runs.append(run | {"player_key": pid, "duration_seconds": duration})
        else:
            counts["visible_runs_shorter_than_1s"] += 1

    with bz2.open(tracking_path, "rt", encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, 1):
            if not line.strip():
                counts["blank_lines"] += 1
                continue
            try:
                row = json.loads(line)
            except (ValueError, TypeError):
                counts["invalid_json_lines"] += 1
                previous = None
                for pid in list(active): close_visible(pid)
                continue
            counts["frames"] += 1
            for key in ("version", "gameRefId", "generatedTime", "smoothedTime"):
                if row.get(key) is not None: metadata[key].add(str(row[key]))
            f = normalize_frame(row, roster)
            if f["time"] is None or f["period"] is None or f["frame"] is None:
                counts["frames_missing_clock_or_period_or_number"] += 1
                previous = None
                for pid in list(active): close_visible(pid)
                continue
            t, period = f["time"], int(f["period"])
            times.append(t); periods.append(period); frame_numbers.append(int(f["frame"]))
            if period not in first_time:
                first_time[period] = t
                # Establish all candidate times before observing subsequent window quality.
                remaining = config.candidates_per_match - len(windows)
                for e in event_by_period.get(period, []):
                    ge, pe = e.get("gameEvents") or {}, e.get("possessionEvents") or {}
                    if remaining > 0 and e["eventTime"] >= t+5 and ge.get("gameEventType") == "OTB" and pe.get("possessionEventType") == "PA" and ge.get("homeTeam") in (True, False):
                        windows.append({"match_id": meta["match_id"], "event_row": e["audit_row"],
                                        "event_id": identifier(e.get("possessionEventId")) or str(e["audit_row"]),
                                        "event_time": e["eventTime"], "period": period,
                                        "side": "home" if ge["homeTeam"] else "away",
                                        "actor_id": identifier(pe.get("passerPlayerId")),
                                        "actor_name": pe.get("passerPlayerName"),
                                        "receiver_name": pe.get("receiverPlayerName"),
                                        "pass_outcome": pe.get("passOutcomeType"), "frames": []})
                        remaining -= 1
            for w in windows:
                if period == w["period"] and w["event_time"]-config.before_seconds <= t <= w["event_time"]+config.after_seconds:
                    w["frames"].append(f)
            et = event_times.get(period, [])
            for j in range(bisect_left(et, t-config.clock_tolerance), bisect_right(et, t+config.clock_tolerance)):
                event = event_by_period[period][j]
                key = event["audit_row"]
                distance = abs(t-event["eventTime"])
                if key not in closest or (distance, t, f["frame"]) < (abs(closest[key]["delta_seconds"]), closest[key]["frame_time"], closest[key]["frame"]):
                    closest[key] = alignment_record(event, f)
            reason = break_reason(previous, f, config)
            if reason:
                counts[reason] += 1
                if global_run: segments.append(global_run | {"end_reason": reason})
                global_run = {"period": period, "start_time": t, "end_time": t, "frames": 1}
                for pid in list(active): close_visible(pid)
            else:
                global_run["end_time"] = t
                global_run["frames"] += 1
            if previous and previous["period"] == period:
                dt = t-previous["time"]
                if dt > 0: metrics["dt_seconds"].append(dt)
                if previous["elapsed"] is not None and f["elapsed"] is not None:
                    metrics["elapsed_vs_video_increment_error_s"].append(abs((f["elapsed"]-previous["elapsed"])-dt))
                if f["frame"] > previous["frame"]+1:
                    counts["missing_native_frames_between_rows"] += int(f["frame"]-previous["frame"]-1)
            counts["duplicate_player_ids"] += f["duplicate_id_count"]
            counts["missing_player_ids"] += f["missing_id_count"]
            observed = set()
            n_valid = n_visible = n_estimated = 0
            for pid, p in f["players"].items():
                seen_shirts[pid] += 1
                visibility[p["visibility"]] += 1
                confidence[p["confidence"]] += 1
                if not p["raw"]:
                    counts["invalid_player_coordinates"] += 1
                    continue
                n_valid += 1
                n_visible += p["visibility"] == "VISIBLE"
                n_estimated += p["visibility"] == "ESTIMATED"
                counts["unique_identity_entries"] += bool(p["player_id"])
                if p["visibility"] == "VISIBLE" and p["player_id"]:
                    observed.add(pid)
                if p["smooth"]:
                    delta = math.dist(p["raw"], p["smooth"])
                    metrics["raw_smooth_player_delta_m"].append(delta)
                    metrics["raw_smooth_"+p["visibility"]+"_delta_m"].append(delta)
                    counts["raw_smooth_visibility_disagreement"] += p["visibility"] != p["smooth_visibility"]
                else: counts["missing_smoothed_player_pair"] += 1
                if meta["pitch_dimensions"]:
                    length, width = meta["pitch_dimensions"][0]
                    counts["positions_beyond_pitch_plus_5m"] += abs(p["raw"][0]) > length/2+5 or abs(p["raw"][1]) > width/2+5
                if reason is None:
                    prev = previous["players"].get(pid)
                    if prev and prev["raw"]:
                        rate = math.dist(prev["raw"], p["raw"]) / (t-previous["time"])
                        metrics["raw_player_increment_mps"].append(rate)
                        if rate > config.player_jump_rate:
                            counts["player_increment_warnings"] += 1
                            observed.discard(pid)
                        if p["smooth"] and prev["smooth"]:
                            metrics["smooth_player_increment_mps"].append(math.dist(prev["smooth"], p["smooth"]) / (t-previous["time"]))
            for pid in set(active)-observed: close_visible(pid)
            for pid in observed:
                if pid not in active:
                    active[pid] = {"period": period, "start_time": t, "end_time": t, "frames": 1}
                else:
                    active[pid]["end_time"] = t; active[pid]["frames"] += 1
            metrics["valid_player_count"].append(n_valid)
            metrics["visible_player_count"].append(n_visible)
            metrics["estimated_player_count"].append(n_estimated)
            counts["frames_all_22_valid"] += n_valid == 22
            counts["frames_all_22_visible"] += n_visible == 22
            counts["frames_no_player_coordinates"] += n_valid == 0
            counts["ball_valid_frames"] += bool(f["ball"])
            counts["ball_visible_frames"] += bool(f["ball"] and f["ball"]["visibility"] == "VISIBLE")
            if isinstance(row.get("balls"), list) and len(row["balls"]) > 1: counts["multiple_ball_candidate_frames"] += 1
            if f["ball"] and f["ball_smooth"]:
                metrics["raw_smooth_ball_delta_m"].append(math.dist(f["ball"]["xy"], f["ball_smooth"]["xy"]))
                if f["ball"]["z"] is not None and f["ball_smooth"]["z"] is not None:
                    metrics["raw_smooth_ball_z_delta_m"].append(abs(f["ball"]["z"]-f["ball_smooth"]["z"]))
            if reason is None and f["ball"] and previous["ball"]:
                rate = math.dist(f["ball"]["xy"], previous["ball"]["xy"]) / (t-previous["time"])
                counts["ball_increment_warnings"] += rate > config.ball_jump_rate
                metrics["raw_ball_increment_mps"].append(rate)
            previous = f
    for pid in list(active): close_visible(pid)
    if global_run: segments.append(global_run | {"end_reason": "file_end"})
    alignment = []
    ta, pa, fa = np.asarray(times), np.asarray(periods), np.asarray(frame_numbers)
    for e in events:
        row = {"match_id": meta["match_id"], "event_row": e["audit_row"], "event_time": e.get("eventTime"),
               "period": (e.get("gameEvents") or {}).get("period"), "game_event_id": e.get("gameEventId"),
               "possession_event_id": e.get("possessionEventId"),
               "type": (e.get("possessionEvents") or {}).get("possessionEventType") or (e.get("gameEvents") or {}).get("gameEventType")}
        if e["audit_row"] in closest:
            row.update(closest[e["audit_row"]], status="clock_near")
        else:
            row["status"] = "no_same_period_frame_within_50ms"
            idx = np.flatnonzero(pa == row["period"])
            if len(idx) and number(row["event_time"]) is not None:
                k = idx[np.argmin(abs(ta[idx]-row["event_time"]))]
                row.update(frame=int(fa[k]), frame_time=float(ta[k]), delta_seconds=float(ta[k]-row["event_time"]))
        alignment.append(row)
    assessments = [assess_clip(w, alignment[w["event_row"]], config) for w in windows]
    for a, w in zip(assessments, windows):
        if a["status"] == "quality_candidate": eligible_ids.add(w["event_row"])
    metric_summaries = {k: summary(v) for k, v in metrics.items()}
    for s in segments: s["duration_seconds"] = s["end_time"]-s["start_time"]
    period_summary = []
    for p in sorted(set(periods)):
        tt = ta[pa == p]
        period_summary.append({"period": int(p), "rows": int(len(tt)), "start_video_s": float(tt.min()),
                               "end_video_s": float(tt.max()), "span_seconds": float(np.ptp(tt)),
                               "ordered": bool(np.all(np.diff(tt)>0))})
    result = {"metadata": meta, "tracking_metadata": {k: sorted(v) for k, v in metadata.items()},
              "counts": dict(counts), "visibility": dict(visibility), "confidence": dict(confidence),
              "metrics": metric_summaries, "periods": period_summary,
              "alignment": alignment, "continuous_segments": segments, "visible_runs": visible_runs,
              "roster": [r | {"tracking_entries": seen_shirts[key]} for key, r in roster.items()],
              "unmapped_tracking_keys": sorted(set(seen_shirts)-set(roster)), "candidates": assessments,
              "config": asdict(config), "supplier_smoothing_algorithm": "unknown",
              "supplier_smoothing_causality": "unknown", "causal_prediction_admission": "not_admitted"}
    quality = [i for i, a in enumerate(assessments) if a["status"] == "quality_candidate"]
    boundary = [i for i, a in enumerate(assessments) if a["status"] == "boundary_case"]
    selected = []
    for index in ([quality[0]] if quality else boundary[:1]) + boundary[:1]:
        if any(s["event_row"] == windows[index]["event_row"] for s in selected): continue
        selected.append(windows[index] | {"assessment": assessments[index], "metadata": meta})
    return result, selected
