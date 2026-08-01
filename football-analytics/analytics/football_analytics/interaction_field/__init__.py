"""Experimental scalar interaction-field model."""

from .dense_segment import build_dense_event_segment
from .model import (
    compute_interaction_animation,
    compute_interaction_field,
    gaussian_player_influence,
)
from .pitch_control import (
    build_keyframe_pitch_control,
    calibrate_tracking_players,
    calibration_for_position,
    compute_arrival_time_pitch_control,
    impute_missing_tracking_players,
)
from .tracking_scalar import compute_tracking_scalar_fields
from .vector import compute_motion_vector_field

__all__ = [
    "build_dense_event_segment",
    "compute_interaction_animation",
    "compute_interaction_field",
    "compute_arrival_time_pitch_control",
    "compute_motion_vector_field",
    "compute_tracking_scalar_fields",
    "build_keyframe_pitch_control",
    "calibrate_tracking_players",
    "calibration_for_position",
    "gaussian_player_influence",
    "impute_missing_tracking_players",
]
