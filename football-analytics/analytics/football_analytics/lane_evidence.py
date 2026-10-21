"""Retrospective pass/lane comparison, separate from causal origin geometry."""
from __future__ import annotations

import math
import hashlib
from pathlib import Path
from . import passing_structure as graph

VERSION = "lane-evidence-v1"
RUN = "20261021-lane-evidence-v1"
MAX_LAG = .08000001


def lane_at(case: dict, index: int | None, receiver: str | None) -> dict:
    """Expose a causal current-frame reading; never fill gaps with older valid frames."""
    if index is None:
        return {"status": "no_prior_frame", "frame_index": None, "timestamp": None, "lane": None}
    row = graph.diagnostic_frame(case, index)
    lane = next((l for l in row["lanes"] if l["receiver_id"] == receiver), None)
    status = (row["status"] if row["status"] != "ok" else row["local_reason"]
              if row["local_status"] != "ok" else "unknown_receiver" if not receiver
              else "ok" if lane else "receiver_unavailable")
    return {"status": status, "frame_index": index, "timestamp": row["timestamp"], "lane": lane,
            "input_sha256": row["input_sha256"], "quality": row["quality"]}


def finite_time(value: object) -> bool:
    """Accept finite numeric timestamps, excluding absent provider values."""
    return isinstance(value, (float, int)) and math.isfinite(value)


def compare_case(case: dict) -> dict:
    """Retain all eligible provider evidence and explicit no-pass cases, without ranking."""
    frames = case["frames"]
    if any(not finite_time(f["timestamp"]) for f in frames) or any(
            b["timestamp"] <= a["timestamp"] for a, b in zip(frames, frames[1:])):
        raise ValueError("Invalid native chronology; comparison aborted, source unchanged")
    origin_index = next((i for i in range(len(frames)-1, -1, -1) if frames[i]["timestamp"] <= case["timestamp"]), None)
    evidence = case.get("label", {}).get("evidence", [])
    eligible = [e for e in evidence if (e.get("type") == "PASS" or e.get("possible_failed_pass"))
                and e.get("player_id") == case["player_id"] and e.get("team") == case["team"]
                and finite_time(e.get("timestamp")) and case["timestamp"] <= e["timestamp"] <= case["end_time"]]
    eligible.sort(key=lambda e: (e["timestamp"], str(e.get("event_id", ""))))
    rows, seen = [], set()
    for event in eligible:
        event_id = event.get("event_id")
        if event_id in seen:
            continue
        seen.add(event_id)
        receiver = event.get("receiver_id")
        before = next((i for i in range(len(frames)-1, -1, -1) if frames[i]["timestamp"] < event["timestamp"]), None)
        pre = lane_at(case, before, receiver)
        lag = event["timestamp"]-pre["timestamp"] if pre["timestamp"] is not None else None
        if lag is not None and lag > MAX_LAG:
            pre = pre | {"status": "pre_action_gap", "lane": None}
        if event.get("alignment_status") != "ok":
            pre = pre | {"status": "event_alignment_unconfirmed", "lane": None}
        def oriented(point: object) -> list | None:
            """Apply the same attack-right transform as frozen tracking, without clipping."""
            if not isinstance(point, list) or len(point) != 2 or not all(finite_time(v) for v in point):
                return None
            return point if case["own_goal_x"] == 0 else [105-point[0], 68-point[1]]
        origin = lane_at(case, origin_index, receiver)
        row = {"comparison_id": graph.digest([case["case_id"], event_id, VERSION])[:24],
               "event_id": event_id, "event_time": event["timestamp"], "receiver_id": receiver,
               "event_type": event.get("type"), "event_subtype": event.get("subtype"),
               "possible_failed_pass": bool(event.get("possible_failed_pass")),
               "event_alignment": event.get("alignment_status", "unknown"),
               "clock_delta_seconds": event.get("clock_delta_seconds"),
               "event_start": oriented(event.get("start")), "event_end": oriented(event.get("end")),
               "endpoint_interpretation": "provider_record_not_intended_target",
               "outcome": case["label"].get("outcome", "unknown") if case["label"].get("event_id") == event_id else "unknown",
               "outcome_source": case["label"].get("outcome_source", "unknown") if case["label"].get("event_id") == event_id else "unknown",
               "origin": origin, "pre_action": pre, "pre_action_lag_seconds": lag,
               "status": "comparable" if pre["status"] == "ok" else pre["status"],
               "counterexample_candidate": bool(pre.get("lane") and pre["lane"]["near_lane"]),
               "review_status": "pending", "label_source": "frozen_provider_event_evidence"}
        rows.append(row)
    if not rows:
        rows.append({"comparison_id": graph.digest([case["case_id"], None, VERSION])[:24], "event_id": None,
                     "event_time": None, "receiver_id": None, "status": "no_pass_in_frozen_evidence",
                     "counterexample_candidate": False, "review_status": "pending", "origin": None, "pre_action": None})
    result = {"version": VERSION, "run_id": RUN, "source_run": case["run_id"], "case_id": case["case_id"],
              "analysis_id": case["analysis_id"], "revision": case["revision"], "match_id": case["match_id"],
              "carrier_id": case["player_id"], "presser_id": case["defender_id"], "origin_time": case["timestamp"],
              "source_sha256": graph.digest(case), "original_label": case["label"], "comparisons": rows,
              "implementation_sha256": hashlib.sha256(Path(__file__).read_bytes()+Path(graph.__file__).read_bytes()).hexdigest(),
              "scope": "retrospective_evidence_not_pass_quality_or_accuracy", "synchronized_video": False}
    result["comparison_sha256"] = graph.digest(result)
    return result
