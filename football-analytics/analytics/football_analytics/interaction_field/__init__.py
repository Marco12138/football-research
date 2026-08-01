"""Experimental scalar interaction-field model."""

from .dense_segment import build_dense_event_segment
from .evaluation import (
    build_evaluation_result,
    evaluate_control_at_point,
    evaluate_revision,
    next_touch_observation,
    select_evaluation_events,
    wilson_interval,
)
from .calibration_library import (
    aggregate_calibration_samples,
    blend_calibration_values,
    build_library,
    calibration_samples,
    load_library,
    update_library,
)
from .model import (
    compute_interaction_animation,
    compute_interaction_field,
    gaussian_player_influence,
)
from .pitch_control import (
    build_keyframe_pitch_control,
    blend_player_calibration,
    calibrate_tracking_players,
    calibration_for_position,
    compute_arrival_time_pitch_control,
    impute_missing_tracking_players,
)
from .tracking_scalar import compute_tracking_scalar_fields
from .vector import compute_motion_vector_field

__all__ = [
    "build_dense_event_segment",
    "build_evaluation_result",
    "aggregate_calibration_samples",
    "blend_calibration_values",
    "build_library",
    "calibration_samples",
    "compute_interaction_animation",
    "compute_interaction_field",
    "compute_arrival_time_pitch_control",
    "compute_motion_vector_field",
    "compute_tracking_scalar_fields",
    "build_keyframe_pitch_control",
    "blend_player_calibration",
    "calibrate_tracking_players",
    "calibration_for_position",
    "gaussian_player_influence",
    "impute_missing_tracking_players",
    "evaluate_control_at_point",
    "evaluate_revision",
    "load_library",
    "update_library",
    "next_touch_observation",
    "select_evaluation_events",
    "wilson_interval",
]
