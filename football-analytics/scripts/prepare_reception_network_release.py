"""Stage the public, read-only reception network on a verified public base."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
from prepare_decision_game_release import allowed
from prepare_research_i18n_release import sha

ROOT = Path(__file__).resolve().parents[1]
BASE_SHA = "1796b90423dc1b7288ebda00cba3155048d8233a04b03d708b602823d96be5a3"
CHANGES = (
    "analytics/football_analytics/reception_network.py", "backend/app/api/pressing_lab.py",
    "frontend/static/js/reception-network.js", "frontend/static/js/pressing-lab.js",
    "frontend/static/css/reception-network.css", "frontend/templates/reception_network_panel.html",
    "frontend/templates/pressing_lab.html", "tests/test_reception_network.py",
    "tests/reception_network.test.cjs", "tests/reception_network_browser.cjs",
    "tests/verify_reception_network_public.py", "scripts/audit_local_reception_network.py",
    "scripts/prepare_reception_network_release.py", "docs/reports/2026-10-21-local-reception-network.md",
)


def stage(previous: Path, destination: Path) -> dict:
    """Copy explicit code paths only; no new data, reviews, practice records or runtime stores."""
    if sha(previous/"release-manifest.json") != BASE_SHA:
        raise ValueError("Unverified base manifest")
    old = json.loads((previous/"release-manifest.json").read_text())
    destination.mkdir(parents=True, exist_ok=False)
    app = destination/"football-analytics"
    def copy(source: Path, name: str, expected: str | None = None) -> None:
        """Reject symlinks, credentials and personal data before copying."""
        if not allowed(name) or name.startswith("data/downloads/") or source.is_symlink():
            raise ValueError("Unsafe release path: "+name)
        if expected and sha(source) != expected:
            raise ValueError("Source changed: "+name)
        target = app/name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
    for name, digest in old["files"].items():
        copy(previous/"football-analytics"/name, name, digest)
    for name in CHANGES:
        copy(ROOT/name, name)
    shutil.copy2(previous/".vercelignore", destination/".vercelignore")
    (destination/".vercel").mkdir()
    shutil.copy2(previous/".vercel/project.json", destination/".vercel/project.json")
    files = {str(p.relative_to(app)): sha(p) for p in sorted(app.rglob("*")) if p.is_file()}
    preserved = {n:h for n,h in old["files"].items() if n.startswith(("outputs/", "data/", "public/"))}
    if any(files[n] != h for n,h in preserved.items()):
        raise ValueError("Old public artifact changed")
    result = {"release_id": "20261021-reception-network-public-v1", "base_release": old["release_id"],
              "base_manifest_sha256": BASE_SHA, "files": files, "changed_whitelist": list(CHANGES),
              "unchanged_old_artifacts": len(preserved), "new_data_batches": [],
              "personal_records": "excluded", "raw_downloads": "excluded", "public_review_writes": False}
    (destination/"release-manifest.json").write_text(json.dumps(result, indent=2)+"\n")
    return {k:v for k,v in result.items() if k not in {"files", "changed_whitelist"}}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("previous", type=Path); p.add_argument("destination", type=Path)
    args = p.parse_args()
    print(json.dumps(stage(args.previous, args.destination)))
