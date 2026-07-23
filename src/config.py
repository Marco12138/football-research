"""Project configuration for football crossing threat analysis."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Tuple


@dataclass(frozen=True)
class Zone:
    """Rectangular pitch zone using x/y min and max bounds."""

    x_min: float
    x_max: float
    y_min: float
    y_max: float

    def contains(self, x: float, y: float) -> bool:
        """Return True when a point is inside the zone."""
        return self.x_min <= x <= self.x_max and self.y_min <= y <= self.y_max


@dataclass
class AnalysisConfig:
    """Central configuration for coordinate systems, zones, and windows."""

    pitch_length: float = 120.0
    pitch_width: float = 80.0
    source_pitch_length: float = 120.0
    source_pitch_width: float = 80.0
    shot_window_seconds: int = 10
    retained_possession_window_seconds: int = 10
    xt_grid_x: int = 12
    xt_grid_y: int = 8
    min_model_samples: int = 30
    min_positive_model_samples: int = 5
    time_bins: List[Tuple[str, int, int]] = field(
        default_factory=lambda: [
            ("0-15", 0, 15),
            ("16-30", 16, 30),
            ("31-45+", 31, 45),
            ("46-60", 46, 60),
            ("61-75", 61, 75),
            ("76-90+", 76, 999),
        ]
    )
    wide_zones: Dict[str, Zone] = field(
        default_factory=lambda: {
            "left_wing_final_third": Zone(80.0, 120.0, 0.0, 18.0),
            "right_wing_final_third": Zone(80.0, 120.0, 62.0, 80.0),
        }
    )
    box_zone: Zone = field(default_factory=lambda: Zone(102.0, 120.0, 18.0, 62.0))
    near_box_zone: Zone = field(default_factory=lambda: Zone(96.0, 120.0, 12.0, 68.0))

    def scaled(self, source_pitch_length: float, source_pitch_width: float) -> "AnalysisConfig":
        """Return a copy configured to normalize from the source pitch size."""
        new_config = AnalysisConfig()
        new_config.source_pitch_length = source_pitch_length
        new_config.source_pitch_width = source_pitch_width
        new_config.shot_window_seconds = self.shot_window_seconds
        new_config.retained_possession_window_seconds = self.retained_possession_window_seconds
        new_config.xt_grid_x = self.xt_grid_x
        new_config.xt_grid_y = self.xt_grid_y
        new_config.min_model_samples = self.min_model_samples
        new_config.min_positive_model_samples = self.min_positive_model_samples
        new_config.time_bins = list(self.time_bins)
        new_config.wide_zones = dict(self.wide_zones)
        new_config.box_zone = self.box_zone
        new_config.near_box_zone = self.near_box_zone
        return new_config


REQUIRED_COLUMNS = [
    "match_id",
    "team",
    "player",
    "period",
    "minute",
    "second",
    "event_type",
    "pass_type",
    "pass_height",
    "pass_outcome",
    "location_x",
    "location_y",
    "end_location_x",
    "end_location_y",
    "shot_outcome",
    "possession_id",
]


DEFAULT_CONFIG = AnalysisConfig()

