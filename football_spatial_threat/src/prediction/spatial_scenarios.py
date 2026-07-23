"""Scenario-based spatial tactical corrections.

These are scenario simulations, not tracking data. They reuse the current
effective-threat formula:

effective_threat = base_threat + attacker_weight * attacker_influence
    - defender_weight * defender_pressure + progression_weight * progression_value
"""

from __future__ import annotations

from dataclasses import dataclass, asdict

import numpy as np
import pandas as pd

from .config import ModelConfig


@dataclass(frozen=True)
class SpatialConfig:
    pitch_length: float = 120.0
    pitch_width: float = 80.0
    grid_x: int = 60
    grid_y: int = 40
    goal_x: float = 120.0
    goal_y: float = 40.0
    attacker_sigma: float = 7.0
    defender_sigma: float = 6.0
    attacker_weight: float = 0.42
    defender_weight: float = 0.52
    progression_weight: float = 0.20
    pass_lane_pressure_weight: float = 0.65
    receiver_pressure_weight: float = 0.45
    box_x_min: float = 102.0
    box_y_min: float = 18.0
    box_y_max: float = 62.0
    final_third_x: float = 80.0


DEFAULT_SPATIAL_CONFIG = SpatialConfig()


def run_spatial_scenarios(config: SpatialConfig = DEFAULT_SPATIAL_CONFIG) -> dict[str, object]:
    """Simulate the four required tactical scenarios and return metrics plus grids."""
    x_grid, y_grid = _create_grid(config)
    scenario_defs = _scenario_definitions()
    scenario_outputs = {}
    for key, scenario in scenario_defs.items():
        before = pd.DataFrame(scenario["before"])
        after = pd.DataFrame(scenario["after"])
        pass_start = scenario["pass_start"]
        pass_end = scenario["pass_end"]
        before_threat, before_pressure = _effective_threat(before, x_grid, y_grid, config, pass_start, pass_end)
        after_threat, _ = _effective_threat(after, x_grid, y_grid, config, pass_end, None)
        disturbance = after_threat - before_threat
        metrics = _summarize_scenario(
            key,
            scenario["team"],
            scenario["description"],
            before_threat,
            after_threat,
            disturbance,
            before_pressure,
            x_grid,
            y_grid,
            pass_start,
            pass_end,
            config,
        )
        scenario_outputs[key] = {
            "metrics": metrics,
            "effective_threat_grid": after_threat,
            "disturbance_grid": disturbance,
            "x_grid": x_grid,
            "y_grid": y_grid,
            "frame_after": after,
        }
    return {
        "scenario_metrics": {key: value["metrics"] for key, value in scenario_outputs.items()},
        "scenario_grids": scenario_outputs,
        "spatial_model_parameters": asdict(config),
        "data_status": "scenario_simulation_no_tracking_data",
    }


def derive_tactical_adjustments(spatial_result: dict[str, object], model_config: ModelConfig) -> dict[str, object]:
    """Convert scenario metrics into capped lambda adjustments."""
    metrics = spatial_result["scenario_metrics"]
    spain_pos = metrics["spain_possession"]
    france_trans = metrics["france_transition"]
    france_pos = metrics["france_possession"]
    spain_trans = metrics["spain_transition"]

    positional_diff = _relative_diff(
        float(france_pos["average_effective_threat"]) + 0.35 * float(france_pos["box_gain"]),
        float(spain_pos["average_effective_threat"]) + 0.35 * float(spain_pos["box_gain"]),
    )
    transition_diff = _relative_diff(
        float(france_trans["transition_threat_score"]),
        float(spain_trans["transition_threat_score"]),
    )
    pressure_diff = _relative_diff(
        1.0 - float(france_pos["pressure_discount_rate"]),
        1.0 - float(spain_pos["pressure_discount_rate"]),
    )

    france_components = {
        "positional_attack_adjustment": float(np.clip(0.035 * positional_diff, -0.045, 0.045)),
        "transition_adjustment": float(np.clip(0.060 * transition_diff, -0.070, 0.070)),
        "pressure_adjustment": float(np.clip(0.035 * pressure_diff, -0.040, 0.040)),
        "lineup_adjustment": 0.0,
        "set_piece_adjustment": 0.0,
    }
    spain_components = {
        "positional_attack_adjustment": -france_components["positional_attack_adjustment"],
        "transition_adjustment": -france_components["transition_adjustment"],
        "pressure_adjustment": -france_components["pressure_adjustment"],
        "lineup_adjustment": 0.0,
        "set_piece_adjustment": 0.0,
    }
    cap = model_config.tactical_adjustment_cap
    france_total = float(np.clip(sum(france_components.values()), -cap, cap))
    spain_total = float(np.clip(sum(spain_components.values()), -cap, cap))
    return {
        "france": {
            "components": france_components,
            "total_tactical_adjustment": france_total,
            "rationale": [
                "France transition scenario receives credit if vertical first pass and runner access beat Spain's counterpress.",
                "France positional attack is penalized when Spain's compact pressure discounts pass value.",
                "Lineup and set-piece adjustments are zero because official final starters and reliable set-piece xG inputs were unavailable.",
            ],
        },
        "spain": {
            "components": spain_components,
            "total_tactical_adjustment": spain_total,
            "rationale": [
                "Spain positional attack receives credit for stable occupation of wide and half-space channels.",
                "Spain transition adjustment is lower when the simulated regain creates control but less immediate depth than France.",
                "Lineup and set-piece adjustments are zero because official final starters and reliable set-piece xG inputs were unavailable.",
            ],
        },
        "adjustment_cap": cap,
        "source_metrics": {
            "positional_diff": positional_diff,
            "transition_diff": transition_diff,
            "pressure_diff": pressure_diff,
        },
    }


