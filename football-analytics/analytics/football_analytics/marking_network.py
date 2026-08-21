"""Causal marking-network proxies from observed football tracking positions.

The module builds defender-attacker bipartite edges from proximity and motion
alignment. Edges are descriptive spatial-behavioural proxies: they are not
observed assignments, physical forces, psychological intent, or causal proof.
"""

from __future__ import annotations

from collections import defaultdict
from math import acos, degrees, log
from typing import Any, Iterable, Mapping

import numpy as np

from .config import MarkingNetworkConfig
from .defensive_forces import GameArrays


def movement_angle_degrees(first: np.ndarray, second: np.ndarray) -> float | None:
    """Return the unsigned angle between two velocity vectors in degrees."""
    first_speed = float(np.linalg.norm(first))
    second_speed = float(np.linalg.norm(second))
    if first_speed <= 0 or second_speed <= 0:
        return None
    cosine = float(np.dot(first, second) / (first_speed * second_speed))
    return degrees(acos(float(np.clip(cosine, -1.0, 1.0))))


def compute_marking_snapshot(
    game: GameArrays,
    velocities: np.ndarray,
    frame_index: int,
    possession_team: str | None,
    config: MarkingNetworkConfig | None = None,
    *,
    require_observed: bool = False,
) -> dict[str, Any]:
    """Build one deterministic defender-attacker bipartite snapshot.

    A relation exists only when both players are available, within the distance
    threshold, moving above the speed floor, and aligned within the angle
    threshold. Provider-observed filtering is available for reconstructed data.
    """
    settings = config or MarkingNetworkConfig()
    settings.validate()
    if not 0 <= frame_index < len(game.frame):
        raise IndexError("frame_index is outside the tracking array")
    if velocities.shape != game.xy.shape:
        raise ValueError("velocities must match game.xy")
    defending_team = (
        "Away" if possession_team == "Home" else "Home" if possession_team == "Away" else None
    )
    if defending_team is None:
        return _empty_snapshot(game, frame_index, possession_team, settings, require_observed)
    attacking_team = possession_team
    observed = game.observed_mask
    available: list[int] = []
    for index in range(len(game.player_ids)):
        if not np.isfinite(game.xy[frame_index, index]).all():
            continue
        if require_observed and observed is not None and not bool(observed[frame_index, index]):
            continue
        available.append(index)
    defenders = [index for index in available if game.teams[index] == defending_team]
    attackers = [index for index in available if game.teams[index] == attacking_team]
    possible_pairs = len(defenders) * len(attackers)
    edges: list[dict[str, Any]] = []
    low_speed_pairs = 0
    eligible_pairs = 0
    for defender_index in defenders:
        defender_velocity = velocities[frame_index, defender_index]
        defender_speed = float(np.linalg.norm(defender_velocity))
        for attacker_index in attackers:
            distance = float(
                np.linalg.norm(game.xy[frame_index, defender_index] - game.xy[frame_index, attacker_index])
            )
            if distance > settings.distance_threshold_metres:
                continue
            eligible_pairs += 1
            attacker_velocity = velocities[frame_index, attacker_index]
            attacker_speed = float(np.linalg.norm(attacker_velocity))
            if (
                not np.isfinite(defender_speed)
                or not np.isfinite(attacker_speed)
                or defender_speed < settings.speed_floor_metres_per_second
                or attacker_speed < settings.speed_floor_metres_per_second
            ):
                low_speed_pairs += 1
                continue
            angle = movement_angle_degrees(defender_velocity, attacker_velocity)
            if angle is None or angle > settings.angle_threshold_degrees:
                continue
            edges.append(
                {
                    "defender_id": game.player_ids[defender_index],
                    "attacker_id": game.player_ids[attacker_index],
                    "defender_team": defending_team,
                    "attacker_team": attacking_team,
                    "distance_metres": round(distance, 4),
                    "angle_degrees": round(float(angle), 4),
                    "is_primary": False,
                }
            )
    edges.sort(
        key=lambda row: (
            str(row["defender_id"]),
            float(row["distance_metres"]),
            float(row["angle_degrees"]),
            str(row["attacker_id"]),
        )
    )
    seen_defenders: set[str] = set()
    for edge in edges:
        defender_id = str(edge["defender_id"])
        if defender_id not in seen_defenders:
            edge["is_primary"] = True
            seen_defenders.add(defender_id)
    return {
        "frame_id": str(int(game.frame[frame_index])),
        "timestamp": round(float(game.timestamp[frame_index]), 4),
        "possession_team": attacking_team,
        "defending_team": defending_team,
        "observed_only": bool(require_observed),
        "available_player_count": len(available),
        "defender_count": len(defenders),
        "attacker_count": len(attackers),
        "possible_pair_count": possible_pairs,
        "eligible_proximity_pair_count": eligible_pairs,
        "proximity_pair_rate": (
            round(eligible_pairs / possible_pairs, 8) if possible_pairs else None
        ),
        "angle_unavailable_pair_count": low_speed_pairs,
        "edge_count": len(edges),
        "edge_density": round(len(edges) / possible_pairs, 8) if possible_pairs else None,
        "edges": edges,
        "parameters": settings.to_dict(),
    }


