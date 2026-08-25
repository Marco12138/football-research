"""Environment-backed application settings."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    """Runtime paths, CORS origins, and sample-data metadata."""

    project_root: Path
    var_dir: Path
    database_url: str
    cors_origins: tuple[str, ...]
    sample_commit: str = "533862946a73"
    sample_match_id: int = 3895158
    serverless: bool = False
    cloud_storage_backend: str = "local"
    cloud_gateway_url: str | None = None
    cloud_gateway_token: str | None = None

    @classmethod
    def from_environment(cls) -> "Settings":
        """Build settings without requiring a third-party environment loader."""
        project_root = Path(__file__).resolve().parents[2]
        serverless = bool(os.getenv("VERCEL")) or os.getenv(
            "FOOTBALL_ANALYTICS_SERVERLESS", "false"
        ).lower() == "true"
        default_var_dir = (
            Path("/tmp/football-analytics") if serverless else project_root / "var"
        )
        var_dir = Path(os.getenv("FOOTBALL_ANALYTICS_VAR_DIR", default_var_dir))
        database_url = os.getenv(
            "FOOTBALL_ANALYTICS_DATABASE_URL",
            f"sqlite:///{var_dir / 'football_analytics.db'}",
        )
        origins = tuple(
            item.strip()
            for item in os.getenv(
                "FOOTBALL_ANALYTICS_CORS_ORIGINS",
                "http://localhost:8000,http://127.0.0.1:8000",
            ).split(",")
            if item.strip()
        )
        return cls(
            project_root=project_root,
            var_dir=var_dir,
            database_url=database_url,
            cors_origins=origins,
            serverless=serverless,
            cloud_storage_backend=os.getenv(
                "FOOTBALL_ANALYTICS_CLOUD_STORAGE", "local"
            ),
            cloud_gateway_url=os.getenv("FOOTBALL_ANALYTICS_CLOUD_GATEWAY_URL"),
            cloud_gateway_token=os.getenv("FOOTBALL_ANALYTICS_CLOUD_GATEWAY_TOKEN"),
        )

    @property
    def cloud_writes_enabled(self) -> bool:
        """Return whether a durable write adapter is active for this build."""
        # The public build currently packages verified read-only snapshots.
        # Merely naming a provider must never imply that persistence exists.
        if not self.serverless:
            return True
        return (
            self.cloud_storage_backend == "cloudflare"
            and bool(self.cloud_gateway_url)
            and bool(self.cloud_gateway_token)
        )

    @property
    def snapshot_dir(self) -> Path:
        """Return packaged, read-only analysis snapshots used in production."""
        return self.project_root / "vercel_frontend" / "data"

    @property
    def cloud_seed_dir(self) -> Path:
        """Return packaged raw inputs for reproducible public demo analyses."""
        return self.project_root / "cloud_seed"

    @property
    def analyses_dir(self) -> Path:
        """Return private per-analysis artifact storage."""
        return self.var_dir / "analyses"

    @property
    def sample_cache_dir(self) -> Path:
        """Return the re-downloadable sample cache directory."""
        return self.var_dir / "sample_cache"

    @property
    def public_download_dir(self) -> Path:
        """Return a writable cache for allow-listed public datasets."""
        if self.serverless:
            return self.var_dir / "public_downloads"
        return self.project_root / "data" / "downloads"

    @property
    def evaluation_dir(self) -> Path:
        """Return versioned model-comparison artifacts."""
        return Path(
            os.getenv(
                "FOOTBALL_ANALYTICS_EVALUATION_DIR",
                self.project_root / "outputs" / "evaluation",
            )
        )

    @property
    def event_value_model_path(self) -> Path:
        """Return the versioned event-only xT model artifact path."""
        return self.project_root / "data" / "processed" / "event_xt_model.json"

    def ensure_directories(self) -> None:
        """Create runtime directories before database or storage access."""
        self.var_dir.mkdir(parents=True, exist_ok=True)
        self.analyses_dir.mkdir(parents=True, exist_ok=True)
        self.sample_cache_dir.mkdir(parents=True, exist_ok=True)
        self.evaluation_dir.mkdir(parents=True, exist_ok=True)
