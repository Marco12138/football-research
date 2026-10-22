"""Stage code and methods only; never publish the private coordinate audit."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil

from prepare_decision_game_release import allowed
from prepare_research_i18n_release import sha

ROOT = Path(__file__).resolve().parents[1]
BASE_SHA = "6d5c815ee2d0db6b90437d3245a9047b0486fdeb80b9a1872322a0bebdf29805"
CHANGES = (
    "analytics/football_analytics/coordinate_cadence.py",
    "analytics/football_analytics/pff_network.py", "analytics/football_analytics/pff_audit.py",
    "backend/app/api/pff_local.py", "backend/app/main.py", "backend/app/model_guide.py",
    "frontend/templates/base.html", "frontend/templates/pff_local.html", "frontend/templates/model_guide.html",
    "frontend/static/js/pff-local.js", "frontend/static/js/pff-pitch-layout.mjs",
    "frontend/static/css/pff-local.css",
    "frontend/static/docs/coordinate-quality.zh-CN.md", "frontend/static/docs/coordinate-quality.en.md",
    "scripts/audit_coordinate_cadence.py", "scripts/audit_pff_local_data.py", "scripts/audit_pff_duplicate_rows.py",
    "scripts/verify_coordinate_cadence_local.py", "scripts/prepare_coordinate_quality_release.py",
    "tests/test_coordinate_cadence.py", "tests/test_pff_network.py", "tests/test_pff_audit.py",
    "tests/test_model_guide.py", "tests/pff_pitch_layout.test.mjs",
    "tests/test_coordinate_quality_release.py",
    "docs/preregistration/2026-10-22-coordinate-cadence-v1.md",
    "docs/releases/2026-10-22-coordinate-quality.md", ".gitignore", ".vercelignore",
)


def public_path(name: str) -> bool:
    """Block private batches even when a previous manifest accidentally includes one."""
    return (allowed(name) and not name.startswith("data/downloads/")
            and "pff_local_audit" not in Path(name).parts)


def stage(previous: Path, destination: Path) -> dict:
    """Preserve verified public artifacts and copy an explicit data-free increment."""
    if sha(previous / "release-manifest.json") != BASE_SHA:
        raise ValueError("Unverified base manifest")
    old = json.loads((previous / "release-manifest.json").read_text())
    destination.mkdir(parents=True, exist_ok=False)
    app = destination / "football-analytics"

    def copy(source: Path, name: str, expected: str | None = None) -> None:
        """Reject private paths, symlinks and source drift before copying."""
        if not public_path(name) or source.is_symlink():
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
    exclusions = (previous / ".vercelignore").read_text()
    if "**/outputs/pff_local_audit/**" not in exclusions.splitlines():
        exclusions += "\n**/outputs/pff_local_audit/**\n"
    (destination / ".vercelignore").write_text(exclusions)
    (destination / ".vercel").mkdir()
    shutil.copy2(previous / ".vercel/project.json", destination / ".vercel/project.json")
    files = {str(p.relative_to(app)): sha(p) for p in sorted(app.rglob("*")) if p.is_file()}
    preserved = {n: h for n, h in old["files"].items() if n.startswith(("outputs/", "data/", "public/"))}
    if any(files[n] != h for n, h in preserved.items()):
        raise ValueError("Old public artifact changed")
    result = {"release_id": "20261022-coordinate-quality-code-only-v1",
              "base_release": old["release_id"], "base_manifest_sha256": BASE_SHA,
              "files": files, "changed_whitelist": list(CHANGES),
              "unchanged_old_artifacts": len(preserved), "new_data_batches": [],
              "pff_data": "excluded_pending_authorization", "personal_records": "excluded",
              "public_review_writes": False, "public_scope": "code_and_bilingual_methods_only"}
    (destination / "release-manifest.json").write_text(json.dumps(result, indent=2) + "\n")
    return {k: v for k, v in result.items() if k not in {"files", "changed_whitelist"}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    print(json.dumps(stage(args.previous, args.destination)))
