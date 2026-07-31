"""Experimental scalar interaction-field model."""

from .dense_segment import build_dense_event_segment
from .model import (
    compute_interaction_animation,
    compute_interaction_field,
    gaussian_player_influence,
)
from .tracking_scalar import compute_tracking_scalar_fields
from .vector import compute_motion_vector_field

__all__ = [
    "build_dense_event_segment",
    "compute_interaction_animation",
    "compute_interaction_field",
    "compute_motion_vector_field",
    "compute_tracking_scalar_fields",
    "gaussian_player_influence",
]
