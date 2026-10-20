"""Stage an additive graph diagnostic on a hash-verified public deployment."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil

from prepare_decision_game_release import allowed
from prepare_research_i18n_release import sha

ROOT = Path(__file__).resolve().parents[1]
RUN = "20261021-passing-structure-v1"
BASE_SHA = "5d332443a436216050287b2e33d5845a9717d715a7483c84f5d99bd79f1426e6"
CHANGES = (
    "analytics/football_analytics/passing_structure.py",
    "backend/app/api/pressing_lab.py", "frontend/templates/pressing_lab.html",
    "frontend/static/js/pressing-lab.js", "frontend/static/js/passing-structure.js",
    "frontend/static/css/passing-structure.css", "pyproject.toml",
    "scripts/build_passing_structure.py", "scripts/prepare_passing_structure_release.py",
    "tests/test_passing_structure.py", "tests/passing_structure_browser.cjs",
    "docs/preregistration/2026-10-21-passing-structure-v1.md",
    "docs/reports/2026-10-21-passing-structure.md",
)


def stage(previous: Path, destination: Path) -> dict:
    """Preserve old public artifacts, checking new hashes and excluding private stores."""
    if sha(previous / "release-manifest.json") != BASE_SHA:
        raise ValueError("Unverified publication base")
    old = json.loads((previous / "release-manifest.json").read_text())
    destination.mkdir(parents=True, exist_ok=False)
    app = destination / "football-analytics"

    def copy(source: Path, name: str, expected: str | None = None) -> None:
        """Copy only allowlisted regular public files with matching expected content."""
        if not allowed(name) or name.startswith("data/downloads/") or source.is_symlink():
            raise ValueError("Unsafe release path: " + name)
        if expected is not None and sha(source) != expected:
            raise ValueError("Changed source: " + name)
        target = app / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)

    for name, digest in old["files"].items():
        copy(previous / "football-analytics" / name, name, digest)
    for name in CHANGES:
        copy(ROOT / name, name)
    prefix = "outputs/structure_diagnostics/" + RUN
    manifest = json.loads((ROOT / prefix / "manifest.json").read_text())
    if manifest["status"] != "completed" or manifest["raw_inputs_published"] or manifest["private_reviews_published"]:
        raise ValueError("Unapproved batch")
    frozen = json.loads((ROOT / prefix / "freeze.json").read_text())
    for name, digest in frozen["code_and_protocol"].items():
        if sha(ROOT / name) != digest:
            raise ValueError("Frozen calculation changed: " + name)
    copy(ROOT / prefix / "manifest.json", prefix + "/manifest.json")
    for name, digest in manifest["files"].items():
        copy(ROOT / prefix / name, prefix + "/" + name, digest)
    shutil.copy2(previous / ".vercelignore", destination / ".vercelignore")
    (destination / ".vercel").mkdir()
    shutil.copy2(previous / ".vercel/project.json", destination / ".vercel/project.json")
    files = {str(p.relative_to(app)): sha(p) for p in sorted(app.rglob("*")) if p.is_file()}
    preserved = {n: h for n, h in old["files"].items() if n.startswith(("outputs/", "data/", "public/"))}
    if not all(files[n] == h for n, h in preserved.items()):
        raise ValueError("Previous public artifact changed")
    result = {"release_id": RUN, "base_release": old["release_id"], "base_manifest_sha256": BASE_SHA,
              "files": files, "changed_whitelist": list(CHANGES), "new_data_batches": [RUN],
              "unchanged_old_artifacts": len(preserved), "personal_records": "excluded",
              "raw_downloads": "excluded", "deployment_configuration": "unchanged_from_verified_base"}
    (destination / "release-manifest.json").write_text(json.dumps(result, indent=2) + "\n")
    return {k: v for k, v in result.items() if k not in {"files", "changed_whitelist"}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    print(json.dumps(stage(args.previous, args.destination)))
