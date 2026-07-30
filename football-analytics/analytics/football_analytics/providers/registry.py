"""Provider registration and discovery."""

from __future__ import annotations

from .base import FootballDataProvider


class ProviderRegistry:
    """Store provider adapters under stable identifiers."""

    def __init__(self) -> None:
        self._providers: dict[str, FootballDataProvider] = {}

    def register(self, provider: FootballDataProvider) -> None:
        """Register one provider and reject accidental identifier collisions."""
        if not provider.provider_id:
            raise ValueError("provider_id cannot be empty.")
        if provider.provider_id in self._providers:
            raise ValueError(f"Provider already registered: {provider.provider_id}")
        self._providers[provider.provider_id] = provider

    def get(self, provider_id: str) -> FootballDataProvider:
        """Return one provider adapter."""
        try:
            return self._providers[provider_id]
        except KeyError as exc:
            raise KeyError(f"Unknown provider: {provider_id}") from exc

    def all(self) -> list[FootballDataProvider]:
        """Return adapters sorted by stable provider identifier."""
        return [self._providers[key] for key in sorted(self._providers)]

    def describe(self) -> list[dict[str, object]]:
        """Return provider-level capabilities and boundaries for APIs."""
        return [
            {
                "provider_id": provider.provider_id,
                "name": provider.display_name,
                "capabilities": provider.get_capabilities().to_dict(),
                "attribution": provider.get_attribution(),
                "limitations": provider.get_limitations(),
            }
            for provider in self.all()
        ]


def build_default_registry() -> ProviderRegistry:
    """Build the application registry without import-time global mutation."""
    from .fifa_aggregate import FifaAggregateProvider
    from .metrica import MetricaProvider
    from .openfootball import OpenFootballProvider
    from .skillcorner import SkillCornerProvider
    from .statsbomb import StatsBombProvider

    registry = ProviderRegistry()
    for provider in (
        StatsBombProvider(),
        FifaAggregateProvider(),
        OpenFootballProvider(),
        MetricaProvider(),
        SkillCornerProvider(),
    ):
        registry.register(provider)
    return registry