def adjusted_lambdas(lambda_france_base: float, lambda_spain_base: float, adjustments: dict[str, object]) -> dict[str, float]:
    """Apply capped tactical adjustments to base lambdas."""
    france_adj = float(adjustments["france"]["total_tactical_adjustment"])
    spain_adj = float(adjustments["spain"]["total_tactical_adjustment"])
    return {
        "lambda_france_base": lambda_france_base,
        "lambda_france_adjusted": lambda_france_base * (1.0 + france_adj),
        "lambda_spain_base": lambda_spain_base,
        "lambda_spain_adjusted": lambda_spain_base * (1.0 + spain_adj),
    }


def _scenario_definitions() -> dict[str, dict[str, object]]:
    return {
        "spain_possession": {
            "team": "Spain",
            "description": "Spain settled possession: midfield control, wide winger, advanced full-back, France mid-block.",
            "pass_start": (73.0, 43.0),
            "pass_end": (96.0, 28.0),
            "before": _players(
                attackers=[(1, 68, 40), (2, 77, 24), (3, 80, 56), (4, 89, 34), (5, 92, 48), (6, 101, 25)],
                defenders=[(11, 85, 38), (12, 90, 26), (13, 94, 52), (14, 101, 38), (15, 106, 30), (16, 106, 50)],
            ),
            "after": _players(
                attackers=[(1, 73, 42), (2, 86, 20), (3, 87, 58), (4, 96, 29), (5, 101, 45), (6, 105, 31)],
                defenders=[(11, 88, 39), (12, 94, 27), (13, 97, 51), (14, 104, 39), (15, 109, 31), (16, 109, 50)],
            ),
        },
        "france_transition": {
            "team": "France",
            "description": "France defensive transition into first forward pass behind Spain's high line.",
            "pass_start": (54.0, 48.0),
            "pass_end": (91.0, 23.0),
            "before": _players(
                attackers=[(1, 52, 48), (2, 62, 26), (3, 64, 54), (4, 75, 34), (5, 82, 22), (6, 78, 57)],
                defenders=[(11, 66, 41), (12, 70, 28), (13, 73, 53), (14, 83, 31), (15, 86, 49), (16, 92, 40)],
            ),
            "after": _players(
                attackers=[(1, 59, 47), (2, 88, 21), (3, 74, 52), (4, 86, 34), (5, 96, 24), (6, 84, 58)],
                defenders=[(11, 72, 40), (12, 77, 29), (13, 79, 53), (14, 88, 32), (15, 92, 49), (16, 99, 40)],
            ),
        },
        "france_possession": {
            "team": "France",
            "description": "France positional attack with four attackers across channels against Spain pressure.",
            "pass_start": (76.0, 38.0),
            "pass_end": (93.0, 54.0),
            "before": _players(
                attackers=[(1, 72, 38), (2, 84, 18), (3, 86, 34), (4, 88, 49), (5, 86, 64), (6, 98, 40)],
                defenders=[(11, 80, 39), (12, 85, 24), (13, 88, 55), (14, 95, 36), (15, 97, 48), (16, 103, 40)],
            ),
            "after": _players(
                attackers=[(1, 79, 39), (2, 91, 18), (3, 93, 34), (4, 94, 54), (5, 92, 64), (6, 103, 41)],
                defenders=[(11, 84, 39), (12, 90, 24), (13, 94, 55), (14, 99, 36), (15, 101, 49), (16, 107, 40)],
            ),
        },
        "spain_transition": {
            "team": "Spain",
            "description": "Spain regain after France error and fast restoration of midfield control.",
            "pass_start": (57.0, 34.0),
            "pass_end": (82.0, 43.0),
            "before": _players(
                attackers=[(1, 56, 35), (2, 62, 23), (3, 64, 53), (4, 72, 41), (5, 80, 28), (6, 79, 58)],
                defenders=[(11, 63, 39), (12, 69, 25), (13, 70, 55), (14, 83, 36), (15, 87, 50), (16, 94, 40)],
            ),
            "after": _players(
                attackers=[(1, 64, 35), (2, 75, 21), (3, 75, 58), (4, 83, 43), (5, 91, 30), (6, 90, 55)],
                defenders=[(11, 70, 39), (12, 76, 26), (13, 78, 55), (14, 89, 37), (15, 93, 50), (16, 99, 40)],
            ),
        },
    }


