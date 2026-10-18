"""Publish a reviewed diagnostic delta over the last verified release."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import shutil
from prepare_decision_game_release import allowed

ROOT = Path(__file__).resolve().parents[1]
RUN = "20261019-rare-action-v1"
CHANGES = (
    "analytics/football_analytics/rare_action.py", "analytics/football_analytics/team_style.py",
    "analytics/football_analytics/event_geometry.py", "backend/app/api/rare_action.py",
    "backend/app/main.py", "backend/app/i18n.py", "frontend/templates/base.html",
    "frontend/templates/rare_action.html", "frontend/static/css/navigation.css",
    "frontend/static/css/event-geometry.css", "frontend/static/js/navigation.js",
    "frontend/static/js/content-i18n.js", "frontend/static/js/rare-action.js",
    "frontend/static/js/event-geometry.js", "frontend/static/i18n/content.json",
    "scripts/build_rare_action.py", "scripts/prepare_rare_action_release.py",
    "tests/test_rare_action.py", "tests/test_rare_action_api.py", "tests/rare_action_browser.cjs",
    "docs/preregistration/2026-10-19-rare-action-audit.md",
    "docs/reports/2026-10-19-rare-action-and-navigation.md", "README.md",
)
PUBLIC = {"summary.json", "manifest.json", "protocol.md", "external_inventory.csv",
          "label_audit.csv", "decision_diagnostics.csv", "training_diagnostics.csv",
          "external_evaluation.csv", "external_alignment.csv", "case_manifest.csv"}


def sha(path: Path) -> str:
    """Hash exact bytes for release integrity."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stage(previous: Path, destination: Path) -> dict:
    """Copy only prior approved paths and this release's explicit additions."""
    old = json.loads((previous/"release-manifest.json").read_text())
    destination.mkdir(parents=True, exist_ok=False)
    app = destination/"football-analytics"

    def copy(source: Path, name: str, expected: str | None = None) -> None:
        """Reject symlinks, private paths and stale immutable inputs."""
        if not allowed(name) or name.startswith("data/downloads/") or source.is_symlink():
            raise ValueError("Unsafe artifact: "+name)
        if expected is not None and sha(source) != expected:
            raise ValueError("Artifact hash changed: "+name)
        target = app/name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)

    for name, expected in old["files"].items():
        copy(previous/"football-analytics"/name, name, expected)
    for name in CHANGES:
        copy(ROOT/name, name)
    prefix = f"outputs/rare_action/{RUN}"
    manifest = json.loads((ROOT/prefix/"manifest.json").read_text())
    if manifest["status"] != "completed" or manifest["private_records"] or manifest["default_model_changed"]:
        raise ValueError("Research publication not approved")
    copy(ROOT/prefix/"manifest.json", prefix+"/manifest.json")
    for name, expected in manifest["files"].items():
        if name in PUBLIC or name.startswith("cases/"):
            copy(ROOT/prefix/name, prefix+"/"+name, expected)
    shutil.copy2(previous/".vercelignore", destination/".vercelignore")
    (destination/".vercel").mkdir()
    shutil.copy2(previous/".vercel/project.json", destination/".vercel/project.json")
    files = {str(p.relative_to(app)): sha(p) for p in sorted(app.rglob("*")) if p.is_file()}
    receipt = {"release_id": "20261019-rare-action-public-v1", "base_release": old["release_id"],
        "base_manifest_sha256": sha(previous/"release-manifest.json"), "files": files,
        "changed_whitelist": list(CHANGES), "new_data_batches": [RUN], "personal_records": "excluded",
        "raw_downloads": "excluded", "training_rows": "excluded", "model_coefficients": "excluded",
        "bytes": sum((app/n).stat().st_size for n in files)}
    (destination/"release-manifest.json").write_text(json.dumps(receipt, indent=2)+"\n")
    return {k: v for k, v in receipt.items() if k not in {"files", "changed_whitelist"}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    print(json.dumps(stage(args.previous, args.destination)))
