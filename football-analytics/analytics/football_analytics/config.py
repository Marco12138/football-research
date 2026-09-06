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
class TrajectoryBaselineConfig:
    """Shared settings for deterministic trajectory baselines and calibration."""

    history_seconds: float = 1.0
    cv_history_seconds: float = 0.2
    horizons_seconds: tuple[float, ...] = (0.2, 0.4, 1.0, 2.0, 3.0)
    sample_step_seconds: float = 1.0
    player_max_speed: float = 12.0
    player_max_acceleration: float = 8.0
    ball_max_speed: float = 35.0
    ball_max_acceleration: float = 30.0
    player_miss_threshold: float = 2.0
    ball_miss_threshold: float = 5.0
    calibration_quantiles: tuple[float, ...] = (0.5, 0.8, 0.95)
    coverage_lower_bound: float = 0.75
    coverage_upper_bound: float = 0.85
    timestamp_tolerance_frames: float = 0.55

    def validate(self) -> None:
        """Reject settings that would make evaluation or calibration ambiguous."""
        if self.history_seconds <= 0 or self.cv_history_seconds <= 0:
            raise ValueError("Trajectory history windows must be positive.")
        if self.cv_history_seconds > self.history_seconds:
            raise ValueError("CV history cannot exceed the fitted history window.")
        if not self.horizons_seconds or any(value <= 0 for value in self.horizons_seconds):
            raise ValueError("Trajectory horizons must be positive.")
        if tuple(sorted(self.horizons_seconds)) != self.horizons_seconds:
            raise ValueError("Trajectory horizons must be sorted.")
        if self.sample_step_seconds <= 0:
            raise ValueError("sample_step_seconds must be positive.")
        if min(
            self.player_max_speed,
            self.player_max_acceleration,
            self.ball_max_speed,
            self.ball_max_acceleration,
            self.player_miss_threshold,
            self.ball_miss_threshold,
        ) <= 0:
            raise ValueError("Physical caps and miss thresholds must be positive.")
        if any(not 0 < value < 1 for value in self.calibration_quantiles):
            raise ValueError("Calibration quantiles must stay within (0, 1).")
        if not 0 < self.coverage_lower_bound < self.coverage_upper_bound < 1:
            raise ValueError("Coverage gate bounds must stay within (0, 1).")
        if not 0 < self.timestamp_tolerance_frames <= 1:
            raise ValueError("timestamp_tolerance_frames must stay within (0, 1].")

    def to_dict(self) -> dict[str, Any]:
        """Return trajectory settings in a JSON-compatible representation."""
        return asdict(self)


@dataclass(frozen=True)
class CausalValidationConfig:
    """Predeclared robustness gates for causal defensive forecasting."""

    bootstrap_replicates: int = 2000
    bootstrap_block_seconds: float = 10.0
    bootstrap_seed: int = 20260821
    alignment_event_window_seconds: float = 0.5
    possession_shift_seconds: tuple[float, ...] = (0.0, 0.2, 0.4, 1.0)
    minimum_practical_improvement: float = 0.01
    cross_source_positive_fold_rate: float = 0.7

    def validate(self) -> None:
        """Reject settings that could make the robustness gate ambiguous."""
        if self.bootstrap_replicates < 200:
            raise ValueError("bootstrap_replicates must be at least 200")
        if self.bootstrap_block_seconds <= 0:
            raise ValueError("bootstrap_block_seconds must be positive")
        if self.alignment_event_window_seconds <= 0:
            raise ValueError("alignment_event_window_seconds must be positive")
        if not self.possession_shift_seconds or self.possession_shift_seconds[0] != 0:
            raise ValueError("possession_shift_seconds must start at zero")
        if any(value < 0 for value in self.possession_shift_seconds):
            raise ValueError("possession shifts cannot be negative")
        if not 0 <= self.minimum_practical_improvement < 1:
            raise ValueError("minimum_practical_improvement must be in [0, 1)")
        if not 0 < self.cross_source_positive_fold_rate <= 1:
            raise ValueError("cross_source_positive_fold_rate must be in (0, 1]")

    def to_dict(self) -> dict[str, Any]:
        """Return robustness settings in a JSON-compatible representation."""
        return asdict(self)


