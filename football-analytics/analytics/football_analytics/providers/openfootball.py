"""OpenFootball CC0 World Cup metadata and results adapter."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .base import FootballDataProvider, ProviderCapabilities


class OpenFootballProvider(FootballDataProvider):
    """Read Football.TXT-generated World Cup JSON metadata."""

    provider_id = "openfootball"
    display_name = "OpenFootball"

    def get_capabilities(
        self,
        source: str | Path | None = None,
    ) -> ProviderCapabilities:
        """Declare result and metadata support only."""
        return ProviderCapabilities(results=True)

    def load_matches(self, source: str | Path) -> list[dict[str, Any]]:
        """Read the generated World Cup JSON match list."""
        payload = json.loads(Path(source).read_text(encoding="utf-8"))
        matches = payload.get("matches") if isinstance(payload, dict) else None
        if not isinstance(matches, list):
            raise ValueError("OpenFootball JSON must contain a matches list.")
        return [row for row in matches if isinstance(row, dict)]

    def get_attribution(self) -> str:
        """Return public-domain source attribution."""
        return "Source: OpenFootball World Cup data (CC0)."

    def get_limitations(self) -> list[str]:
        """Return the metadata-only boundary."""
        return [
            "Community-maintained data, not an official FIFA API.",
            "No pass, shot-coordinate, freeze-frame, or tracking records.",
        ]
