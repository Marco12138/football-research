"""Configuration objects for filtering and interaction-field analysis."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


# StatsBomb lineup positions are grouped into broad priors. These values are
# evidence-labelled fallbacks for event snapshots, not measured player traits.
POSITION_GROUP_BY_NAME: dict[str, str] = {
    "Goalkeeper": "goalkeeper",
    "Center Back": "center_back",
    "Left Center Back": "center_back",
    "Right Center Back": "center_back",
    "Left Back": "fullback",
    "Right Back": "fullback",
    "Left Wing Back": "fullback",
    "Right Wing Back": "fullback",
    "Center Defensive Midfield": "midfielder",
    "Left Defensive Midfield": "midfielder",
    "Right Defensive Midfield": "midfielder",
    "Center Midfield": "midfielder",
    "Left Center Midfield": "midfielder",
    "Right Center Midfield": "midfielder",
    "Center Attacking Midfield": "midfielder",
    "Attacking Midfield": "midfielder",
    "Defensive Midfield": "midfielder",
    "Left Attacking Midfield": "midfielder",
    "Right Attacking Midfield": "midfielder",
    "Left Midfield": "winger",
    "Right Midfield": "winger",
    "Left Wing": "winger",
    "Right Wing": "winger",
    "Left Winger": "winger",
    "Right Winger": "winger",
    "Center Forward": "forward",
    "Left Center Forward": "forward",
    "Right Center Forward": "forward",
    "Second Striker": "forward",
}

POSITION_GROUP_PRIORS: dict[str, dict[str, float]] = {
    "goalkeeper": {"reaction_time": 0.5, "effective_speed": 5.0},
    "center_back": {"reaction_time": 0.5, "effective_speed": 5.0},
    "fullback": {"reaction_time": 0.4, "effective_speed": 6.0},
    "midfielder": {"reaction_time": 0.4, "effective_speed": 6.0},
    "winger": {"reaction_time": 0.3, "effective_speed": 7.0},
    "forward": {"reaction_time": 0.3, "effective_speed": 6.0},
}

# SkillCorner uses broader provider-native labels than StatsBomb. Keeping the
# mapping explicit lets offline imputation training reuse the same six tactical
# groups without claiming that the providers' position taxonomies are equal.
SKILLCORNER_POSITION_GROUP_MAP: dict[str, str] = {
    "Goalkeeper": "goalkeeper",
    "Central Defender": "center_back",
    "Full Back": "fullback",
    "Midfield": "midfielder",
    "Wide Attacker": "winger",
    "Center Forward": "forward",
}

# Metrica Sample Game 3 (EPTS FIFA format) documents one position_type per
# player in its metadata XML, with an optional formation suffix such as
# "Right Center Back (4)". The base labels are mapped to the same six broad
# groups without claiming the provider taxonomies are identical.
METRICA_EPTS_POSITION_GROUP_MAP: dict[str, str] = {
    "Goalkeeper": "goalkeeper",
    "Right Back": "fullback",
    "Left Back": "fullback",
    "Right Center Back": "center_back",
    "Left Center Back": "center_back",
    "Right Midfielder": "winger",
    "Left Midfielder": "winger",
    "Attacking Right Midfielder": "winger",
    "Attacking Left Midfielder": "winger",
    "Defensive Right Center Midfielder": "midfielder",
    "Defensive Left Center Midfielder": "midfielder",
    "Right Center Midfielder": "midfielder",
    "Left Center Midfielder": "midfielder",
    "Attacking Center Midfielder": "midfielder",
    "Center Forward": "forward",
    "Right Forward": "forward",
    "Left Forward": "forward",
}


def metrica_epts_position_group(position_name: str | None) -> str | None:
    """Map one raw EPTS position_type, ignoring the formation suffix."""
    if not position_name:
        return None
    base = str(position_name).strip()
    if "(" in base:
        base = base.split("(", 1)[0].strip()
    return METRICA_EPTS_POSITION_GROUP_MAP.get(base)


@dataclass(frozen=True)
class ImputationConfig:
    """Deterministic masking, fitting, and evidence-gate parameters."""

    min_visible_players: int = 11
    max_visible_players: int = 18
    sample_stride_frames: int = 10
    validation_modulus: int = 5
    validation_remainder: int = 0
    min_team_visible: int = 4
    min_profile_samples: int = 30
    max_reference_gap_seconds: float = 30.0
    recent_reference_cutoff_seconds: float = 5.0
    imputed_speed_discount: float = 0.7
    rmse_improvement_gate: float = 0.20
    median_error_gate_metres: float = 7.0
    downstream_drop_gate_percentage_points: float = 1.0
    random_seed: int = 20260802

    def validate(self) -> None:
        """Reject masking or gate settings that would make evidence ambiguous."""
        if not 1 <= self.min_visible_players <= self.max_visible_players <= 22:
            raise ValueError("Visible-player bounds must stay between 1 and 22.")
        if self.sample_stride_frames < 1 or self.validation_modulus < 2:
            raise ValueError("Masking stride and validation modulus are invalid.")
        if not 0 <= self.validation_remainder < self.validation_modulus:
            raise ValueError("validation_remainder must fit validation_modulus.")
        if self.min_team_visible < 1 or self.min_profile_samples < 1:
            raise ValueError("Imputation sample thresholds must be positive.")
        if self.max_reference_gap_seconds <= 0:
            raise ValueError("max_reference_gap_seconds must be positive.")
        if not 0 < self.recent_reference_cutoff_seconds <= self.max_reference_gap_seconds:
            raise ValueError(
                "recent_reference_cutoff_seconds must fit the reference window."
            )
        if not 0 < self.imputed_speed_discount <= 1:
            raise ValueError("imputed_speed_discount must be in (0, 1].")
        if not 0 <= self.rmse_improvement_gate < 1:
            raise ValueError("rmse_improvement_gate must be in [0, 1).")
        if self.median_error_gate_metres <= 0:
            raise ValueError("median_error_gate_metres must be positive.")
        if self.downstream_drop_gate_percentage_points < 0:
            raise ValueError(
                "downstream_drop_gate_percentage_points cannot be negative."
            )

    def to_dict(self) -> dict[str, Any]:
        """Return imputation settings in a JSON-compatible representation."""
        return asdict(self)


@dataclass(frozen=True)
class SegmentFilter:
    """Select a match interval or possession for one analysis revision."""

    preset: str = "full_match"
    start_second: float | None = None
    end_second: float | None = None
    possession_id: int | None = None

    def validate(self) -> None:
        """Raise a clear error when the requested interval is invalid."""
        allowed = {"full_match", "first_half", "second_half", "custom", "tracking_clip"}
        if self.preset not in allowed:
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
    model_version: str = "v2"
    reaction_time: float = 0.4
    effective_speed: float = 6.0
    lambda_: float = 1.8
    max_reach: float = 25.0
    key_frame_full_render: bool = True
    prior_strength: float = 20.0
    speed_percentile: float = 85.0
    min_detected_samples: int = 5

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
        if self.model_version not in {"v1", "v2"}:
            raise ValueError("model_version must be 'v1' or 'v2'.")
        if self.reaction_time < 0:
            raise ValueError("reaction_time cannot be negative.")
        if self.effective_speed <= 0 or self.lambda_ <= 0:
            raise ValueError("effective_speed and lambda_ must be positive.")
        if self.max_reach <= 0:
            raise ValueError("max_reach must be greater than zero.")
        if self.prior_strength < 0:
            raise ValueError("prior_strength cannot be negative.")
        if not 50 <= self.speed_percentile <= 99:
            raise ValueError("speed_percentile must stay between 50 and 99.")
        if self.min_detected_samples < 1:
            raise ValueError("min_detected_samples must be at least one.")

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible model parameter representation."""
        return asdict(self)


