"""Reusable analytics engine for the Football Interaction Analytics Platform."""

from .config import (
    InteractionFieldConfig,
    SegmentFilter,
    TrackingConfig,
    VectorFieldConfig,
)
from .pipeline import run_analysis

__all__ = [
    "InteractionFieldConfig",
    "SegmentFilter",
    "TrackingConfig",
    "VectorFieldConfig",
    "run_analysis",
]
