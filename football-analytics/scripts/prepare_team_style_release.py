"""Stage a verified public release plus an explicit read-only season increment."""
from __future__ import annotations
import argparse
import json
import gzip
import hashlib
from pathlib import Path
import shutil

from prepare_decision_game_release import allowed
from prepare_player_view_release import sha

ROOT = Path(__file__).resolve().parents[1]
RUNS = ("20261018-leverkusen-style-v1", "20261018-leverkusen-style-v1a")
CHANGES = (
    "analytics/football_analytics/team_style.py", "backend/app/api/team_style.py", "backend/app/main.py",
    "frontend/templates/team_style.html", "frontend/templates/home.html", "frontend/templates/marking_research.html",
    "frontend/static/js/team-style.js", "frontend/static/css/team-style.css", "vercel.json", ".vercelignore", "README.md",
    "docs/team-style-v1.md", "docs/reports/2026-10-18-team-style.md",
    "docs/preregistration/2026-10-18-leverkusen-style-v1.md", "docs/preregistration/2026-10-18-leverkusen-style-v1a-addendum.md",
    "scripts/build_team_style.py", "scripts/prepare_team_style_release.py",
    "tests/test_team_style.py", "tests/team_style_browser.cjs", "tests/verify_team_style_public.py",
)


def stage(previous: Path, destination: Path) -> dict:
    """Copy only previously verified files and hash-listed public derived data."""
    old = json.loads((previous/"release-manifest.json").read_text())
    destination.mkdir(parents=True, exist_ok=False)
    app = destination/"football-analytics"
    def copy(source: Path, name: str, expected: str | None = None) -> None:
        """Reject unreviewed paths and changed frozen artifacts before copying."""
        if not allowed(name) or source.is_symlink() or (expected and sha(source) != expected):
            raise ValueError(f"Unsafe or changed artifact: {name}")
        target = app/name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
    for name, expected in old["files"].items():
        copy(previous/"football-analytics"/name, name, expected)
    for name in CHANGES:
        copy(ROOT/name, name)
    for run in RUNS:
        prefix = f"outputs/team_style/{run}"
        manifest = json.loads((ROOT/prefix/"manifest.json").read_text())
        if manifest["status"] != "completed":
            raise ValueError("Unfinished analysis")
        copy(ROOT/prefix/"manifest.json", prefix+"/manifest.json")
        for name, expected in manifest["files"].items():
            copy(ROOT/prefix/name, prefix+"/"+name, expected)
    transport = {"run_id": RUNS[-1], "matches": {}}
    for path in sorted((ROOT/"outputs/team_style"/RUNS[-1]/"matches").glob("*.json.gz")):
        value = json.loads(gzip.decompress(path.read_bytes()))
        canonical = json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False).encode()
        transport["matches"][str(value["match"]["match_id"])] = hashlib.sha256(canonical).hexdigest()
    transport_path = app/"data/processed/team_style_transport.json"
    transport_path.parent.mkdir(parents=True, exist_ok=True)
    transport_path.write_text(json.dumps(transport, sort_keys=True)+"\n")
    export_dir = app/"data/processed/team_style_exports"/RUNS[-1]
    export_dir.mkdir(parents=True, exist_ok=True)
    for path in sorted((app/"outputs/team_style"/RUNS[-1]).glob("*.csv")):
        (export_dir/(path.name+".gz")).write_bytes(gzip.compress(path.read_bytes(), mtime=0))
    # Unanchored artifact rules also match Vercel's Git project-root context.
    root_rules = ROOT.parent/".vercelignore"
    (destination/".vercelignore").write_text(root_rules.read_text()+
        "\n**/outputs/team_style/20261018-leverkusen-style-v1/**\n"
        "**/outputs/team_style/*/matches/**\n"
        "**/outputs/team_style/*/*.csv\n")
    (destination/".vercel").mkdir()
    shutil.copy2(previous/".vercel/project.json", destination/".vercel/project.json")
    files = {str(p.relative_to(app)): sha(p) for p in sorted(app.rglob("*")) if p.is_file()}
    receipt = {"release_id": "20261018-leverkusen-style-public-v1a", "base_release": old["release_id"],
               "base_commit": "f767dbe321147a08e2f3fce640ba709b4f20cd0a", "files": files,
               "changed_whitelist": list(CHANGES), "new_data_batches": list(RUNS),
               "personal_records": "excluded", "raw_downloads": "excluded",
               "bytes": sum((app/name).stat().st_size for name in files)}
    (destination/"release-manifest.json").write_text(json.dumps(receipt, indent=2)+"\n")
    return {k:v for k,v in receipt.items() if k not in {"files", "changed_whitelist"}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous", type=Path); parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    print(json.dumps(stage(args.previous, args.destination)))
