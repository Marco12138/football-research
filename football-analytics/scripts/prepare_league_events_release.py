"""Publish only derived league insights over a verified prior public release."""
from __future__ import annotations
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import shutil
from prepare_decision_game_release import allowed

ROOT = Path(__file__).resolve().parents[1]
RUN = "20261018-impect-league-v1"
CHANGES = (
    "analytics/football_analytics/league_events.py", "backend/app/api/team_style.py",
    "frontend/templates/team_style.html", "frontend/static/js/league-events.js",
    "frontend/static/js/team-context.js", "frontend/static/img/impect-logo.svg", "README.md",
    "docs/preregistration/2026-10-18-impect-league.md", "docs/impect-league-and-evidence-bridge.md",
    "docs/reports/2026-10-18-impect-league.md", "scripts/build_league_events.py", "scripts/download_impect_open.py",
    "scripts/prepare_league_events_release.py", "tests/test_league_events.py", "tests/league_events_browser.cjs",
    "tests/verify_league_events_public.py",
)


def sha(path: Path) -> str:
    """Hash exact publication bytes."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stage(previous: Path, destination: Path) -> dict:
    """Reject raw/private additions and preserve every verified existing public asset."""
    old = json.loads((previous/"release-manifest.json").read_text())
    destination.mkdir(parents=True, exist_ok=False)
    app = destination/"football-analytics"
    def copy(source: Path, name: str, expected: str | None = None) -> None:
        """Copy explicit approved artifacts, never traverse the working tree wholesale."""
        if not allowed(name) or name.startswith("data/downloads/") or source.is_symlink() or (expected and sha(source) != expected):
            raise ValueError("Unsafe or changed artifact: " + name)
        target = app/name; target.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(source, target)
    for name, expected in old["files"].items():
        copy(previous/"football-analytics"/name, name, expected)
    for name in CHANGES:
        copy(ROOT/name, name)
    prefix = f"outputs/team_style/{RUN}"
    manifest = json.loads((ROOT/prefix/"manifest.json").read_text())
    if manifest["status"] != "completed" or manifest["raw_data_publication"]:
        raise ValueError("Unapproved data release")
    copy(ROOT/prefix/"manifest.json", prefix+"/manifest.json")
    for name, expected in manifest["files"].items():
        copy(ROOT/prefix/name, prefix+"/"+name, expected)
    packed = app/"data/processed/team_style_exports"/RUN; packed.mkdir(parents=True)
    for path in (app/prefix).glob("*.csv"):
        (packed/(path.name+".gz")).write_bytes(gzip.compress(path.read_bytes(), mtime=0))
    shutil.copy2(previous/".vercelignore", destination/".vercelignore")
    (destination/".vercel").mkdir(); shutil.copy2(previous/".vercel/project.json", destination/".vercel/project.json")
    files = {str(p.relative_to(app)): sha(p) for p in sorted(app.rglob("*")) if p.is_file()}
    receipt = {"release_id": "20261018-impect-derived-public-v1", "base_release": old["release_id"],
        "base_manifest_sha256": sha(previous/"release-manifest.json"), "reference_git_commit": "8f93da8",
        "protocol_commit": "8745700", "files": files, "changed_whitelist": list(CHANGES),
        "new_data_batches": [RUN], "personal_records": "excluded", "raw_downloads": "excluded",
        "bytes": sum((app/name).stat().st_size for name in files)}
    (destination/"release-manifest.json").write_text(json.dumps(receipt, indent=2)+"\n")
    return {k:v for k,v in receipt.items() if k not in {"files", "changed_whitelist"}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous", type=Path); parser.add_argument("destination", type=Path)
    args = parser.parse_args(); print(json.dumps(stage(args.previous, args.destination)))
