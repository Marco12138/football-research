"""Whitelist additions on top of a verified previous release, excluding private opinions."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[1]
RUN = "20261014-player-view-v1b"
CHANGES = (
    "analytics/football_analytics/player_view.py", "backend/app/api/player_view.py", "backend/app/main.py",
    "frontend/templates/player_view.html", "frontend/templates/pressing_lab.html", "frontend/templates/wide_pressure.html",
    "frontend/static/js/player-view.js", "frontend/static/js/player-view-core.mjs",
    "frontend/static/js/player-view-entry.js",
    "frontend/static/css/player-view.css", "frontend/static/css/player-view-controls.css", "vercel.json", ".vercelignore",
)


def sha(path: Path) -> str:
    """Digest release content without involving repository or private runtime state."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stage(previous: Path, destination: Path) -> dict:
    """Verify the previous release and add only reviewed files and one immutable batch."""
    old = json.loads((previous/"release-manifest.json").read_text())
    app = destination/"football-analytics"
    destination.mkdir(parents=True, exist_ok=False)
    for name, expected in old["files"].items():
        source = previous/"football-analytics"/name
        if sha(source) != expected:
            raise ValueError(f"Previous release hash mismatch: {name}")
        target = app/name; target.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(source, target)
    selected = list(CHANGES)
    selected += [str(p.relative_to(ROOT)) for p in (ROOT/"frontend/static/vendor/three/0.180.0").glob("*") if p.is_file()]
    folder = ROOT/"outputs/player_view"/RUN
    manifest = json.loads((folder/"manifest.json").read_text())
    for name, expected in manifest["files"].items():
        if sha(folder/name) != expected:
            raise ValueError(f"New artifact hash mismatch: {name}")
        selected.append(str((folder/name).relative_to(ROOT)))
    selected.append(str((folder/"manifest.json").relative_to(ROOT)))
    for name in selected:
        source = ROOT/name
        if source.is_symlink() or name.startswith(("var/", "data/downloads/")):
            raise ValueError("Private or ambiguous release path")
        target = app/name; target.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(source, target)
    config = json.loads((app/"vercel.json").read_text())
    assert len(config["functions"]["api/index.py"]["includeFiles"]) <= 256
    (destination/".vercel").mkdir()
    shutil.copy2(previous/".vercel/project.json", destination/".vercel/project.json")
    files = {str(p.relative_to(app)): sha(p) for p in sorted(app.rglob("*")) if p.is_file()}
    receipt = {"release_id": RUN, "base_release": old["release_id"], "base_commit": old["base_commit"], "files": files,
               "changed_whitelist": selected, "private_reviews": "excluded", "case_count": 32,
               "bytes": sum(p.stat().st_size for p in app.rglob("*") if p.is_file())}
    (destination/"release-manifest.json").write_text(json.dumps(receipt, indent=2)+"\n")
    return {k:v for k,v in receipt.items() if k not in {"files","changed_whitelist"}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous", type=Path); parser.add_argument("destination", type=Path)
    args = parser.parse_args(); print(json.dumps(stage(args.previous, args.destination)))
