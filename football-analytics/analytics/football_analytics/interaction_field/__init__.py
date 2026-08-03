"""Experimental scalar interaction-field model."""

from .animation_imputation import (
    ANIMATION_IMPUTATION_SCHEMA_VERSION,
    impute_event_snapshot_chunk_frames,
)
from .dense_segment import build_dense_event_segment
from .evaluation import (
    build_evaluation_result,
    classify_evaluation_split,
    deduplicate_evaluation_rows,
    evaluate_control_at_point,
    evaluate_revision,
    next_touch_observation,
    select_evaluation_events,
    wilson_interval,
)
from .calibration_library import (
    aggregate_calibration_samples,
    aggregate_samples_by_source,
    blend_calibration_values,
    build_library,
    calibration_samples,
    load_library,
    source_layer_key,
    update_library,
)
from .position_inference import infer_position_groups_from_tracking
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
from .imputation import (
    active_lineup_players,
    build_statsbomb_actor_history,
    dead_reckon_player,
    impute_statsbomb_players,
)
from .imputation_eval import (
    evaluate_imputation_records,
    mask_detected_players,
    visibility_distribution,
)
from .role_imputer import (
    fit_role_imputer,
    impute_role_slots,
    load_role_imputer,
    predict_role_position,
)
from .tracking_scalar import compute_tracking_scalar_fields
from .vector import compute_motion_vector_field
from .tuning import (
    DEFAULT_PARAMETER_CANDIDATES,
    independent_gate,
    select_tuning_candidate,
)

__all__ = [
    "ANIMATION_IMPUTATION_SCHEMA_VERSION",
    "build_dense_event_segment",
    "build_evaluation_result",
    "classify_evaluation_split",
    "deduplicate_evaluation_rows",
    "aggregate_calibration_samples",
    "aggregate_samples_by_source",
    "blend_calibration_values",
    "build_library",
    "calibration_samples",
    "infer_position_groups_from_tracking",
    "source_layer_key",
    "compute_interaction_animation",
    "compute_interaction_field",
    "compute_arrival_time_pitch_control",
    "compute_motion_vector_field",
    "compute_tracking_scalar_fields",
    "DEFAULT_PARAMETER_CANDIDATES",
    "build_keyframe_pitch_control",
    "blend_player_calibration",
    "calibrate_tracking_players",
    "calibration_for_position",
    "gaussian_player_influence",
    "impute_missing_tracking_players",
    "impute_event_snapshot_chunk_frames",
    "active_lineup_players",
    "build_statsbomb_actor_history",
    "dead_reckon_player",
    "impute_statsbomb_players",
    "evaluate_imputation_records",
    "mask_detected_players",
    "visibility_distribution",
    "fit_role_imputer",
    "impute_role_slots",
    "load_role_imputer",
    "predict_role_position",
    "independent_gate",
    "evaluate_control_at_point",
    "evaluate_revision",
    "load_library",
    "update_library",
    "next_touch_observation",
    "select_evaluation_events",
    "select_tuning_candidate",
    "wilson_interval",
]
