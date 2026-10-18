"""Layer a small reviewed context increment over the verified public application."""
from __future__ import annotations
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import shutil
from prepare_decision_game_release import allowed

ROOT = Path(__file__).resolve().parents[1]
RUN = "20261018-leverkusen-context-v2"
CHANGES = (
    "analytics/football_analytics/team_context.py", "backend/app/api/team_style.py",
    "frontend/templates/team_style.html", "frontend/static/js/team-style.js", "frontend/static/js/team-context.js",
    "frontend/static/css/team-style.css", "README.md", "docs/team-context-v2.md",
    "docs/preregistration/2026-10-18-team-context-v2.md", "docs/reports/2026-10-18-team-context.md",
    "scripts/build_team_context.py", "scripts/prepare_team_context_release.py",
    "tests/test_team_context.py", "tests/team_context_browser.cjs", "tests/verify_team_context_public.py",
)


def sha(path: Path) -> str:
    """Hash exact bytes, including frozen CSV newlines."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stage(previous: Path, destination: Path) -> dict:
    """Reject symlinks, mutable runtime files and modified base publication files."""
    old = json.loads((previous/"release-manifest.json").read_text())
    destination.mkdir(parents=True, exist_ok=False)
    app = destination/"football-analytics"
    def copy(source: Path, name: str, expected: str | None = None) -> None:
        """Copy only an approved project path after optional frozen-hash checking."""
        if not allowed(name) or source.is_symlink() or (expected and sha(source) != expected):
            raise ValueError("Unsafe or changed artifact: "+name)
        target = app/name; target.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(source, target)
    for name, expected in old["files"].items():
        copy(previous/"football-analytics"/name, name, expected)
    for name in CHANGES:
        copy(ROOT/name, name)
    prefix = f"outputs/team_style/{RUN}"
    manifest = json.loads((ROOT/prefix/"manifest.json").read_text())
    if manifest["status"] != "completed":
        raise ValueError("Unfinished context batch")
    copy(ROOT/prefix/"manifest.json", prefix+"/manifest.json")
    for name, expected in manifest["files"].items():
        copy(ROOT/prefix/name, prefix+"/"+name, expected)
    packed = app/"data/processed/team_style_exports"/RUN; packed.mkdir(parents=True)
    for path in (app/prefix).glob("*.csv"):
        (packed/(path.name+".gz")).write_bytes(gzip.compress(path.read_bytes(), mtime=0))
    shutil.copy2(previous/".vercelignore", destination/".vercelignore")
    (destination/".vercel").mkdir(); shutil.copy2(previous/".vercel/project.json", destination/".vercel/project.json")
    files = {str(p.relative_to(app)): sha(p) for p in sorted(app.rglob("*")) if p.is_file()}
    receipt = {"release_id": "20261018-team-context-public-v2", "base_release": old["release_id"],
        "reference_git_commit": "ba0f78c", "base_manifest_sha256": sha(previous/"release-manifest.json"),
        "protocol_commit": "ebc2ef7", "files": files, "changed_whitelist": list(CHANGES),
        "new_data_batches": [RUN], "personal_records": "excluded", "raw_downloads": "excluded",
        "bytes": sum((app/name).stat().st_size for name in files)}
    (destination/"release-manifest.json").write_text(json.dumps(receipt, indent=2)+"\n")
    return {k:v for k,v in receipt.items() if k not in {"files", "changed_whitelist"}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous", type=Path); parser.add_argument("destination", type=Path)
    args = parser.parse_args(); print(json.dumps(stage(args.previous, args.destination)))
