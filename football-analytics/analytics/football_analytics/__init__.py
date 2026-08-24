"""Reusable analytics engine for the Football Interaction Analytics Platform."""

from .config import (
    DenseSegmentConfig,
    EventValueConfig,
    InteractionFieldConfig,
    KeyMomentScoreConfig,
    POSITION_GROUP_BY_NAME,
    POSITION_GROUP_PRIORS,
    SegmentFilter,
    TrackingConfig,
    VectorFieldConfig,
)
from .pipeline import run_analysis

__all__ = [
    "DenseSegmentConfig",
    "EventValueConfig",
    "InteractionFieldConfig",
    "KeyMomentScoreConfig",
    "POSITION_GROUP_BY_NAME",
    "POSITION_GROUP_PRIORS",
    "SegmentFilter",
    "TrackingConfig",
    "VectorFieldConfig",
    "run_analysis",
]