def aggregate_marking_snapshots(
    snapshots: Iterable[Mapping[str, Any]],
    *,
    maximum_switch_gap_seconds: float = 0.5,
) -> dict[str, Any]:
    """Aggregate snapshots into pair durations, entropy and team coordination.

    Snapshot contribution uses the forward time gap and never bridges a gap
    larger than ``maximum_switch_gap_seconds``. Target switches are counted only
    between consecutive eligible snapshots for the same defender.
    """
    rows = sorted(
        [dict(snapshot) for snapshot in snapshots],
        key=lambda row: (float(row.get("timestamp", 0.0)), str(row.get("frame_id", ""))),
    )
    if not rows:
        return _empty_aggregate()
    timestamps = np.asarray([float(row["timestamp"]) for row in rows], dtype=float)
    positive_gaps = np.diff(timestamps)
    fallback = float(np.median(positive_gaps[positive_gaps > 0])) if np.any(positive_gaps > 0) else 0.0
    durations = []
    for index in range(len(rows)):
        if index + 1 < len(rows):
            gap = max(0.0, float(timestamps[index + 1] - timestamps[index]))
            durations.append(min(gap, maximum_switch_gap_seconds))
        else:
            durations.append(min(fallback, maximum_switch_gap_seconds))

    pair_seconds: defaultdict[tuple[str, str], float] = defaultdict(float)
    defender_targets: defaultdict[str, defaultdict[str, float]] = defaultdict(lambda: defaultdict(float))
    defender_team: dict[str, str] = {}
    primary_history: defaultdict[str, list[tuple[float, str]]] = defaultdict(list)
    coordination_seconds: defaultdict[tuple[str, str, str], float] = defaultdict(float)
    for snapshot, duration in zip(rows, durations):
        by_target: defaultdict[str, list[str]] = defaultdict(list)
        for edge in snapshot.get("edges") or []:
            defender = str(edge["defender_id"])
            attacker = str(edge["attacker_id"])
            defender_team[defender] = str(edge.get("defender_team") or "")
            pair_seconds[(defender, attacker)] += duration
            defender_targets[defender][attacker] += duration
            if edge.get("is_primary"):
                primary_history[defender].append((float(snapshot["timestamp"]), attacker))
                by_target[attacker].append(defender)
        for attacker, defenders in by_target.items():
            unique = sorted(set(defenders))
            for left_index, left in enumerate(unique):
                for right in unique[left_index + 1 :]:
                    coordination_seconds[(left, right, attacker)] += duration

    player_metrics: list[dict[str, Any]] = []
    all_attackers = sorted({attacker for _, attacker in pair_seconds})
    entropy_denominator = log(max(2, len(all_attackers)))
    for defender in sorted(defender_targets):
        targets = defender_targets[defender]
        total = float(sum(targets.values()))
        probabilities = [value / total for value in targets.values() if total > 0 and value > 0]
        entropy = -sum(value * log(value) for value in probabilities) / entropy_denominator if probabilities else 0.0
        switches = 0
        history = primary_history[defender]
        for previous, current in zip(history, history[1:]):
            if current[0] - previous[0] <= maximum_switch_gap_seconds and current[1] != previous[1]:
                switches += 1
        player_metrics.append(
            {
                "defender_id": defender,
                "team": defender_team.get(defender),
                "total_marking_seconds": round(total, 4),
                "distinct_targets": len(targets),
                "normalized_target_entropy": round(float(entropy), 6),
                "primary_target_switches": switches,
            }
        )

    similarity: list[dict[str, Any]] = []
    defenders = sorted(defender_targets)
    target_axis = sorted({target for values in defender_targets.values() for target in values})
    for left_index, left in enumerate(defenders):
        left_vector = np.asarray([defender_targets[left].get(target, 0.0) for target in target_axis])
        for right in defenders[left_index + 1 :]:
            if defender_team.get(left) != defender_team.get(right):
                continue
            right_vector = np.asarray([defender_targets[right].get(target, 0.0) for target in target_axis])
            denominator = float(np.linalg.norm(left_vector) * np.linalg.norm(right_vector))
            score = float(np.dot(left_vector, right_vector) / denominator) if denominator > 0 else 0.0
            similarity.append({"defender_a": left, "defender_b": right, "cosine_similarity": round(score, 6)})

    pair_metrics = [
        {"defender_id": defender, "attacker_id": attacker, "marking_seconds": round(seconds, 4)}
        for (defender, attacker), seconds in sorted(pair_seconds.items())
    ]
    coordination = [
        {"defender_a": left, "defender_b": right, "attacker_id": attacker, "coordination_seconds": round(seconds, 4)}
        for (left, right, attacker), seconds in sorted(coordination_seconds.items())
    ]
    return {
        "snapshot_count": len(rows),
        "pair_metrics": pair_metrics,
        "player_metrics": player_metrics,
        "coordination": coordination,
        "similarity": similarity,
        "interpretation_boundary": (
            "Threshold-based marking relations are spatial-behavioural proxies, "
            "not observed tactical assignments or psychological intent."
        ),
    }


def _empty_snapshot(
    game: GameArrays,
    frame_index: int,
    possession_team: str | None,
    settings: MarkingNetworkConfig,
    require_observed: bool,
) -> dict[str, Any]:
    return {
        "frame_id": str(int(game.frame[frame_index])),
        "timestamp": round(float(game.timestamp[frame_index]), 4),
        "possession_team": possession_team,
        "defending_team": None,
        "observed_only": bool(require_observed),
        "available_player_count": 0,
        "defender_count": 0,
        "attacker_count": 0,
        "possible_pair_count": 0,
        "eligible_proximity_pair_count": 0,
        "proximity_pair_rate": None,
        "angle_unavailable_pair_count": 0,
        "edge_count": 0,
        "edge_density": None,
        "edges": [],
        "parameters": settings.to_dict(),
        "status": "possession_unavailable",
    }


def _empty_aggregate() -> dict[str, Any]:
    return {
        "snapshot_count": 0,
        "pair_metrics": [],
        "player_metrics": [],
        "coordination": [],
        "similarity": [],
        "interpretation_boundary": (
            "No eligible observed marking snapshots were available."
        ),
    }