def _players(attackers: list[tuple[int, float, float]], defenders: list[tuple[int, float, float]]) -> list[dict[str, object]]:
    rows = []
    rows.extend({"player_id": player_id, "x": x, "y": y, "role": "attacker"} for player_id, x, y in attackers)
    rows.extend({"player_id": player_id, "x": x, "y": y, "role": "defender"} for player_id, x, y in defenders)
    return rows


def _create_grid(config: SpatialConfig) -> tuple[np.ndarray, np.ndarray]:
    xs = np.linspace(0, config.pitch_length, config.grid_x)
    ys = np.linspace(0, config.pitch_width, config.grid_y)
    return np.meshgrid(xs, ys)


def _effective_threat(
    frame: pd.DataFrame,
    x_grid: np.ndarray,
    y_grid: np.ndarray,
    config: SpatialConfig,
    ball_location: tuple[float, float] | None,
    pass_end: tuple[float, float] | None,
) -> tuple[np.ndarray, np.ndarray]:
    base = _base_threat(x_grid, y_grid, config)
    attackers = _influence(frame.loc[frame["role"].eq("attacker")], x_grid, y_grid, config.attacker_sigma)
    defenders = _defender_pressure(frame, x_grid, y_grid, config, ball_location, pass_end)
    progression = _progression_value(x_grid, y_grid, config, ball_location)
    raw = base + config.attacker_weight * attackers - config.defender_weight * defenders + config.progression_weight * progression
    return _normalize(raw), defenders


def _base_threat(x_grid: np.ndarray, y_grid: np.ndarray, config: SpatialConfig) -> np.ndarray:
    distance = np.hypot(config.goal_x - x_grid, config.goal_y - y_grid)
    distance_score = 1.0 - np.clip(distance / np.hypot(config.pitch_length, config.pitch_width / 2), 0, 1)
    angle_score = np.exp(-((y_grid - config.goal_y) ** 2) / (2 * 22.0**2))
    box_bonus = np.where(_box_mask(x_grid, y_grid, config), 0.28, 0.0)
    near_box_bonus = np.where((x_grid >= 96) & (x_grid < 102) & (y_grid >= 12) & (y_grid <= 68), 0.12, 0.0)
    return _normalize(0.58 * distance_score + 0.25 * angle_score + box_bonus + near_box_bonus)


def _influence(players: pd.DataFrame, x_grid: np.ndarray, y_grid: np.ndarray, sigma: float) -> np.ndarray:
    field = np.zeros_like(x_grid)
    for _, player in players.iterrows():
        field += np.exp(-((x_grid - float(player["x"])) ** 2 + (y_grid - float(player["y"])) ** 2) / (2 * sigma**2))
    return _normalize(field)


def _defender_pressure(
    frame: pd.DataFrame,
    x_grid: np.ndarray,
    y_grid: np.ndarray,
    config: SpatialConfig,
    pass_start: tuple[float, float] | None,
    pass_end: tuple[float, float] | None,
) -> np.ndarray:
    defenders = frame.loc[frame["role"].eq("defender")]
    field = np.zeros_like(x_grid)
    for _, player in defenders.iterrows():
        weight = 1.0
        px, py = float(player["x"]), float(player["y"])
        if pass_start is not None and np.hypot(px - pass_start[0], py - pass_start[1]) <= 5.0:
            weight += 0.75
        if pass_start is not None and pass_end is not None:
            lane_distance = _point_to_segment_distance(px, py, pass_start[0], pass_start[1], pass_end[0], pass_end[1])
            if lane_distance <= 4.0:
                weight += 0.65
            if np.hypot(px - pass_end[0], py - pass_end[1]) <= 6.0:
                weight += 0.55
        field += weight * np.exp(-((x_grid - px) ** 2 + (y_grid - py) ** 2) / (2 * config.defender_sigma**2))
    return _normalize(field)


