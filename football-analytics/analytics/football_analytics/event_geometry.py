"""Causal receipt-time features and source-isolated next-action comparisons."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, asdict
import math
from typing import Any
import numpy as np

from . import team_style as ts

RUN = "20261018-event-geometry-v1a"
VERSION = "receipt-next-recorded-action-v1"
CLASSES = ("forward_pass", "other_pass", "shot_or_dribble", "no_recorded_target")
LABELS = ("向前传球", "横传或回传", "射门或过人事件", "窗口内无目标动作记录")
EVENT_FEATURES = ("x", "y", "touchline_distance", "period", "clock", "home", "leverkusen", "score_difference",
                  "team_pass10", "team_carry10", "team_shot10", "team_dribble10", "actor_pass10", "actor_carry10")
QUALITY_FEATURES = ("visible_teammates", "visible_opponents", "visible_area_fraction")
GEOMETRY_FEATURES = ("nearest_opponent", "opponents5", "opponents10", "nearest_teammate", "forward_support_fraction",
                     "best_lane_clearance", "mean_lane_clearance", "mean_receiver_clearance")
ARMS = {"events": EVENT_FEATURES, "events_visibility": EVENT_FEATURES+QUALITY_FEATURES,
        "events_geometry": EVENT_FEATURES+QUALITY_FEATURES+GEOMETRY_FEATURES}


@dataclass(frozen=True)
class BridgeConfig:
    """Exploratory constants in native seconds and StatsBomb coordinate units."""
    window_seconds: float = 5.
    minimum_lead_seconds: float = .2
    history_seconds: float = 10.
    actor_tolerance: float = 2.
    forward_delta: float = 5.
    seed: int = 20261021
    bootstrap_draws: int = 2000
    minimum_matches: int = 20
    minimum_per_match: int = 100
    minimum_per_class: int = 100
    minimum_class_matches: int = 10
    c_grid: tuple[float, ...] = (.1, 1., 10.)


def segment_distance(point: np.ndarray, start: np.ndarray, end: np.ndarray) -> float:
    """Continuous point-to-segment distance; coincident endpoints remain defined."""
    delta = end-start
    u = float(np.clip(np.dot(point-start, delta)/np.dot(delta, delta), 0., 1.)) if np.dot(delta, delta) else 0.
    return float(np.linalg.norm(point-start-u*delta))


def geometry(anchor: dict, snapshot: dict | None, config: BridgeConfig) -> tuple[dict, str | None]:
    """Use only this event's observed snapshot; no identity matching or velocity inference."""
    if snapshot is None:
        return {}, "missing_360"
    players = snapshot.get("freeze_frame", [])
    if not players or any(ts.point(p.get("location")) is None for p in players):
        return {}, "invalid_snapshot_positions"
    actors = [p for p in players if p.get("actor")]
    if len(actors) != 1 or not actors[0].get("teammate"):
        return {}, "actor_not_unique"
    origin = np.asarray(anchor["start"], dtype=float)
    if np.linalg.norm(np.asarray(actors[0]["location"])-origin) > config.actor_tolerance:
        return {}, "actor_position_mismatch"
    mates = [np.asarray(p["location"]) for p in players if p.get("teammate") and not p.get("actor")]
    opponents = [np.asarray(p["location"]) for p in players if not p.get("teammate")]
    if len(mates) < 1 or len(opponents) < 3:
        return {}, "insufficient_visible_players"
    area = snapshot.get("visible_area", [])
    if len(area) < 6 or len(area) % 2 or any(ts.finite(v) is None for v in area):
        return {}, "invalid_visible_area"
    poly = np.asarray(area).reshape(-1, 2)
    area_fraction = abs(np.dot(poly[:, 0], np.roll(poly[:, 1], 1))-np.dot(poly[:, 1], np.roll(poly[:, 0], 1)))/2/(120*80)
    if not 0 < area_fraction <= 1.001:
        return {}, "invalid_visible_area"
    distances = [float(np.linalg.norm(p-origin)) for p in opponents]
    lanes = [min(segment_distance(d, origin, r) for d in opponents) for r in mates]
    receivers = [min(float(np.linalg.norm(d-r)) for d in opponents) for r in mates]
    return {"visible_teammates": float(len(mates)), "visible_opponents": float(len(opponents)),
            "visible_area_fraction": float(area_fraction), "nearest_opponent": min(distances),
            "opponents5": float(sum(d <= 5 for d in distances)), "opponents10": float(sum(d <= 10 for d in distances)),
            "nearest_teammate": min(float(np.linalg.norm(p-origin)) for p in mates),
            "forward_support_fraction": sum(p[0] > origin[0] for p in mates)/len(mates),
            "best_lane_clearance": max(lanes), "mean_lane_clearance": float(np.mean(lanes)),
            "mean_receiver_clearance": float(np.mean(receivers))}, None


