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

    @classmethod
    def from_environment(cls) -> "Settings":
        """Build settings without requiring a third-party environment loader."""
        project_root = Path(__file__).resolve().parents[2]
        var_dir = Path(os.getenv("FOOTBALL_ANALYTICS_VAR_DIR", project_root / "var"))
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
        )

    @property
    def analyses_dir(self) -> Path:
        """Return private per-analysis artifact storage."""
        return self.var_dir / "analyses"

    @property
    def sample_cache_dir(self) -> Path:
        """Return the re-downloadable sample cache directory."""
        return self.var_dir / "sample_cache"

    @property
    def evaluation_dir(self) -> Path:
        """Return versioned model-comparison artifacts."""
        return Path(
            os.getenv(
                "FOOTBALL_ANALYTICS_EVALUATION_DIR",
                self.project_root / "outputs" / "evaluation",
            )
        )

    def ensure_directories(self) -> None:
        """Create runtime directories before database or storage access."""
        self.var_dir.mkdir(parents=True, exist_ok=True)
        self.analyses_dir.mkdir(parents=True, exist_ok=True)
        self.sample_cache_dir.mkdir(parents=True, exist_ok=True)
        self.evaluation_dir.mkdir(parents=True, exist_ok=True)
