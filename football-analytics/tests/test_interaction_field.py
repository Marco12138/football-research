"""Mathematical tests for the experimental scalar Interaction Field."""

from __future__ import annotations

import numpy as np

from football_analytics.config import InteractionFieldConfig
from football_analytics.ingestion import load_statsbomb_bundle
from football_analytics.interaction_field import (
    compute_interaction_animation,
    compute_interaction_field,
    gaussian_player_influence,
)


def test_gaussian_is_symmetric_without_direction() -> None:
    """Return equal values at equal distances from an isotropic player."""
    config = InteractionFieldConfig(grid_x=21, grid_y=13, influence_radius=7)
    x, y = np.meshgrid(np.linspace(0, 120, 21), np.linspace(0, 80, 13))
    field = gaussian_player_influence(x, y, 60, 40, config)

    assert np.isclose(field[6, 9], field[6, 11])
    assert np.isclose(field[5, 10], field[7, 10])


def test_larger_radius_increases_total_influence() -> None:
    """Expand spatial influence when the configured radius grows."""
    x, y = np.meshgrid(np.linspace(0, 120, 21), np.linspace(0, 80, 13))
    narrow = gaussian_player_influence(
        x, y, 60, 40, InteractionFieldConfig(grid_x=21, grid_y=13, influence_radius=4)
    )
    wide = gaussian_player_influence(
        x, y, 60, 40, InteractionFieldConfig(grid_x=21, grid_y=13, influence_radius=10)
    )

    assert wide.sum() > narrow.sum()


def test_direction_weight_elongates_forward_axis() -> None:
    """Increase influence along a supplied player heading."""
    config = InteractionFieldConfig(
        grid_x=21,
        grid_y=13,
        influence_radius=6,
        direction_weight=1,
    )
    x, y = np.meshgrid(np.linspace(0, 120, 21), np.linspace(0, 80, 13))
    field = gaussian_player_influence(
        x,
        y,
        60,
        40,
        config,
        direction_x=1,
        direction_y=0,
    )

    assert field[6, 12] > field[8, 10]


def test_multi_frame_advantage_is_bounded(statsbomb_files) -> None:
    """Aggregate both teams and keep normalized advantage within [-1, 1]."""
    bundle = load_statsbomb_bundle(
        statsbomb_files["events"],
        statsbomb_files["matches"],
        statsbomb_files["lineups"],
        statsbomb_files["three_sixty"],
        match_id=1,
    )
    result = compute_interaction_field(
        bundle.events,
        bundle.three_sixty,
        bundle.match,
        InteractionFieldConfig(grid_x=20, grid_y=12),
    )
    advantage = np.asarray(result["advantage_field"])

    assert result["available"] is True
    assert result["frame_count_used"] == 4
    assert advantage.min() >= -1
    assert advantage.max() <= 1


def test_animation_preserves_observed_snapshots(statsbomb_files) -> None:
    """Return chronological fields and visible players without interpolation."""
    bundle = load_statsbomb_bundle(
        statsbomb_files["events"],
        statsbomb_files["matches"],
        statsbomb_files["lineups"],
        statsbomb_files["three_sixty"],
        match_id=1,
    )
    result = compute_interaction_animation(
        bundle.events,
        bundle.three_sixty,
        bundle.match,
        InteractionFieldConfig(grid_x=20, grid_y=12),
    )

    assert result["available"] is True
    assert result["frame_count_used"] == 4
    assert result["frames"][0]["elapsed_seconds"] == 10
    assert len(result["frames"][0]["players"]) == 4
    assert len(result["frames"][0]["advantage_field"]) == 12
    assert len(result["frames"][0]["advantage_field"][0]) == 20
    assert "no trajectory interpolation" in result["playback_mode"]
