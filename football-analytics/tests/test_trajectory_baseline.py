"""Tests for timestamp-safe trajectory baselines and empirical ranges."""

from __future__ import annotations

import numpy as np

from football_analytics.config import TrajectoryBaselineConfig
from football_analytics.trajectory_baseline import (
    display_point,
    empirical_coverage,
    empirical_prediction_radii,
    fit_centered_kinematics,
    forecast_trajectory,
    trajectory_metrics,
    validate_timestamps,
)


def test_timestamp_audit_and_centered_fit_handle_duplicates_and_order() -> None:
    """Duplicate and unordered observations are explicit, not silently assumed regular."""
    times = np.array([0.0, 0.08, 0.04, 0.08, 0.12])
    positions = np.column_stack([2.0 * times, np.zeros_like(times)])
    audit = validate_timestamps(times)
    assert audit["unordered"] is True
    fit = fit_centered_kinematics(
        times,
        positions,
        degree=1,
        max_speed=12.0,
        max_acceleration=8.0,
    )
    assert fit.duplicate_count == 1
    assert np.allclose(fit.velocity, [2.0, 0.0], atol=1e-6)


def test_ca_acceleration_is_clipped_by_vector_magnitude() -> None:
    """The quadratic acceleration cap applies to the vector, not each axis."""
    times = np.linspace(0.0, 1.0, 26)
    positions = np.column_stack([20.0 * times**2, 20.0 * times**2])
    fit = fit_centered_kinematics(
        times,
        positions,
        degree=2,
        max_speed=100.0,
        max_acceleration=8.0,
    )
    np.testing.assert_allclose(np.linalg.norm(fit.acceleration), 8.0, atol=1e-6)


def test_constant_motion_forecasts_remain_consistent() -> None:
    """CV, CA and one-second linear fit agree on true constant motion."""
    times = np.linspace(0.0, 1.0, 26)
    positions = np.column_stack([3.0 * times, -1.0 * times + 20.0])
    forecast = forecast_trajectory(
        times,
        positions,
        [0.2, 0.4, 1.0],
        entity_type="player",
    )
    expected = positions[-1] + np.array([3.0, -1.0])
    assert np.allclose(forecast.predictions["constant_velocity"][-1], expected, atol=1e-6)
    assert np.allclose(forecast.predictions["constant_acceleration"][-1], expected, atol=1e-6)
    assert np.allclose(forecast.predictions["linear_fit_1s"][-1], expected, atol=1e-6)


def test_raw_out_of_bounds_is_preserved_while_display_is_clipped() -> None:
    """Pitch clipping is a display concern and cannot alter raw predictions."""
    point = display_point([108.0, -2.0])
    assert point["x"] == 108.0
    assert point["y"] == -2.0
    assert point["out_of_bounds"] is True
    assert point["display_x"] == 120.0
    assert point["display_y"] == 0.0


def test_miss_rate_and_step_exceedance_are_not_mixed() -> None:
    """FDE trajectory misses and all-step exceedance retain separate definitions."""
    actual = np.zeros((2, 3, 2))
    predicted = np.zeros_like(actual)
    predicted[0, 1, 0] = 3.0
    predicted[1, 2, 0] = 3.0
    metrics = trajectory_metrics(
        actual,
        predicted,
        [0.0, 0.5, 1.0],
        miss_threshold=2.0,
    )
    assert metrics["trajectory_miss_rate"] == 0.5
    assert metrics["step_exceedance_rate"] == 2 / 6


def test_empirical_radius_uses_training_residual_quantile() -> None:
    """Empirical coverage is measured on held-out residuals using a trained radius."""
    radii = empirical_prediction_radii([1, 2, 3, 4, 5], [0.8])
    assert radii["p80"] == 4.2
    assert empirical_coverage([1, 4, 5], radii["p80"]) == 2 / 3


def test_trajectory_config_rejects_unsorted_horizons() -> None:
    """Evaluation horizons must remain deterministic and sorted."""
    config = TrajectoryBaselineConfig(horizons_seconds=(0.4, 0.2))
    try:
        config.validate()
    except ValueError as error:
        assert "sorted" in str(error)
    else:
        raise AssertionError("Unsorted horizons should fail validation")
