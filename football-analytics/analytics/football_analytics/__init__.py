"""Reusable analytics engine for the Football Interaction Analytics Platform."""

from .config import InteractionFieldConfig, SegmentFilter
from .pipeline import run_analysis

__all__ = ["InteractionFieldConfig", "SegmentFilter", "run_analysis"]