@dataclass(frozen=True)
class StrongKinematicNullConfig:
    """Frozen settings for the strong kinematic-null validation protocol.

    The two learned kinematic terms are fitted before any football-interaction
    term.  All tuning and standardisation must be confined to outer-fold
    training matches; this object intentionally centralises every gate that
    could otherwise drift between runs.
    """

    role_calibration_seconds: float = 300.0
    direction_calibration_seconds: float = 30.0
    velocity_history_seconds: float = 0.2
    acceleration_history_seconds: float = 1.0
    maximum_player_speed: float = 12.0
    maximum_player_acceleration: float = 8.0
    horizons_seconds: tuple[float, ...] = (0.2, 0.4, 0.7, 1.0, 1.5, 2.0)
    primary_horizon_seconds: float = 1.0
    sample_step_seconds: float = 1.0
    tuning_step_seconds: float = 4.0
    ridge_alpha: float = 10.0
    bootstrap_replicates: int = 2000
    permutation_replicates: int = 1000
    permutation_minimum_shift_seconds: float = 20.0
    random_seed: int = 20260907
    thinning_strides: tuple[int, ...] = (1, 5, 10)
    radial_bins_metres: tuple[float, ...] = (
        0.0, 2.0, 4.0, 6.0, 8.0, 10.0, 15.0, 20.0, 30.0, 1.0e9
    )
    minimum_practical_improvement: float = 0.01
    minimum_skillcorner_positive_folds: int = 7
    minimum_stride_five_retention: float = 0.50
    condition_number_warning: float = 30.0
    condition_number_severe: float = 100.0

    def validate(self) -> None:
        """Reject settings that would weaken or ambiguate the frozen test."""
        if min(self.role_calibration_seconds, self.direction_calibration_seconds) <= 0:
            raise ValueError("Causal calibration windows must be positive.")
        if min(self.velocity_history_seconds, self.acceleration_history_seconds) <= 0:
            raise ValueError("Kinematic history windows must be positive.")
        if min(self.maximum_player_speed, self.maximum_player_acceleration) <= 0:
            raise ValueError("Kinematic magnitude caps must be positive.")
        if not self.horizons_seconds or any(value <= 0 for value in self.horizons_seconds):
            raise ValueError("Prediction horizons must be positive.")
        if self.primary_horizon_seconds not in self.horizons_seconds:
            raise ValueError("Primary horizon must be one of horizons_seconds.")
        if min(self.sample_step_seconds, self.tuning_step_seconds) <= 0:
            raise ValueError("Sampling intervals must be positive.")
        if self.ridge_alpha < 0:
            raise ValueError("ridge_alpha cannot be negative.")
        if self.bootstrap_replicates < 200 or self.permutation_replicates < 100:
            raise ValueError("Robustness replicate counts are too small.")
        if self.permutation_minimum_shift_seconds <= 0:
            raise ValueError("Permutation shift must be positive.")
        if not self.thinning_strides or self.thinning_strides[0] != 1:
            raise ValueError("thinning_strides must start with the unthinned stream.")
        if tuple(sorted(self.radial_bins_metres)) != self.radial_bins_metres:
            raise ValueError("radial_bins_metres must be sorted.")
        if len(self.radial_bins_metres) < 3:
            raise ValueError("At least two radial distance bins are required.")
        if not 0 <= self.minimum_practical_improvement < 1:
            raise ValueError("minimum_practical_improvement must be in [0, 1).")
        if self.minimum_skillcorner_positive_folds < 1:
            raise ValueError("A positive-fold requirement is mandatory.")
        if not 0 < self.minimum_stride_five_retention <= 1:
            raise ValueError("Thinning retention must be in (0, 1].")
        if not 1 < self.condition_number_warning < self.condition_number_severe:
            raise ValueError("Condition-number thresholds are invalid.")

    def to_dict(self) -> dict[str, Any]:
        """Return the frozen protocol settings as JSON-compatible values."""
        return asdict(self)


@dataclass(frozen=True)
class MarkingNetworkConfig:
    """Operational thresholds for the experimental marking-network proxy.

    An edge requires spatial proximity and aligned movement directions. These
    defaults are project hypotheses for sensitivity analysis, not provider
    labels or validated tactical assignments.
    """

    distance_threshold_metres: float = 5.0
    angle_threshold_degrees: float = 30.0
    speed_floor_metres_per_second: float = 0.5
    velocity_history_seconds: float = 0.2
    max_player_speed: float = 12.0
    maximum_switch_gap_seconds: float = 0.5
    distance_sensitivity_metres: tuple[float, ...] = (3.0, 5.0, 7.0)
    angle_sensitivity_degrees: tuple[float, ...] = (15.0, 30.0, 45.0)

    def validate(self) -> None:
        """Reject thresholds that would make marking edges ambiguous."""
        if self.distance_threshold_metres <= 0:
            raise ValueError("distance_threshold_metres must be positive")
        if not 0 < self.angle_threshold_degrees <= 180:
            raise ValueError("angle_threshold_degrees must be in (0, 180]")
        if self.speed_floor_metres_per_second < 0:
            raise ValueError("speed_floor_metres_per_second cannot be negative")
        if self.velocity_history_seconds <= 0 or self.max_player_speed <= 0:
            raise ValueError("Velocity settings must be positive")
        if self.maximum_switch_gap_seconds <= 0:
            raise ValueError("maximum_switch_gap_seconds must be positive")
        if not self.distance_sensitivity_metres or any(
            value <= 0 for value in self.distance_sensitivity_metres
        ):
            raise ValueError("Distance sensitivity values must be positive")
        if not self.angle_sensitivity_degrees or any(
            not 0 < value <= 180 for value in self.angle_sensitivity_degrees
        ):
            raise ValueError("Angle sensitivity values must be in (0, 180]")

    def to_dict(self) -> dict[str, Any]:
        """Return marking-network settings in a JSON-compatible form."""
        return asdict(self)


