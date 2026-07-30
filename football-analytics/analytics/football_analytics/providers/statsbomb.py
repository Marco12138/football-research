"""StatsBomb Open Data provider adapter."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..ingestion.statsbomb import load_statsbomb_bundle
from .base import (
    DataProvenance,
    FootballDataProvider,
    ProviderCapabilities,
)


class StatsBombProvider(FootballDataProvider):
    """Adapt StatsBomb events, lineups, and optional 360 freeze frames."""

    provider_id = "statsbomb"
    display_name = "StatsBomb Open Data"

    def get_capabilities(
        self,
        source: str | Path | None = None,
    ) -> ProviderCapabilities:
        """Return source-aware StatsBomb capabilities."""
        if source is None:
            return ProviderCapabilities(
                results=True,
                aggregate_statistics=True,
                events=True,
                lineups=True,
                freeze_frames=True,
            )
        root = Path(source)
        return ProviderCapabilities(
            results=True,
            aggregate_statistics=True,
            events=(root / "events.json").exists(),
            lineups=(root / "lineups.json").exists(),
            freeze_frames=(root / "three-sixty.json").exists(),
        )

    def load_bundle(
        self,
        source: str | Path,
        match_id: int | None = None,
        provenance: DataProvenance | None = None,
    ):
        """Load a conventional local StatsBomb match directory."""
        root = Path(source)
        if not root.is_dir():
            raise ValueError("StatsBomb source must be a match directory.")
        events = root / "events.json"
        return load_statsbomb_bundle(
            events_path=events,
            matches_path=_optional(root / "matches.json"),
            lineups_path=_optional(root / "lineups.json"),
            three_sixty_path=_optional(root / "three-sixty.json"),
            match_id=match_id,
            provenance=(provenance.to_dict() if provenance else None),
        )

    def inspect_source(self, source: str | Path) -> dict[str, Any]:
        """Inspect expected local files and expose feature availability."""
        root = Path(source)
        return {
            "exists": root.is_dir(),
            "path": str(root),
            "files": {
                name: (root / filename).exists()
                for name, filename in {
                    "events": "events.json",
                    "matches": "matches.json",
                    "lineups": "lineups.json",
                    "three_sixty": "three-sixty.json",
                }.items()
            },
            "capabilities": self.get_capabilities(root).to_dict(),
        }

    def get_attribution(self) -> str:
        """Return StatsBomb's publication attribution requirement."""
        return "Data: StatsBomb Open Data. Cite StatsBomb when publishing."

    def get_limitations(self) -> list[str]:
        """Return evidence limits specific to the open dataset."""
        return [
            "360 data are event-time freeze frames, not continuous tracking.",
            "Open competitions and seasons vary; availability must be inspected.",
        ]


def _optional(path: Path) -> Path | None:
    """Return an existing optional path."""
    return path if path.exists() else None