def event_features(anchor: dict, history: list[dict], raw_by_id: dict, match: dict, config: BridgeConfig) -> dict:
    """Construct an explicit feature allowlist using completed historical events only."""
    t = anchor["seconds"]; team = anchor["team"]
    home = team == match["home_team"]["home_team_name"]
    score = anchor["score_before"]
    x, y = anchor["start"]
    result = dict(zip(EVENT_FEATURES, [x, y, min(y, 80-y), anchor["period"], t/2700,
                 float(home), float(team == ts.TEAM), (score[0]-score[1])*(1 if home else -1), 0., 0., 0., 0., 0., 0.]))
    for r in history:
        duration = ts.finite(raw_by_id[r["event_id"]].get("duration", 0))
        if (r["period"] != anchor["period"] or r["seconds"] is None or r["team"] != team or duration is None
                or duration < 0 or not t-config.history_seconds <= r["seconds"] < t
                or r["seconds"]+duration >= t):
            continue
        kind = (r["type"] or "").lower()
        key = "team_"+kind+"10"
        if key in result:
            result[key] += 1.
        key = "actor_"+kind+"10"
        if key in result and r["player_id"] == anchor["player_id"]:
            result[key] += 1.
    return result


def next_label(anchor: dict, later: list[dict], period_end: float, config: BridgeConfig) -> tuple[str | None, str | None, dict | None]:
    """Future records produce labels only, including failures and censored windows."""
    t = anchor["seconds"]
    if period_end < t+config.window_seconds:
        return None, "censored", None
    for r in later:
        if r["period"] != anchor["period"]:
            break
        if r["seconds"] is None:
            return None, "unknown_future_time", None
        if r["seconds"] > t+config.window_seconds:
            break
        if r["player_id"] != anchor["player_id"] or r["possession_id"] != anchor["possession_id"]:
            continue
        if r["type"] not in {"Pass", "Shot", "Dribble"}:
            continue
        if r["seconds"]-t < config.minimum_lead_seconds:
            return None, "insufficient_lead", r
        if r["type"] == "Pass":
            if r["start"] is None or r["end"] is None:
                return None, "unknown_pass_coordinates", r
            return "forward_pass" if r["end"][0]-r["start"][0] >= config.forward_delta else "other_pass", None, r
        return "shot_or_dribble", None, r
    return "no_recorded_target", None, None


def extract_match(raw: list[dict], snapshots: list[dict], match: dict, config: BridgeConfig,
                  reference_team: str = ts.TEAM) -> tuple[list[dict], list[dict], dict]:
    """Audit all receipt candidates and retain identical complete-case rows for every arm."""
    rows, original_quality = ts.normalize(raw, match, reference_team=reference_team)
    frame_ids = [f.get("event_uuid") for f in snapshots]
    events = {e["id"]: e for e in raw}
    orphan = sorted(i for i in frame_ids if i not in events)
    duplicates = sorted(i for i, n in Counter(frame_ids).items() if n > 1)
    quarantined = bool(orphan or duplicates)
    frames = {} if quarantined else dict(zip(frame_ids, snapshots))
    period_end = {p: max((r["seconds"] for r in rows if r["period"] == p and r["seconds"] is not None), default=0.) for p in (1, 2)}
    selected, audit, last = [], [], {}
    counts = Counter()
    for i, r in enumerate(rows):
        if r["type"] != "Ball Receipt*" or r["period"] not in {1, 2}:
            continue
        record = {"match_id": match["match_id"], "event_id": r["event_id"], "period": r["period"],
                  "seconds": r["seconds"], "team": r["team"], "player": r["player"], "label": None}
        counts["raw_receipts"] += 1
        reason = None
        if r["start"] is None or r["seconds"] is None or r["player_id"] is None or r["possession_id"] is None:
            reason = "invalid_anchor"
        elif original_quality["nonmonotone_timestamps"]:
            reason = "nonmonotone_match_time"
        else:
            key = (r["period"], r["possession_id"], r["player_id"])
            if r["seconds"]-last.get(key, -1e9) < config.window_seconds:
                reason = "deduplicated_receipt"
            else:
                last[key] = r["seconds"]
        if reason is None:
            counts["eligible_anchor"] += 1
            label, label_error, target = next_label(r, rows[i+1:], period_end[r["period"]], config)
            record["label"] = label; record["label_error"] = label_error
            g, geometry_error = geometry(r, frames.get(r["event_id"]), config)
            record["geometry_error"] = geometry_error
            counts["uuid_joined"] += int(r["event_id"] in frames)
            counts["valid_label"] += int(label_error is None)
            counts["valid_geometry"] += int(geometry_error is None)
            reason = label_error or geometry_error
            if reason is None:
                e = event_features(r, rows[:i], events, match, config)
                sample = {**record, "date": match["match_date"], "player_id": r["player_id"],
                    "possession_id": r["possession_id"], "timestamp": r["timestamp"], "index": r["index"],
                    "target_id": target["event_id"] if target else None,
                    "target_outcome": target["outcome"] if target else None,
                    "lead_seconds": target["seconds"]-r["seconds"] if target else None,
                    "features": e | g, "input_sha256": ts.digest(e | g), "source": "StatsBomb360"}
                selected.append(sample); counts["scorable"] += 1; counts["class_"+label] += 1
        record["status"] = reason or "scorable"; audit.append(record)
        if reason:
            counts["excluded_"+reason] += 1
    return selected, audit, {"source": "StatsBomb360", "match_id": match["match_id"], "date": match["match_date"],
                            "events": len(raw), "snapshots": len(snapshots),
                            "uuid_join_rate": sum(i in events for i in frame_ids)/len(frame_ids) if frame_ids else None,
                            "quarantined": quarantined, "orphan_uuid_count": len(orphan),
                            "duplicate_uuid_count": len(duplicates),
                            "time_anomalies": original_quality["nonmonotone_timestamps"], **counts}