def _progression_value(
    x_grid: np.ndarray,
    y_grid: np.ndarray,
    config: SpatialConfig,
    ball_location: tuple[float, float] | None,
) -> np.ndarray:
    if ball_location is None:
        return np.zeros_like(x_grid)
    ball_x, ball_y = ball_location
    forward = np.clip((x_grid - ball_x) / max(config.pitch_length - ball_x, 1.0), 0, 1)
    vertical = np.exp(-((y_grid - ball_y) ** 2) / (2 * 24.0**2))
    return _normalize(forward * vertical)


def _summarize_scenario(
    key: str,
    team: str,
    description: str,
    before: np.ndarray,
    after: np.ndarray,
    disturbance: np.ndarray,
    pressure: np.ndarray,
    x_grid: np.ndarray,
    y_grid: np.ndarray,
    pass_start: tuple[float, float],
    pass_end: tuple[float, float],
    config: SpatialConfig,
) -> dict[str, float | str]:
    positive = np.clip(disturbance, 0, None)
    final_third = x_grid >= config.final_third_x
    box = _box_mask(x_grid, y_grid, config)
    lane_mask = _lane_mask(x_grid, y_grid, pass_start, pass_end, 4.0)
    receiver_mask = np.hypot(x_grid - pass_end[0], y_grid - pass_end[1]) <= 6.0
    pass_lane_pressure = float(np.mean(pressure[lane_mask])) if np.any(lane_mask) else 0.0
    receiver_pressure = float(np.mean(pressure[receiver_mask])) if np.any(receiver_mask) else 0.0
    start_value = _sample_grid(pass_start, x_grid, y_grid, before)
    end_value = _sample_grid(pass_end, x_grid, y_grid, after)
    pass_value_before = max(0.0, end_value - start_value)
    pressure_penalty = config.pass_lane_pressure_weight * pass_lane_pressure + config.receiver_pressure_weight * receiver_pressure
    pass_value_after = max(0.0, pass_value_before * (1.0 - pressure_penalty))
    pressure_discount = 0.0 if pass_value_before <= 1e-9 else (pass_value_before - pass_value_after) / pass_value_before
    total_positive = float(np.sum(positive))
    transition_score = float(pass_value_after + 0.0008 * total_positive + 0.20 * float(np.mean(after[final_third])))
    return {
        "scenario": key,
        "team": team,
        "description": description,
        "average_effective_threat": float(np.mean(after[final_third])),
        "attacking_third_gain": float(np.sum(positive[final_third])),
        "box_gain": float(np.sum(positive[box])),
        "total_positive_disturbance": total_positive,
        "pass_lane_pressure": pass_lane_pressure,
        "receiver_pressure": receiver_pressure,
        "pressure_discount_rate": float(np.clip(pressure_discount, 0, 1)),
        "transition_threat_score": transition_score,
    }


def _lane_mask(
    x_grid: np.ndarray,
    y_grid: np.ndarray,
    start: tuple[float, float],
    end: tuple[float, float],
    width: float,
) -> np.ndarray:
    distance_fn = np.vectorize(lambda px, py: _point_to_segment_distance(px, py, start[0], start[1], end[0], end[1]))
    return distance_fn(x_grid, y_grid) <= width


def _point_to_segment_distance(px: float, py: float, ax: float, ay: float, bx: float, by: float) -> float:
    segment = np.array([bx - ax, by - ay], dtype=float)
    point = np.array([px - ax, py - ay], dtype=float)
    length_sq = float(np.dot(segment, segment))
    if length_sq == 0:
        return float(np.hypot(px - ax, py - ay))
    t = max(0.0, min(1.0, float(np.dot(point, segment) / length_sq)))
    projection = np.array([ax, ay], dtype=float) + t * segment
    return float(np.hypot(px - projection[0], py - projection[1]))


def _box_mask(x_grid: np.ndarray, y_grid: np.ndarray, config: SpatialConfig) -> np.ndarray:
    return (x_grid >= config.box_x_min) & (y_grid >= config.box_y_min) & (y_grid <= config.box_y_max)


def _sample_grid(point: tuple[float, float], x_grid: np.ndarray, y_grid: np.ndarray, values: np.ndarray) -> float:
    distances = (x_grid - point[0]) ** 2 + (y_grid - point[1]) ** 2
    return float(values.ravel()[int(np.argmin(distances.ravel()))])


def _normalize(values: np.ndarray) -> np.ndarray:
    min_value = float(np.nanmin(values))
    max_value = float(np.nanmax(values))
    if max_value - min_value < 1e-9:
        return np.zeros_like(values)
    return (values - min_value) / (max_value - min_value)


def _relative_diff(a_value: float, b_value: float) -> float:
    denominator = (abs(a_value) + abs(b_value)) / 2.0
    if denominator <= 1e-9:
        return 0.0
    return float((a_value - b_value) / denominator)

