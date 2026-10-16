"""Causal, match-local wide possession candidates, without action prediction."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
from typing import Any

import numpy as np

from .causal_context import CausalContextCalibration
from .defensive_forces import GameArrays, derive_causal_velocities


@dataclass(frozen=True)
class WidePressureConfig:
    """Exploratory metre/second thresholds frozen before full extraction."""

    pitch_length: float = 105.0
    pitch_width: float = 68.0
    wide_band_m: float = 12.0
    possession_radius_m: float = 2.0
    possession_margin_m: float = 0.25
    stable_seconds: float = 0.4
    pressure_radius_m: float = 5.0
    second_defender_margin_m: float = 2.0
    second_defender_far_m: float = 8.0
    maximum_gap_seconds: float = 0.08000001
    alignment_tolerance_seconds: float = 0.08000001
    reentry_absence_seconds: float = 1.0
    minimum_origin_spacing_seconds: float = 6.0
    action_window_seconds: float = 3.0
    carry_displacement_m: float = 3.0
    context_before_seconds: float = 1.0
    context_after_seconds: float = 4.0
    velocity_history_seconds: float = 0.2
    maximum_speed_mps: float = 12.0
    samples_per_match_side: int = 4
    seed: int = 20260928

    def to_dict(self) -> dict[str, Any]:
        """Serialize all parameters with their non-calibrated provenance."""
        return asdict(self) | {"parameter_source": "frozen_exploratory_engineering_rules"}


def digest(value: Any) -> str:
    """Hash deterministic JSON without silent NaN serialization."""
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False).encode()).hexdigest()


def finite_number(value: Any) -> float | None:
    """Return a finite scalar or an explicit missing value."""
    try:
        result = float(value)
    except (ValueError, TypeError):
        return None
    return result if np.isfinite(result) else None


def orient(point: np.ndarray, own_goal_x: float, vector: bool = False) -> np.ndarray:
    """Rotate positions or vectors so the attacking goal is always to the right."""
    if own_goal_x not in (0.0, 105.0):
        raise ValueError("Unknown attack direction")
    value = np.asarray(point, dtype=float)
    return value.copy() if own_goal_x == 0 else -value if vector else np.array([105., 68.])-value


def validate_tracking(game: GameArrays, config: WidePressureConfig) -> dict[str, Any]:
    """Describe native coverage and reject ambiguous clocks without sorting them."""
    errors, periods = [], []
    if len(set(game.player_ids)) != len(game.player_ids):
        errors.append("duplicate_player_ids")
    if not np.all(np.isfinite(game.timestamp)):
        errors.append("nonfinite_timestamps")
    if np.any(np.diff(game.period) < 0):
        errors.append("period_order_reversal")
    for period in np.unique(game.period):
        mask = game.period == period
        t, f = game.timestamp[mask], game.frame[mask]
        dt = np.diff(t)
        duplicate = int(np.sum(dt == 0))
        reversed_count = int(np.sum(dt < 0))
        if duplicate or reversed_count or len(np.unique(f)) != len(f) or np.any(np.diff(f) <= 0):
            errors.append(f"ambiguous_clock_period_{period}")
        periods.append({"period": int(period), "rows": int(mask.sum()),
                        "median_dt_seconds": finite_number(np.median(dt)) if len(dt) else None,
                        "duplicates": duplicate, "reversed": reversed_count,
                        "gaps": int(np.sum(dt > config.maximum_gap_seconds)),
                        "start": finite_number(t[0]), "end": finite_number(t[-1])})
    counts = np.all(np.isfinite(game.xy), axis=2).sum(axis=1)
    return {"match_id": game.game_id, "status": "failed" if errors else "ok", "errors": errors,
            "native_fps": game.fps, "rows": len(game.frame), "periods": periods,
            "ball_finite_rows": int(np.all(np.isfinite(game.ball), axis=1).sum()),
            "visible_players_min": int(counts.min()), "visible_players_max": int(counts.max()),
            "provider_smoothing": "unknown", "provider_detection_flags": "unknown",
            "stable_identity_scope": "match_local", "synchronized_video": False}


def possession_proxy(game: GameArrays, config: WidePressureConfig) -> np.ndarray:
    """Identify a unique nearby player using only this frame's coordinates."""
    d = np.linalg.norm(game.xy-game.ball[:, None, :], axis=2)
    inside = np.all((game.ball >= 0) & (game.ball <= [105., 68.]), axis=1)
    player_inside = np.all((game.xy >= 0) & (game.xy <= [105., 68.]), axis=2)
    d = np.where(np.isfinite(d) & player_inside, d, np.inf)
    order = np.argsort(d, axis=1, kind="stable")
    first, second = np.take_along_axis(d, order[:, :2], axis=1).T
    margin = np.full(len(d), -np.inf)
    np.subtract(second, first, out=margin, where=np.isfinite(first))
    eligible = inside & (first <= config.possession_radius_m) & (margin >= config.possession_margin_m)
    return np.where(eligible, order[:, 0], -1)


