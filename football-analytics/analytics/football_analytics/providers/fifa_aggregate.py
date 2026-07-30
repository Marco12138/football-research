"""Conservative adapter for user-supplied FIFA aggregate statistics."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd

from .base import FootballDataProvider, ProviderCapabilities


class FifaAggregateProvider(FootballDataProvider):
    """Read authorized summary files without scraping FIFA web pages."""

    provider_id = "fifa_aggregate"
    display_name = "FIFA official aggregate reference"

    def get_capabilities(
        self,
        source: str | Path | None = None,
    ) -> ProviderCapabilities:
        """Declare results only until an authorized summary file is supplied."""
        return ProviderCapabilities(
            results=True,
            aggregate_statistics=source is not None and Path(source).exists(),
        )

    def load_matches(self, source: str | Path) -> list[dict[str, Any]]:
        """Load a local authorized JSON or CSV summary export."""
        path = Path(source)
        if path.suffix.lower() == ".csv":
            return pd.read_csv(path).where(pd.notna, None).to_dict("records")
        if path.suffix.lower() == ".json":
            payload = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(payload, list):
                return payload
            if isinstance(payload, dict):
                return payload.get("matches", [payload])
        raise ValueError("FIFA aggregate source must be a JSON or CSV file.")

    def get_attribution(self) -> str:
        """Return a conservative attribution statement."""
        return "Official reference: FIFA.com. Local summary use remains subject to FIFA terms."

    def get_limitations(self) -> list[str]:
        """Return the verified boundary of the official public page."""
        return [
            "No open raw event, 360, or tracking download was verified.",
            "The adapter never scrapes the dynamic FIFA statistics page.",
            "Aggregate rows cannot enable event maps or Interaction Field.",
        ]