@dataclass(frozen=True)
class KeyMomentScoreConfig:
    """Transparent weights for deterministic key-moment importance scores."""

    goal: float = 50.0
    shot: float = 10.0
    shot_xg_multiplier: float = 20.0
    turnover_leading_to_shot: float = 25.0
    progressive_pass: float = 12.0
    final_third_entry: float = 10.0
    possession_ends_in_shot: float = 8.0
    set_piece: float = 4.0
    interaction_change_multiplier: float = 40.0
    interaction_change_threshold: float = 0.08
    interaction_change_max_score: float = 10.0
    context_before_seconds: float = 5.0
    context_after_seconds: float = 5.0

    def validate(self) -> None:
        """Reject negative weights or invalid playback context."""
        numeric = asdict(self)
        if any(float(value) < 0 for value in numeric.values()):
            raise ValueError("Key-moment score weights cannot be negative.")
        if (
            self.context_before_seconds <= 0
            or self.context_after_seconds <= 0
        ):
            raise ValueError("Key-moment playback context must be positive.")

    def to_dict(self) -> dict[str, Any]:
        """Return scoring weights in a JSON-compatible representation."""
        return asdict(self)


@dataclass(frozen=True)
class DenseSegmentConfig:
    """Evidence and playback thresholds for dense event-snapshot segments."""

    default_before_seconds: float = 10.0
    default_after_seconds: float = 2.0
    maximum_window_seconds: float = 30.0
    gap_warning_seconds: float = 1.5
    minimum_visible_players: int = 8

    def validate(self) -> None:
        """Reject unsafe windows or non-positive quality thresholds."""
        if self.default_before_seconds < 0 or self.default_after_seconds < 0:
            raise ValueError("Dense-segment context cannot be negative.")
        if self.maximum_window_seconds <= 0:
            raise ValueError("Dense-segment maximum window must be positive.")
        if self.gap_warning_seconds <= 0:
            raise ValueError("Dense-segment gap warning must be positive.")
        if self.minimum_visible_players < 1:
            raise ValueError(
                "Dense-segment minimum visible players must be positive."
            )

    def to_dict(self) -> dict[str, Any]:
        """Return dense-segment thresholds as JSON-compatible values."""
        return asdict(self)


