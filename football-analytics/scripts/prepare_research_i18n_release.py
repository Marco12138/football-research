"""Stage presentation-only research translations over an approved release."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil

from prepare_decision_game_release import allowed

ROOT = Path(__file__).resolve().parents[1]
CHANGES = (
    "backend/app/i18n.py",
    "frontend/static/i18n/research.json",
    "frontend/static/i18n/research-replay.json",
    "frontend/static/i18n/research-dynamic.json",
    "frontend/static/js/content-i18n.js",
    "frontend/static/js/strong_null_research.js",
    "frontend/static/js/marking_research.js",
    "frontend/static/js/wide-pressure-replay.js",
    "frontend/static/js/pressing-dynamics.js",
    "frontend/static/js/pressing-lab.js",
    "frontend/static/js/wide-pressure.js",
    "frontend/static/js/observed-replay.js",
    "frontend/static/js/player-view.js",
    "frontend/static/js/decision-game.js",
    "tests/test_research_i18n.py",
    "tests/research_i18n_runtime.cjs",
    "tests/research_i18n_browser.cjs",
    "scripts/audit_research_language.cjs",
    "scripts/prepare_research_i18n_release.py",
    "docs/reports/2026-10-19-research-english.md",
    "README.md",
)


def sha(path: Path) -> str:
    """Hash exact file bytes, including frozen data artifacts."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stage(previous: Path, destination: Path) -> dict:
    """Reject private paths and any change to analysis code or research outputs."""
    old = json.loads((previous / "release-manifest.json").read_text())
    destination.mkdir(parents=True, exist_ok=False)
    app = destination / "football-analytics"

    def copy(source: Path, name: str, expected: str | None = None) -> None:
        """Copy only validated regular files from explicit release paths."""
        if not allowed(name) or name.startswith("data/downloads/") or source.is_symlink():
            raise ValueError("Unsafe artifact: " + name)
        if expected is not None and sha(source) != expected:
            raise ValueError("Artifact hash changed: " + name)
        target = app / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)

    for name, expected in old["files"].items():
        copy(previous / "football-analytics" / name, name, expected)
    for name in CHANGES:
        if name.startswith(("analytics/", "outputs/", "data/")):
            raise ValueError("Presentation release cannot change scientific inputs")
        copy(ROOT / name, name)
    shutil.copy2(previous / ".vercelignore", destination / ".vercelignore")
    (destination / ".vercel").mkdir()
    shutil.copy2(previous / ".vercel/project.json", destination / ".vercel/project.json")
    files = {str(p.relative_to(app)): sha(p) for p in sorted(app.rglob("*")) if p.is_file()}
    frozen = {name: digest for name, digest in old["files"].items()
              if name.startswith(("analytics/", "outputs/", "data/"))}
    if any(files.get(name) != digest for name, digest in frozen.items()):
        raise ValueError("Scientific artifact changed")
    receipt = {
        "release_id": "20261019-research-english-public-v1",
        "base_release": old["release_id"],
        "base_manifest_sha256": sha(previous / "release-manifest.json"),
        "files": files, "changed_whitelist": list(CHANGES),
        "unchanged_scientific_files": len(frozen), "new_data_batches": [],
        "personal_records": "excluded", "raw_downloads": "excluded",
        "bytes": sum((app / name).stat().st_size for name in files),
    }
    (destination / "release-manifest.json").write_text(json.dumps(receipt, indent=2) + "\n")
    return {k: v for k, v in receipt.items() if k not in {"files", "changed_whitelist"}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    print(json.dumps(stage(args.previous, args.destination)))
