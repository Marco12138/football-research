"""Isolated goal-cover ratio experiment, preserving the historical Phase-2 function."""

from __future__ import annotations

from typing import Any, Mapping

import numpy as np

from .defensive_forces import _unit, _decay
from .defensive_forces_phase2 import SCALE_CANDIDATES, phase2_force_features

RATIOS = (.30, .45, .62, .75, .90)
TIE_PRIORITY = (.62, .45, .75, .30, .90)
SEED = 20260921


def ratio_features(position: np.ndarray, velocity: np.ndarray, group: str, teammates: np.ndarray,
                   opponents: np.ndarray, ball: np.ndarray, goal_x: float,
                   ratios: tuple[float, ...] = RATIOS) -> np.ndarray:
    """Recompute only the cover block using the existing causal threat ranking."""
    if not ratios or any(not np.isfinite(r) or not 0 <= r <= 1 for r in ratios):
        raise ValueError("Cover fractions must be finite and inside [0, 1]")
    mates = teammates[np.all(np.isfinite(teammates), axis=1)]
    opp = opponents[np.all(np.isfinite(opponents), axis=1)]
    result = phase2_force_features(position, velocity, group, mates, opp, ball, goal_x, SCALE_CANDIDATES[2])
    if result is None:
        raise ValueError("Missing scene at a frozen valid origin")
    original, meta = result
    danger, goal = opp[meta["top_opponent_indices"][0]], np.array([goal_x, 34.])
    blocks = np.repeat(original[None, 1:], len(ratios), axis=0)
    for j, ratio in enumerate(ratios):
        offset = goal+ratio*(danger-goal)-position
        blocks[j, 3] = _unit(offset)*_decay(float(np.linalg.norm(offset)), 18.)
        if ratio == .62:
            np.testing.assert_allclose(blocks[j], original[1:], atol=1e-12, rtol=0)
    return blocks


def select_ratio(losses: Mapping[float, list[float]]) -> float:
    """Select only from complete inner-validation losses with predeclared ties."""
    if set(losses) != set(RATIOS) or any(len(v) != 2 or not np.all(np.isfinite(v)) for v in losses.values()):
        raise ValueError("Every ratio requires both training-side validation matches")
    means = {r: float(np.mean(v)) for r, v in losses.items()}
    best = min(means.values())
    return next(r for r in TIE_PRIORITY if means[r] <= best+1e-12)


def mutual_nearest(xy: np.ndarray, ids: list[str], teams: list[str], defender: int, opponent: int) -> bool | None:
    """Check the t0 reciprocal nearest relation, leaving unavailable cases explicit."""
    if not np.all(np.isfinite(xy[[defender, opponent]])):
        return None
    slots = [i for i, team in enumerate(teams) if team == teams[defender] and np.all(np.isfinite(xy[i]))]
    chosen = min(slots, key=lambda i: (float(np.linalg.norm(xy[i]-xy[opponent])), str(ids[i])))
    return chosen == defender


def engagement_check(event: Mapping[str, Any], frame: Mapping[str, Any] | None,
                     teams: Mapping[str, str]) -> dict[str, Any]:
    """Compare supplier engagement targets at exact t0, not pass recipients or outcomes."""
    row = {"event_id": str(event.get("event_id")), "status": "unavailable", "agreement": None, "target_detected": None}
    if event.get("event_type") != "on_ball_engagement":
        return row | {"reason": "wrong_event_type"}
    if frame is None:
        return row | {"reason": "missing_frame"}

    def ident(value: Any) -> str:
        """Normalize numeric provider identifiers without inventing missing identities."""
        try:
            return str(int(value))
        except (TypeError, ValueError, OverflowError):
            return ""

    def seconds(value: Any) -> float:
        """Parse provider minute/second and hour/minute/second timestamps."""
        parts = str(value).split(":")
        return sum(float(v)*60**i for i, v in enumerate(reversed(parts)))

    try:
        if int(frame["period"]) != int(event["period"]) or abs(seconds(frame["timestamp"])-seconds(event["time_start"])) > .10000001:
            return row | {"reason": "time_mismatch"}
    except (TypeError, ValueError, KeyError):
        return row | {"reason": "missing_time"}
    actor, target = ident(event.get("player_id")), ident(event.get("player_targeted_id"))
    if actor not in teams or target not in teams or teams[actor] == teams[target] or teams[actor] != ident(event.get("team_id")) or target != ident(event.get("player_in_possession_id")):
        return row | {"reason": "identity_or_team_mismatch"}
    players = {}
    for p in frame.get("player_data", []):
        try:
            xy = np.array([p["x"], p["y"]], dtype=float)
        except (TypeError, ValueError, KeyError):
            continue
        if np.all(np.isfinite(xy)):
            players[ident(p["player_id"])] = (xy, p.get("is_detected"))
    if actor not in players or target not in players:
        return row | {"reason": "missing_position"}
    others = [i for i in players if i in teams and teams[i] != teams[actor]]
    closest = min(others, key=lambda i: (float(np.linalg.norm(players[i][0]-players[actor][0])), i))
    flags = [players[i][1] for i in (actor, target)]
    detected = None if any(v is None for v in flags) else all(v is True for v in flags)
    return row | {"status": "ok", "reason": "comparable", "agreement": closest == target,
                  "target_detected": detected, "closest_id": closest, "target_id": target}
