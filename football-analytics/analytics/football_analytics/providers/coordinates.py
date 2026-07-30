"""Coordinate normalization helpers shared by provider adapters."""

from __future__ import annotations


def normalized_unit_to_pitch(
    x: float,
    y: float,
    pitch_length: float = 120.0,
    pitch_width: float = 80.0,
) -> tuple[float, float]:
    """Convert provider coordinates in [0, 1] to the common pitch."""
    return float(x) * pitch_length, float(y) * pitch_width


def centered_metric_to_pitch(
    x: float,
    y: float,
    source_length: float,
    source_width: float,
    target_length: float = 120.0,
    target_width: float = 80.0,
) -> tuple[float, float]:
    """Convert centre-origin metric coordinates to 0-origin 120 x 80."""
    normalized_x = (float(x) + source_length / 2) / source_length
    normalized_y = (float(y) + source_width / 2) / source_width
    return normalized_x * target_length, normalized_y * target_width


def orient_left_to_right(
    x: float,
    y: float,
    attacks_left_to_right: bool,
    pitch_length: float = 120.0,
    pitch_width: float = 80.0,
) -> tuple[float, float]:
    """Mirror one action so the selected attacking team moves left to right."""
    if attacks_left_to_right:
        return float(x), float(y)
    return pitch_length - float(x), pitch_width - float(y)
