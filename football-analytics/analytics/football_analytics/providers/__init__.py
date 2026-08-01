"""Unified public football-data provider adapters."""

from .base import (
    DataProvenance,
    DatasetDescriptor,
    FootballDataProvider,
    ProviderCapabilities,
)
from .catalog import DATASET_CATALOG, get_dataset
from .registry import ProviderRegistry, build_default_registry
from .window import TrackingWindowSelection, select_skillcorner_tracking_window

__all__ = [
    "DATASET_CATALOG",
    "DataProvenance",
    "DatasetDescriptor",
    "FootballDataProvider",
    "ProviderCapabilities",
    "ProviderRegistry",
    "TrackingWindowSelection",
    "build_default_registry",
    "get_dataset",
    "select_skillcorner_tracking_window",
]
