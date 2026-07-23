"""Simplified expected threat model."""

from __future__ import annotations

import numpy as np
import pandas as pd

from .config import AnalysisConfig


def fit_simple_xt(events: pd.DataFrame, config: AnalysisConfig) -> np.ndarray:
    """Estimate a simple grid xT surface from shots and goals in event data."""
    grid = np.zeros((config.xt_grid_y, config.xt_grid_x), dtype=float)
    counts = np.zeros_like(grid)

    for _, event in events.iterrows():
        x = event.get("location_x")
        y = event.get("location_y")
        if pd.isna(x) or pd.isna(y):
            continue
        y_idx, x_idx = _grid_index(x, y, config)
        base_value = 0.0
        if str(event.get("event_type", "")).lower() == "shot":
            base_value = 0.05
            if str(event.get("shot_outcome", "")).lower() == "goal":
                base_value = 0.35
            elif str(event.get("shot_outcome", "")).lower() in {"saved", "saved to post"}:
                base_value = 0.12
        elif float(x) >= config.pitch_length * 2 / 3:
            base_value = 0.01
        grid[y_idx, x_idx] += base_value
        counts[y_idx, x_idx] += 1

    with np.errstate(divide="ignore", invalid="ignore"):
        grid = np.divide(grid, counts, out=np.zeros_like(grid), where=counts > 0)

    prior = _distance_to_goal_prior(config)
    return np.maximum(grid, prior)


def add_xt_to_crosses(crosses: pd.DataFrame, xt_grid: np.ndarray, config: AnalysisConfig) -> pd.DataFrame:
    """Add start xT, end xT, and xT delta to each cross."""
    crosses = crosses.copy()
    if crosses.empty:
        crosses["xT_start"] = []
        crosses["xT_end"] = []
        crosses["xT_added"] = []
        return crosses

    starts = crosses.apply(lambda row: get_xt_value(row["location_x"], row["location_y"], xt_grid, config), axis=1)
    ends = crosses.apply(lambda row: get_xt_value(row["end_location_x"], row["end_location_y"], xt_grid, config), axis=1)
    crosses["xT_start"] = starts
    crosses["xT_end"] = ends
    crosses["xT_added"] = crosses["xT_end"] - crosses["xT_start"]
    return crosses


def get_xt_value(x: float, y: float, xt_grid: np.ndarray, config: AnalysisConfig) -> float:
    """Return the xT value for a pitch coordinate."""
    if pd.isna(x) or pd.isna(y):
        return 0.0
    y_idx, x_idx = _grid_index(x, y, config)
    return float(xt_grid[y_idx, x_idx])


def _grid_index(x: float, y: float, config: AnalysisConfig) -> tuple[int, int]:
    """Convert pitch coordinates into grid indices."""
    x_idx = int(np.clip((float(x) / config.pitch_length) * config.xt_grid_x, 0, config.xt_grid_x - 1))
    y_idx = int(np.clip((float(y) / config.pitch_width) * config.xt_grid_y, 0, config.xt_grid_y - 1))
    return y_idx, x_idx


def _distance_to_goal_prior(config: AnalysisConfig) -> np.ndarray:
    """Create a small prior where cells nearer the attacking goal are more threatening."""
    grid = np.zeros((config.xt_grid_y, config.xt_grid_x), dtype=float)
    goal_x = config.pitch_length
    goal_y = config.pitch_width / 2
    max_distance = np.hypot(config.pitch_length, config.pitch_width / 2)
    for y_idx in range(config.xt_grid_y):
        for x_idx in range(config.xt_grid_x):
            cell_x = (x_idx + 0.5) * config.pitch_length / config.xt_grid_x
            cell_y = (y_idx + 0.5) * config.pitch_width / config.xt_grid_y
            distance = np.hypot(goal_x - cell_x, goal_y - cell_y)
            grid[y_idx, x_idx] = 0.02 * (1 - distance / max_distance)
    return np.clip(grid, 0.0, None)

