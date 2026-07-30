"""Provider contracts, capability declarations, and provenance records."""

from __future__ import annotations

from abc import ABC
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class ProviderCapabilities:
    """Describe exactly which analysis layers a data source can support."""

    results: bool = False
    aggregate_statistics: bool = False
    events: bool = False
    lineups: bool = False
    freeze_frames: bool = False
    continuous_tracking: bool = False
    ball_tracking: bool = False
    dynamic_events: bool = False
    phases_of_play: bool = False

    def to_dict(self) -> dict[str, bool]:
        """Return a stable JSON-compatible capability declaration."""
        return asdict(self)

    def supports(self, feature: str) -> bool:
        """Return whether one declared feature is available."""
        if feature not in self.to_dict():
            raise KeyError(f"Unknown provider capability: {feature}")
        return bool(getattr(self, feature))

    def analysis_features(self) -> dict[str, bool]:
        """Map source evidence to user-facing analysis availability."""
        return {
            "match_information": self.results,
            "statistics_panel": self.aggregate_statistics or self.events,
            "event_maps": self.events,
            "pass_network": self.events,
            "shot_map": self.events,
            "event_interaction_field": self.events and self.freeze_frames,
            "continuous_animation": self.continuous_tracking,
            "velocity_field": self.continuous_tracking,
            "ball_layer": self.ball_tracking,
        }


@dataclass
class DataProvenance:
    """Evidence and usage boundary attached to every analysis result."""

    provider: str
    source_url: str
    license_or_terms: str
    data_level: str
    competition: str | None = None
    season: str | None = None
    downloaded_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    historical_proxy: bool = False
    public_distribution_allowed: bool = False
    known_limitations: list[str] = field(default_factory=list)
    source_version: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible provenance object."""
        return asdict(self)


@dataclass(frozen=True)
class DatasetDescriptor:
    """Catalog metadata for one legally obtainable dataset or reference."""

    dataset_id: str
    provider_id: str
    title: str
    competition: str
    season: str
    match_count: int | None
    capabilities: ProviderCapabilities
    source_url: str
    license_or_terms: str
    terms_url: str
    status: str
    limitations: tuple[str, ...] = ()
    historical_proxy: bool = False
    download_size_note: str | None = None
    sample_supported: bool = False
    local_paths: tuple[str, ...] = ()

    def to_dict(self, project_root: Path | None = None) -> dict[str, Any]:
        """Return a catalog row with optional local availability inspection."""
        payload = asdict(self)
        payload["capabilities"] = self.capabilities.to_dict()
        payload["analysis_features"] = self.capabilities.analysis_features()
        payload["limitations"] = list(self.limitations)
        payload["local_paths"] = list(self.local_paths)
        if project_root is not None and self.local_paths:
            payload["downloaded"] = all(
                (project_root / path).exists() for path in self.local_paths
            )
        else:
            payload["downloaded"] = False
        return payload


class FootballDataProvider(ABC):
    """Common provider interface with explicit unsupported-operation errors."""

    provider_id: str = "unknown"
    display_name: str = "Unknown provider"

    def inspect_source(self, source: str | Path) -> dict[str, Any]:
        """Inspect a local source without loading an entire dataset."""
        path = Path(source)
        return {"exists": path.exists(), "path": str(path)}

    def load_matches(self, source: str | Path) -> Any:
        """Load match metadata when supported."""
        raise NotImplementedError(
            f"{self.display_name} does not implement match metadata loading."
        )

    def load_events(self, source: str | Path) -> Any:
        """Load event data when supported."""
        raise NotImplementedError(
            f"{self.display_name} does not implement event loading."
        )

    def load_tracking(self, source: str | Path, **_: Any) -> Any:
        """Load continuous tracking when supported."""
        raise NotImplementedError(
            f"{self.display_name} does not provide continuous tracking."
        )

    def load_lineups(self, source: str | Path) -> Any:
        """Load lineup data when supported."""
        raise NotImplementedError(
            f"{self.display_name} does not implement lineup loading."
        )

    def get_capabilities(
        self,
        source: str | Path | None = None,
    ) -> ProviderCapabilities:
        """Return provider or inspected-source capabilities."""
        raise NotImplementedError

    def get_attribution(self) -> str:
        """Return the required or requested public attribution."""
        raise NotImplementedError

    def get_limitations(self) -> list[str]:
        """Return source-specific evidence limitations."""
        raise NotImplementedError
