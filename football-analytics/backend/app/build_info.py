"""Runtime build provenance for reproducible local and hosted pages."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


APP_VERSION = "0.3.2"


def collect_build_info(project_root: Path) -> dict[str, Any]:
    """Return a stable code/config fingerprint without requiring Git at runtime."""
    commit = os.getenv("VERCEL_GIT_COMMIT_SHA") or os.getenv(
        "FOOTBALL_ANALYTICS_GIT_COMMIT"
    )
    dirty: bool | None = None
    if not commit:
        commit = _git_output(project_root, "rev-parse", "HEAD")
        status = _git_output(project_root, "status", "--porcelain")
        dirty = None if status is None else bool(status)
    source_files = [
        project_root / "analytics/football_analytics/config.py",
        project_root / "analytics/football_analytics/defensive_forces.py",
        project_root / "analytics/football_analytics/defensive_forces_phase2.py",
        project_root / "analytics/football_analytics/trajectory_baseline.py",
    ]
    return {
        "app_version": APP_VERSION,
        "git_commit": commit[:12] if commit else "unavailable",
        "git_dirty": dirty,
        "model_code_digest": _digest_files(source_files),
        "started_at": datetime.now(timezone.utc).isoformat(),
    }


def _git_output(project_root: Path, *args: str) -> str | None:
    """Run a read-only Git command and return stripped output when available."""
    try:
        result = subprocess.run(
            ["git", *args],
            cwd=project_root,
            check=True,
            capture_output=True,
            text=True,
            timeout=3,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout.strip()


def _digest_files(paths: list[Path]) -> str:
    """Hash model source bytes in a deterministic path order."""
    digest = hashlib.sha256()
    available = 0
    for path in sorted(paths, key=lambda item: str(item)):
        if not path.exists():
            continue
        digest.update(path.name.encode("utf-8"))
        digest.update(path.read_bytes())
        available += 1
    if not available:
        return "unavailable"
    return digest.hexdigest()[:12]


def build_info_json(info: dict[str, Any]) -> str:
    """Serialize build information for optional diagnostics."""
    return json.dumps(info, ensure_ascii=True, sort_keys=True)