def closing_speed(position: np.ndarray, opponent: np.ndarray, velocity: np.ndarray,
                  other_velocity: np.ndarray) -> float | None:
    """Compute minus the radial relative velocity; positive means approaching."""
    delta = opponent-position
    distance = np.linalg.norm(delta)
    if distance <= 1e-8 or not np.all(np.isfinite([velocity, other_velocity])):
        return None
    return float(-np.dot(delta, other_velocity-velocity)/distance)


def extract_candidates(game: GameArrays, context: CausalContextCalibration,
                       config: WidePressureConfig) -> tuple[list[dict], list[dict], dict, np.ndarray]:
    """Scan forwards once; future outcomes never affect origins or their features."""
    audit = validate_tracking(game, config)
    if audit["status"] != "ok":
        raise ValueError("Unsafe tracking clock: "+", ".join(audit["errors"]))
    owner = possession_proxy(game, config)
    velocity = derive_causal_velocities(game.xy, game.timestamp, game.period,
                                      history_seconds=config.velocity_history_seconds,
                                      max_speed=config.maximum_speed_mps)
    rows, origins = [], []
    teams = np.array(game.teams)
    last_seen, last_anchor, episode, used = {}, {}, {}, set()
    previous_owner, stable_start, previous_period = -1, 0., None
    counts = {"raw_candidate_frames": 0, "stable_candidate_frames": 0,
              "coordinate_direction_clock_valid_frames": 0, "deduplicated_episodes": 0}
    reasons: dict[str, int] = {}
    for f, (time, period, j) in enumerate(zip(game.timestamp, game.period, owner)):
        if period != previous_period:
            last_seen, last_anchor, episode, used = {}, {}, {}, set()
            previous_owner = -1
        contiguous = f > 0 and period == previous_period and time-game.timestamp[f-1] <= config.maximum_gap_seconds
        if j != previous_owner or not contiguous:
            stable_start = float(time)
        previous_owner, previous_period = int(j), period
        if j < 0:
            continue
        j = int(j)
        if j not in last_seen or time-last_seen[j] >= config.reentry_absence_seconds:
            episode[j] = episode.get(j, 0)+1
        last_seen[j] = time
        pos = game.xy[f, j]
        if min(pos[1], 68-pos[1]) > config.wide_band_m:
            continue
        opponent_slots = np.flatnonzero((teams != teams[j]) & np.all(np.isfinite(game.xy[f]), axis=1))
        if not len(opponent_slots):
            continue
        ds = np.linalg.norm(game.xy[f, opponent_slots]-pos, axis=1)
        ordered = sorted(zip(ds, opponent_slots), key=lambda item: (item[0], game.player_ids[item[1]]))
        d1, defender = ordered[0]
        if d1 > config.pressure_radius_m:
            continue
        counts["raw_candidate_frames"] += 1
        reason = "accepted"
        if time-stable_start+1e-8 < config.stable_seconds:
            reason = "insufficient_stable_history"
        else:
            counts["stable_candidate_frames"] += 1
            goal = context.goal_sides.get((game.teams[j], int(period)))
            if not context.eligible_frame_mask[f]:
                reason = "opening_calibration"
            elif goal is None:
                reason = "unknown_direction"
            else:
                counts["coordinate_direction_clock_valid_frames"] += 1
                if (j, episode[j]) in used:
                    reason = "same_possession_episode"
                elif time-last_anchor.get(j, -np.inf) < config.minimum_origin_spacing_seconds:
                    reason = "origin_spacing"
        rows.append({"match_id": game.game_id, "period": int(period), "frame_index": f,
                     "frame": int(game.frame[f]), "timestamp": float(time), "player_id": game.player_ids[j],
                     "episode": episode[j], "status": reason})
        reasons[reason] = reasons.get(reason, 0)+1
        if reason != "accepted":
            continue
        used.add((j, episode[j])); last_anchor[j] = time
        goal = context.goal_sides[(game.teams[j], int(period))]
        p, v = orient(pos, goal), orient(velocity[f, j], goal, vector=True)
        ball = orient(game.ball[f], goal)
        d2, second = ordered[1] if len(ordered) > 1 else (None, None)
        supports = np.flatnonzero((teams == teams[j]) & np.all(np.isfinite(game.xy[f]), axis=1) & (np.arange(len(teams)) != j))
        support = sorted(supports, key=lambda k: (np.linalg.norm(game.xy[f, k]-pos), game.player_ids[k]))[:3]
        origin = {"source": "Metrica", "match_id": game.game_id, "period": int(period), "frame_index": f,
                  "frame": int(game.frame[f]), "timestamp": float(time), "player_index": j,
                  "player_id": game.player_ids[j], "team": game.teams[j], "episode": episode[j],
                  "case_id": digest([game.game_id, int(period), game.player_ids[j], int(game.frame[f])])[:20],
                  "x": float(p[0]), "y": float(p[1]), "ball_x": float(ball[0]), "ball_y": float(ball[1]),
                  "vx": finite_number(v[0]), "vy": finite_number(v[1]), "own_goal_x": goal,
                  "side": "left" if p[1] < 34 else "right", "raw_sideline": "top" if pos[1] < 34 else "bottom",
                  "ball_distance_m": float(np.linalg.norm(game.ball[f]-pos)),
                  "defender_id": game.player_ids[defender], "defender_distance_m": float(d1),
                  "closing_speed_mps": closing_speed(pos, game.xy[f, defender], velocity[f, j], velocity[f, defender]),
                  "second_defender_id": game.player_ids[second] if second is not None else None,
                  "second_defender_distance_m": finite_number(d2),
                  "second_closing_speed_mps": closing_speed(pos, game.xy[f, second], velocity[f, j], velocity[f, second]) if second is not None else None,
                  "one_v_one_geometry": None if d2 is None else bool(d2-d1 >= config.second_defender_margin_m or d2 > config.second_defender_far_m),
                  "support_players": [{"id": game.player_ids[k], "distance_m": float(np.linalg.norm(game.xy[f, k]-pos)),
                                       "position": orient(game.xy[f, k], goal).tolist()} for k in support],
                  "role": context.groups.get(game.player_ids[j], "unknown"),
                  "role_source": context.provenance["role_source"] if game.player_ids[j] in context.groups else "unknown",
                  "direction_source": context.provenance["direction_source"],
                  "possession_source": "causal_nearest_ball_geometry", "pressure_source": "distance_candidate_not_verified_pressure",
                  "observed_player_count": int(np.all(np.isfinite(game.xy[f]), axis=1).sum())}
        origins.append(origin)
    counts["deduplicated_episodes"] = len(origins)
    return origins, rows, {"match_id": game.game_id, **counts, "reasons": reasons}, owner


