"""Configuration objects for filtering and interaction-field analysis."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class SegmentFilter:
    """Select a match interval or possession for one analysis revision."""

    preset: str = "full_match"
    start_second: float | None = None
    end_second: float | None = None
    possession_id: int | None = None

    def validate(self) -> None:
        """Raise a clear error when the requested interval is invalid."""
        if self.preset not in {"full_match", "first_half", "second_half", "custom"}:
            raise ValueError(f"Unsupported segment preset: {self.preset}")
        if self.start_second is not None and self.start_second < 0:
            raise ValueError("start_second must be zero or greater.")
        if self.end_second is not None and self.end_second < 0:
            raise ValueError("end_second must be zero or greater.")
        if (
            self.start_second is not None
            and self.end_second is not None
            and self.start_second > self.end_second
        ):
            raise ValueError("start_second cannot be greater than end_second.")

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible filter representation."""
        return asdict(self)


@dataclass(frozen=True)
class InteractionFieldConfig:
    """Parameters for the experimental scalar player-interaction field."""

    pitch_length: float = 120.0
    pitch_width: float = 80.0
    grid_x: int = 60
    grid_y: int = 40
    influence_radius: float = 7.0
    speed_weight: float = 0.0
    direction_weight: float = 0.0
    decay_exponent: float = 2.0
    max_speed: float = 8.0
    max_frames: int = 200
    epsilon: float = 1e-9

    def validate(self) -> None:
        """Validate model parameters before allocating grids."""
        if not 20 <= self.grid_x <= 120 or not 12 <= self.grid_y <= 80:
            raise ValueError("grid_x/grid_y must stay within 20-120 and 12-80.")
        if self.influence_radius <= 0:
            raise ValueError("influence_radius must be greater than zero.")
        if self.speed_weight < 0 or self.direction_weight < 0:
            raise ValueError("speed_weight and direction_weight cannot be negative.")
        if self.decay_exponent <= 0:
            raise ValueError("decay_exponent must be greater than zero.")
        if self.max_speed <= 0 or self.max_frames <= 0:
            raise ValueError("max_speed and max_frames must be greater than zero.")

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible model parameter representation."""
        return asdict(self)
