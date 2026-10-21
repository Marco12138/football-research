"""Publish a small, read-only actual-pass overlay on the verified public bundle."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil

from prepare_decision_game_release import allowed
from prepare_research_i18n_release import sha

ROOT = Path(__file__).resolve().parents[1]
BASE_SHA = "bf1de857632776555a8ec851a030c9fcc32c184bfb6bb10e044b279e4373abd4"
BATCH = "outputs/structure_diagnostics/20261021-pass-network-v1"
BATCH_FILES = ("81f26dd0c73b35ecfbf8.json", "5ad41431ee0760790fb6.json",
               "1b40e8895a7d08f3e750.json", "comparison.csv", "summary.json",
               "freeze.json", "protocol.md", "manifest.json")
CHANGES = (
    "analytics/football_analytics/pass_network.py", "backend/app/api/lane_evidence.py",
    "frontend/static/js/pass-network.js", "frontend/static/js/partition-network.js",
    "frontend/static/js/pressing-lab.js", "frontend/static/css/pass-network.css",
    "frontend/templates/pass_network_panel.html", "frontend/templates/pressing_lab.html",
    "scripts/build_pass_network.py", "scripts/prepare_pass_network_release.py",
    "tests/test_pass_network.py", "tests/pass_network.test.cjs", "tests/verify_pass_network_public.py",
    "docs/preregistration/2026-10-21-pass-network-comparison-v1.md",
    "docs/reports/2026-10-21-pass-network-comparison.md",
    "docs/releases/2026-10-21-pass-network.md",
) + tuple(f"{BATCH}/{name}" for name in BATCH_FILES)


def stage(previous: Path, destination: Path) -> dict:
    """Copy hash-verified public artifacts and explicit additions, never runtime discovery."""
    if sha(previous / "release-manifest.json") != BASE_SHA:
        raise ValueError("Unverified base manifest")
    old = json.loads((previous / "release-manifest.json").read_text())
    manifest = json.loads((ROOT / BATCH / "manifest.json").read_text())
    if manifest["status"] != "completed" or manifest["private_reviews_published"]:
        raise ValueError("Batch is not a completed public-only result")
    if set(manifest["files"]) != set(BATCH_FILES) - {"manifest.json"}:
        raise ValueError("Unexpected batch files")
    for name, digest in manifest["files"].items():
        if sha(ROOT / BATCH / name) != digest:
            raise ValueError("Frozen artifact changed: " + name)
    for name in BATCH_FILES[:3]:
        value = json.loads((ROOT / BATCH / name).read_text())
        if value["review_status"] != "pending_not_automatically_assessed":
            raise ValueError("Personal opinion must not enter this batch")
    destination.mkdir(parents=True, exist_ok=False)
    app = destination / "football-analytics"

    def copy(source: Path, name: str, expected: str | None = None) -> None:
        """Reject symlinks, private paths, raw downloads and source hash drift."""
        if not allowed(name) or name.startswith("data/downloads/") or source.is_symlink():
            raise ValueError("Unsafe release path: " + name)
        if expected and sha(source) != expected:
            raise ValueError("Source changed: " + name)
        target = app / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)

    for name, digest in old["files"].items():
        copy(previous / "football-analytics" / name, name, digest)
    for name in CHANGES:
        copy(ROOT / name, name)
    shutil.copy2(previous / ".vercelignore", destination / ".vercelignore")
    (destination / ".vercel").mkdir()
    shutil.copy2(previous / ".vercel/project.json", destination / ".vercel/project.json")
    files = {str(p.relative_to(app)): sha(p) for p in sorted(app.rglob("*")) if p.is_file()}
    preserved = {n: h for n, h in old["files"].items() if n.startswith(("outputs/", "data/", "public/"))}
    if any(files[n] != h for n, h in preserved.items()):
        raise ValueError("Old public artifact changed")
    result = {"release_id": "20261021-pass-network-public-v1", "base_release": old["release_id"],
              "base_manifest_sha256": BASE_SHA, "files": files, "changed_whitelist": list(CHANGES),
              "unchanged_old_artifacts": len(preserved), "new_data_batches": [BATCH],
              "personal_records": "excluded", "raw_downloads": "excluded", "public_review_writes": False}
    (destination / "release-manifest.json").write_text(json.dumps(result, indent=2) + "\n")
    return {k: v for k, v in result.items() if k not in {"files", "changed_whitelist"}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    print(json.dumps(stage(args.previous, args.destination)))