def row_hash(rows: list[dict]) -> str:
    """Identify the paired scoring population independently of model probabilities."""
    return ts.digest([(r["match_id"], r["event_id"], r["label"], r["input_sha256"]) for r in rows])


def eligibility(rows: list[dict], audit: list[dict], config: BridgeConfig) -> dict:
    """Check fixed support requirements without model results or class regrouping."""
    matches = Counter(r["match_id"] for r in rows)
    labels = Counter(r["label"] for r in rows)
    support = {k: len({r["match_id"] for r in rows if r["label"] == k}) for k in CLASSES}
    failures = []
    if len(matches) < config.minimum_matches:
        failures.append("insufficient_matches")
    if any(n < config.minimum_per_match for n in matches.values()):
        failures.append("insufficient_match_samples")
    if any(labels[k] < config.minimum_per_class or support[k] < config.minimum_class_matches for k in CLASSES):
        failures.append("insufficient_class_support")
    return {"passed": not failures, "failures": failures, "matches": len(matches), "audited_matches": len(audit),
            "unscorable_matches": [r["match_id"] for r in audit if r["match_id"] not in matches], "samples": len(rows),
            "labels": dict(labels), "class_matches": support, "paired_row_sha256": row_hash(rows)}


def representative_cases(rows: list[dict], seed: int) -> list[dict]:
    """Choose two examples per fixed class before looking at any fitted result."""
    rng = np.random.default_rng(seed); result = []; used = set()
    for label in CLASSES:
        candidates = sorted((r for r in rows if r["label"] == label), key=lambda r: (r["match_id"], r["index"]))
        for idx in rng.permutation(len(candidates)):
            r = candidates[int(idx)]
            if r["match_id"] in used:
                continue
            result.append({"event_id": r["event_id"], "match_id": r["match_id"], "group": "representative", "label": label})
            used.add(r["match_id"])
            if sum(c["label"] == label for c in result) == 2:
                break
    return result


def metrics(y: np.ndarray, probability: np.ndarray) -> dict:
    """Multiclass Brier sums classes, while macro F1 retains all four classes."""
    pred = probability.argmax(axis=1); confusion = np.zeros((len(CLASSES), len(CLASSES)), dtype=int)
    for a, b in zip(y, pred):
        confusion[a, b] += 1
    recalls, f1 = [], []
    for k in range(len(CLASSES)):
        tp = confusion[k, k]; actual = confusion[k].sum(); guessed = confusion[:, k].sum()
        recalls.append(float(tp/actual) if actual else None)
        f1.append(float(2*tp/(actual+guessed)) if actual+guessed else 0.)
    return {"n": len(y), "log_loss": float(-np.log(np.maximum(probability[np.arange(len(y)), y], 1e-15)).mean()),
            "brier": float(np.square(probability-np.eye(len(CLASSES))[y]).sum(axis=1).mean()),
            "macro_f1": float(np.mean(f1)), "accuracy": float(np.mean(pred == y)),
            "recall": recalls, "confusion": confusion.tolist()}


def bootstrap_difference(values: list[float], config: BridgeConfig) -> dict:
    """Resample held-out matches, not receipt rows or adjacent snapshots."""
    a = np.asarray(values); rng = np.random.default_rng(config.seed)
    draws = np.mean(a[rng.integers(0, len(a), size=(config.bootstrap_draws, len(a)))], axis=1)
    return {"difference": float(a.mean()), "interval": np.quantile(draws, [.025, .975]).tolist(),
            "positive_matches": int((a > 0).sum()), "matches": len(a), "unit": "paired_held_out_match"}