def sample_cases(origins: list[dict], config: WidePressureConfig) -> tuple[list[dict], list[dict]]:
    """Select fixed match/side strata without inspecting any future action labels."""
    selected, strata = [], []
    for match in ("sample-game-1", "sample-game-2", "sample-game-3"):
        for side in ("left", "right"):
            pool = [r for r in origins if r["match_id"] == match and r["side"] == side]
            rows = sorted(pool, key=lambda r: (digest([config.seed, r["case_id"]]), r["case_id"]))[:config.samples_per_match_side]
            selected.extend(rows)
            strata.append({"match_id": match, "side": side, "population": len(pool), "sampled": len(rows),
                           "shortage": max(0, config.samples_per_match_side-len(rows))})
    return selected, strata


def playback_case(game: GameArrays, origin: dict, config: WidePressureConfig) -> dict:
    """Export native independent observations with stable IDs and no synthetic frames."""
    start, end = origin["timestamp"]-config.context_before_seconds, origin["timestamp"]+config.context_after_seconds
    indices = np.flatnonzero((game.period == origin["period"]) & (game.timestamp >= start-1e-8) & (game.timestamp <= end+1e-8))
    frames = []
    for f in indices:
        players = [{"id": pid, "team": team, "x": float(p[0]), "y": float(p[1])}
                   for k, (pid, team) in enumerate(zip(game.player_ids, game.teams))
                   if np.all(np.isfinite(game.xy[f, k]))
                   for p in [orient(game.xy[f, k], origin["own_goal_x"])]]
        frames.append({"timestamp": float(game.timestamp[f]), "frame": int(game.frame[f]), "players": players,
                       "ball": orient(game.ball[f], origin["own_goal_x"]).tolist() if np.all(np.isfinite(game.ball[f])) else None})
    return {**origin, "frames": frames, "start_time": frames[0]["timestamp"], "end_time": frames[-1]["timestamp"],
            "quality": {"native_fps": game.fps, "synchronized_video": False, "provider_smoothing": "unknown",
                        "interpolated_frames": 0, "frame_count": len(frames), "coordinate_units": "metres_105x68"}}
