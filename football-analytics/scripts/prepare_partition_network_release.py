"""Stage the read-only fixed-partition display from a verified public release."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
from prepare_decision_game_release import allowed
from prepare_research_i18n_release import sha

ROOT = Path(__file__).resolve().parents[1]
BASE_SHA = "aca7ef9c98aa645a5c7f42b36a3b158af4a60697a5f9771fbce7f11c996f6caf"
CHANGES = (
    "analytics/football_analytics/partition_network.py", "backend/app/api/pressing_lab.py",
    "frontend/static/js/partition-network.js", "frontend/static/js/pressing-lab.js",
    "frontend/static/css/partition-network.css", "frontend/templates/partition_network_panel.html",
    "frontend/templates/partition_network_reading.html", "frontend/templates/pressing_lab.html",
    "tests/test_partition_network.py", "tests/test_reception_network.py",
    "tests/partition_network.test.cjs", "tests/verify_partition_network_public.py",
    "scripts/audit_partition_network.py", "scripts/prepare_partition_network_release.py",
    "docs/preregistration/2026-10-21-partition-network-display-v1.md",
    "docs/reports/2026-10-21-partition-network-local.md",
    "docs/releases/2026-10-21-partition-network.md",
)


def stage(previous: Path, destination: Path) -> dict:
    """Overlay explicit code files without discovering or copying any private runtime data."""
    if sha(previous/"release-manifest.json") != BASE_SHA:
        raise ValueError("Unverified base manifest")
    old = json.loads((previous/"release-manifest.json").read_text())
    destination.mkdir(parents=True, exist_ok=False)
    app = destination/"football-analytics"

    def copy(source: Path, name: str, expected: str | None = None) -> None:
        """Fail closed on unsafe paths, symbolic links or changed base artifacts."""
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
    result = {"release_id": "20261021-partition-network-public-v1", "base_release": old["release_id"],
        "base_manifest_sha256": BASE_SHA, "files": files, "changed_whitelist": list(CHANGES),
        "unchanged_old_artifacts": len(preserved), "new_data_batches": [],
        "personal_records": "excluded", "raw_downloads": "excluded", "public_review_writes": False}
    (destination/"release-manifest.json").write_text(json.dumps(result, indent=2)+"\n")
    return {k:v for k,v in result.items() if k not in {"files", "changed_whitelist"}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    print(json.dumps(stage(args.previous, args.destination)))
