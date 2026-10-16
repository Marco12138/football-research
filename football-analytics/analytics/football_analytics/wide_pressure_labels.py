"""Future-window label audit kept separate from causal candidate features."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from .causal_context import CausalContextCalibration
from .defensive_forces import GameArrays
from .wide_pressure import WidePressureConfig, finite_number, orient

ACTION_NAMES = {"pass": "传球", "carry": "持球推进代理", "other": "其他明确动作",
                "no_action": "窗口内无目标动作", "unknown": "无法判断"}
ACTION_TYPES = {"PASS", "BALL LOST", "BALL OUT", "SHOT", "FAULT RECEIVED", "CHALLENGE", "SET PIECE", "CARRY"}
PASS_ATTEMPTS = ("PASS", "CROSS", "THROUGH BALL", "DEEP BALL")


def text(value: Any) -> str:
    """Normalize nullable provider strings without inventing missing labels."""
    return "" if value is None or pd.isna(value) else str(value).strip()


def resolve_player(team: str, label: str, player_ids: list[str]) -> str | None:
    """Resolve anonymous provider shirt labels only against same-team tracking IDs."""
    candidates = [f"{team}-{label}", f"{team}-{label.removeprefix('Player')}"]
    return next((p for p in candidates if p in player_ids), None)


def map_action(kind: str, subtype: str) -> str | None:
    """Preserve failed-pass ambiguity rather than treating all losses as passes."""
    if kind == "PASS":
        return "pass"
    if kind in {"BALL LOST", "BALL OUT"}:
        if any(term in subtype for term in PASS_ATTEMPTS):
            return "pass"
        if "INTERCEPTION" in subtype:
            return "unknown"
        return "other"
    if kind in {"SHOT", "FAULT RECEIVED", "CHALLENGE", "SET PIECE"}:
        return "other"
    return None


def normalize_events(game: GameArrays, events: pd.DataFrame, config: WidePressureConfig) -> list[dict]:
    """Preserve every event and both clocks; never silently refine provider frames."""
    lookup = {(int(p), int(f)): i for i, (p, f) in enumerate(zip(game.period, game.frame))}
    normalized = []
    for order, (_, e) in enumerate(events.iterrows()):
        period, frame = finite_number(e.get("Period")), finite_number(e.get("Start Frame"))
        i = lookup.get((period, frame))
        raw_time = finite_number(e.get("Start Time [s]"))
        track_time = float(game.timestamp[i]) if i is not None else None
        status = "ok"
        if i is None:
            status = "frame_missing_or_period_mismatch"
        elif raw_time is None:
            status = "event_timestamp_missing"
        elif abs(raw_time-track_time) > config.alignment_tolerance_seconds:
            status = "clock_mismatch"
        team = text(e.get("Team"))
        actor = resolve_player(team, text(e.get("From")), game.player_ids)
        kind, subtype = text(e.get("Type")).upper(), text(e.get("Subtype")).upper()
        xy = [finite_number(e.get(k)) for k in ("Start X", "Start Y", "End X", "End Y")]
        end_f, end_t = finite_number(e.get("End Frame")), finite_number(e.get("End Time [s]"))
        end_i = lookup.get((period, end_f))
        end_track = float(game.timestamp[end_i]) if end_i is not None else None
        end_valid = (end_t is not None and end_track is not None and track_time is not None
                     and end_track >= track_time and abs(end_t-end_track) <= config.alignment_tolerance_seconds)
        normalized.append({"event_id": f"{game.game_id}:{order}", "match_id": game.game_id, "order": order,
                           "period": period, "frame": frame, "frame_index": i, "team": team, "player_id": actor,
                           "receiver_id": resolve_player(team, text(e.get("To")), game.player_ids),
                           "type": kind, "subtype": subtype, "action": map_action(kind, subtype),
                           "event_timestamp": raw_time, "timestamp": track_time if track_time is not None else raw_time,
                           "end_timestamp": end_track if end_valid else None,
                           "alignment_status": status, "end_alignment_status": "ok" if end_valid else "unknown",
                           "clock_delta_seconds": None if raw_time is None or track_time is None else track_time-raw_time,
                           "start": [xy[0]*105, xy[1]*68] if None not in xy[:2] else None,
                           "end": [xy[2]*105, xy[3]*68] if None not in xy[2:] else None,
                           "possible_failed_pass": kind in {"BALL LOST", "BALL OUT"} and ("INTERCEPTION" in subtype or any(t in subtype for t in PASS_ATTEMPTS))})
    return normalized


def label_origin(game: GameArrays, origin: dict, events: list[dict], owner: np.ndarray,
                 context: CausalContextCalibration, config: WidePressureConfig) -> dict:
    """Find the first supported action; incomplete observation never means no action."""
    t0, f0, j = origin["timestamp"], origin["frame_index"], origin["player_index"]
    deadline = t0+config.action_window_seconds
    window = np.flatnonzero((game.period == origin["period"]) & (game.timestamp > t0+1e-8) & (game.timestamp <= deadline+1e-8))
    full_indices = np.r_[f0, window]
    future_coverage = (np.all(np.diff(game.timestamp[full_indices]) <= config.maximum_gap_seconds)
                       and np.all(np.isfinite(game.xy[window, j])) and np.all(np.isfinite(game.ball[window])))
    candidates, evidence, reasons = [], [], []
    blocking_time, carry_time = None, None
    previous = f0
    for f in window:
        if game.timestamp[f]-game.timestamp[previous] > config.maximum_gap_seconds or not np.all(np.isfinite(game.xy[f, j])) or not np.all(np.isfinite(game.ball[f])):
            blocking_time = float(game.timestamp[previous]); reasons.append("tracking_gap_or_missing_coordinates"); break
        if owner[f] != j:
            blocking_time = float(game.timestamp[f]); reasons.append("possession_proxy_interrupted"); break
        if carry_time is None and np.linalg.norm(game.xy[f, j]-game.xy[f0, j]) >= config.carry_displacement_m:
            carry_time = float(game.timestamp[f])
        previous = f
    full_clock = bool(len(window) and abs(game.timestamp[window[-1]]-deadline) <= 0.5/game.fps+1e-8)
    if not full_clock:
        reasons.append("observation_ends_before_window")
        cutoff = float(game.timestamp[window[-1]]) if len(window) else t0
        blocking_time = min(blocking_time, cutoff) if blocking_time is not None else cutoff
    if carry_time is not None and (blocking_time is None or carry_time < blocking_time-1e-8):
        candidates.append({"timestamp": carry_time, "action": "carry", "source": "tracking_displacement_rule", "event": None})
    for e in events:
        if e["period"] != origin["period"] or e["player_id"] != origin["player_id"]:
            continue
        time = e["timestamp"]
        if time is None:
            if e["type"] in ACTION_TYPES:
                blocking_time = t0; reasons.append("unplaced_actor_event")
            continue
        if not t0 < time <= deadline+1e-8:
            continue
        evidence.append(e)
        if e["type"] == "CARRY":
            continue
        if e["action"] is not None:
            candidates.append({"timestamp": time, "action": e["action"] if e["alignment_status"] == "ok" else "unknown",
                               "source": "original_event" if e["alignment_status"] == "ok" else "unknown", "event": e})
    candidates.sort(key=lambda r: (r["timestamp"], r["event"]["order"] if r["event"] else -1))
    selected = None
    if candidates and (blocking_time is None or candidates[0]["timestamp"] <= blocking_time+1e-8):
        earliest = candidates[0]["timestamp"]
        tied = [r for r in candidates if abs(r["timestamp"]-earliest) < 1e-8]
        selected = tied[0]
        if len({r["action"] for r in tied}) > 1:
            selected = selected | {"action": "unknown", "source": "unknown"}
            reasons.append("simultaneous_action_conflict")
        elif len(tied) > 1:
            types = {r["event"]["type"] for r in tied if r["event"]}
            if "PASS" in types and types & {"BALL LOST", "BALL OUT"}:
                reasons.append("simultaneous_outcome_conflict")
    if selected is None:
        selected = {"action": "no_action" if blocking_time is None and full_clock else "unknown",
                    "timestamp": deadline if blocking_time is None else blocking_time, "source": "geometry_rule", "event": None}
    event = selected["event"]
    if selected["action"] == "unknown" and event:
        reasons.append("failed_pass_or_receiving_duel" if event["possible_failed_pass"] else "event_alignment_or_semantic_ambiguity")
    result = {"case_id": origin["case_id"], "match_id": origin["match_id"], "action": selected["action"],
              "action_source": selected["source"], "action_time": selected["timestamp"],
              "label_status": "ambiguous" if selected["action"] == "unknown" else "provisional",
              "raw_event_type": event["type"] if event else None, "raw_subtype": event["subtype"] if event else None,
              "event_id": event["event_id"] if event else None, "evidence": evidence, "reasons": sorted(set(reasons)),
              "window_complete": bool(full_clock and future_coverage),
              "possible_failed_pass": bool(event and event["possible_failed_pass"]),
              "delta_x_m": None, "delta_center_m": None, "direction_source": "unknown", "endpoint_kind": "unknown",
              "intended_endpoint": None, "intended_endpoint_source": "unknown", "outcome": "unknown",
              "outcome_source": "unknown", "receiver_id": event["receiver_id"] if event else None,
              "receiver_role": context.groups.get(event["receiver_id"], "unknown") if event else "unknown",
              "receiver_role_source": context.provenance["role_source"] if event and event["receiver_id"] in context.groups else "unknown"}
    if event and event["end_timestamp"] is not None and event["end_timestamp"] <= deadline+1e-8:
        if event["type"] in {"BALL LOST", "BALL OUT"}:
            result.update(outcome="failure", outcome_source="original_event")
        elif event["type"] == "PASS":
            result.update(outcome="failure" if "OFFSIDE" in event["subtype"] else "same_team_transfer",
                          outcome_source="original_event_definition")
        elif event["subtype"]:
            result.update(outcome=event["subtype"], outcome_source="original_event")
        if result["action"] == "pass" and event["start"] is not None and event["end"] is not None:
            start, end = orient(event["start"], origin["own_goal_x"]), orient(event["end"], origin["own_goal_x"])
            result.update(delta_x_m=float(end[0]-start[0]), delta_center_m=float(abs(start[1]-34)-abs(end[1]-34)),
                          direction_source="original_event_endpoint_geometry", endpoint_kind="provider_event_endpoint_not_intent")
    if "simultaneous_outcome_conflict" in reasons:
        result.update(outcome="unknown", outcome_source="conflicting_original_events",
                      delta_x_m=None, delta_center_m=None, direction_source="unknown", endpoint_kind="unknown")
    return result
