"""Unified public football-data provider adapters."""

from .base import (
    DataProvenance,
    DatasetDescriptor,
    FootballDataProvider,
    ProviderCapabilities,
)
from .catalog import DATASET_CATALOG, get_dataset
from .registry import ProviderRegistry, build_default_registry

__all__ = [
    "DATASET_CATALOG",
    "DataProvenance",
    "DatasetDescriptor",
    "FootballDataProvider",
    "ProviderCapabilities",
    "ProviderRegistry",
    "build_default_registry",
    "get_dataset",
]