@dataclass(frozen=True)
class TrackingConfig:
    """Validation, interpolation, and kinematics settings for tracking data."""

    pitch_length: float = 120.0
    pitch_width: float = 80.0
    max_gap_seconds: float = 0.20
    interpolate_short_gaps: bool = False
    max_interpolation_gap_seconds: float = 0.12
    smoothing_window: int = 3
    max_speed_mps: float = 12.0
    jump_speed_mps: float = 12.0
    frame_rate_cv_warning: float = 0.10

    def validate(self) -> None:
        """Raise when tracking validation settings are unsafe or ambiguous."""
        if self.pitch_length <= 0 or self.pitch_width <= 0:
            raise ValueError("Tracking pitch dimensions must be positive.")
        if self.max_gap_seconds <= 0:
            raise ValueError("max_gap_seconds must be greater than zero.")
        if self.max_interpolation_gap_seconds <= 0:
            raise ValueError(
                "max_interpolation_gap_seconds must be greater than zero."
            )
        if self.max_interpolation_gap_seconds > self.max_gap_seconds:
            raise ValueError(
                "max_interpolation_gap_seconds cannot exceed max_gap_seconds."
            )
        if self.smoothing_window < 1 or self.smoothing_window % 2 == 0:
            raise ValueError("smoothing_window must be a positive odd integer.")
        if self.max_speed_mps <= 0 or self.jump_speed_mps <= 0:
            raise ValueError("Tracking speed thresholds must be positive.")
        if self.frame_rate_cv_warning < 0:
            raise ValueError("frame_rate_cv_warning cannot be negative.")

    def to_dict(self) -> dict[str, Any]:
        """Return tracking settings in JSON-compatible form."""
        return asdict(self)


@dataclass(frozen=True)
class VectorFieldConfig:
    """Parameters for the experimental player-motion vector aggregation."""

    pitch_length: float = 120.0
    pitch_width: float = 80.0
    grid_x: int = 30
    grid_y: int = 20
    influence_radius: float = 7.0
    decay_exponent: float = 2.0
    minimum_weight: float = 1e-6

    def validate(self) -> None:
        """Validate vector grid and numerical-stability parameters."""
        if self.pitch_length <= 0 or self.pitch_width <= 0:
            raise ValueError("Vector pitch dimensions must be positive.")
        if not 12 <= self.grid_x <= 120 or not 8 <= self.grid_y <= 80:
            raise ValueError("Vector grid must stay within 12-120 by 8-80.")
        if self.influence_radius <= 0 or self.decay_exponent <= 0:
            raise ValueError(
                "Vector influence radius and decay exponent must be positive."
            )
        if self.minimum_weight <= 0:
            raise ValueError("minimum_weight must be greater than zero.")

    def to_dict(self) -> dict[str, Any]:
        """Return vector-field settings in JSON-compatible form."""
        return asdict(self)