@dataclass(frozen=True)
class MarkingValidationConfig:
    """Predeclared gates for validating marking-network proxy measures.

    These thresholds govern descriptive robustness and construct-review
    readiness. They are research gates, not tuned football-performance scores.
    """

    event_alignment_window_seconds: float = 1.0
    switch_permutation_replicates: int = 1000
    random_seed: int = 20260821
    minimum_human_reviews: int = 12
    minimum_positive_review_rate: float = 0.70
    minimum_threshold_rank_correlation: float = 0.70
    maximum_entropy_absolute_change: float = 0.10
    bootstrap_replicates: int = 2000
    cross_layer_primary_hypothesis: str = (
        "Phase-2 threat-opponent constraint is positively associated with "
        "marking-proxy duration within each provider."
    )

    def validate(self) -> None:
        """Reject settings that would make validation gates ambiguous."""
        if self.event_alignment_window_seconds <= 0:
            raise ValueError("event_alignment_window_seconds must be positive")
        if self.switch_permutation_replicates < 200:
            raise ValueError("switch_permutation_replicates must be at least 200")
        if self.minimum_human_reviews < 1:
            raise ValueError("minimum_human_reviews must be positive")
        if not 0 <= self.minimum_positive_review_rate <= 1:
            raise ValueError("minimum_positive_review_rate must be in [0, 1]")
        if not -1 <= self.minimum_threshold_rank_correlation <= 1:
            raise ValueError("minimum_threshold_rank_correlation must be in [-1, 1]")
        if self.maximum_entropy_absolute_change < 0:
            raise ValueError("maximum_entropy_absolute_change cannot be negative")
        if self.bootstrap_replicates < 200:
            raise ValueError("bootstrap_replicates must be at least 200")

    def to_dict(self) -> dict[str, Any]:
        """Return validation settings in a JSON-compatible representation."""
        return asdict(self)


@dataclass(frozen=True)
class EventTrackingAlignmentConfig:
    """Transparent event-to-tracking alignment quality thresholds."""

    search_window_frames: int = 5
    matched_distance_metres: float = 3.5
    acceleration_candidate_distance_metres: float = 3.0
    verified_offset_seconds: float = 0.2
    minimum_match_rate: float = 0.8
    on_ball_event_types: tuple[str, ...] = (
        "PASS",
        "SHOT",
        "CARRY",
        "SET PIECE",
        "BALL LOST",
        "RECOVERY",
    )

    def validate(self) -> None:
        """Reject thresholds that would make alignment evidence ambiguous."""
        if self.search_window_frames < 0:
            raise ValueError("search_window_frames cannot be negative.")
        if self.matched_distance_metres <= 0:
            raise ValueError("matched_distance_metres must be positive.")
        if not 0 < self.acceleration_candidate_distance_metres <= self.matched_distance_metres:
            raise ValueError(
                "acceleration_candidate_distance_metres must fit the match threshold."
            )
        if self.verified_offset_seconds < 0:
            raise ValueError("verified_offset_seconds cannot be negative.")
        if not 0 < self.minimum_match_rate <= 1:
            raise ValueError("minimum_match_rate must stay within (0, 1].")
        if not self.on_ball_event_types:
            raise ValueError("At least one on-ball event type is required.")

    def to_dict(self) -> dict[str, Any]:
        """Return alignment settings in a JSON-compatible representation."""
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
class EventValueConfig:
    """Interpretable event-only expected-threat model settings."""

    grid_x: int = 12
    grid_y: int = 8
    transition_prior_strength: float = 2.0
    action_prior_strength: float = 5.0
    goal_prior_strength: float = 5.0
    max_iterations: int = 100
    convergence_tolerance: float = 1e-8
    final_third_x: float = 80.0
    box_x: float = 102.0
    box_y_min: float = 18.0
    box_y_max: float = 62.0
    validation_auc_gate: float = 0.55
    validation_top_quartile_lift_gate: float = 1.10

    def validate(self) -> None:
        """Reject parameters that would make the xT estimate ambiguous."""
        if self.grid_x < 2 or self.grid_y < 2:
            raise ValueError("Event-value grid dimensions must be at least 2.")
        if min(
            self.transition_prior_strength,
            self.action_prior_strength,
            self.goal_prior_strength,
        ) < 0:
            raise ValueError("Event-value prior strengths cannot be negative.")
        if self.max_iterations < 1 or self.convergence_tolerance <= 0:
            raise ValueError("Event-value iteration settings must be positive.")
        if not 0 < self.validation_auc_gate < 1:
            raise ValueError("validation_auc_gate must stay within (0, 1).")
        if self.validation_top_quartile_lift_gate <= 0:
            raise ValueError("validation_top_quartile_lift_gate must be positive.")

    def to_dict(self) -> dict[str, Any]:
        """Return xT settings in a JSON-compatible representation."""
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
