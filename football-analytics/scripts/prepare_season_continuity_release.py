"""Publish an allowlisted additive result layer on a verified production base."""
from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path
import shutil

from prepare_decision_game_release import allowed
from prepare_research_i18n_release import sha

ROOT = Path(__file__).resolve().parents[1]
RUN = "20261020-season-continuity-v1"
BASE_SHA = "f1a18e59a584c1519e496449c8e23fa4a11ae66aa45653d150bbdeedb76d4370"
CHANGES = (
    "analytics/football_analytics/season_continuity.py", "backend/app/api/team_style.py",
    "frontend/templates/team_style.html", "frontend/static/js/season-continuity.js",
    "frontend/static/css/season-continuity.css", "scripts/build_season_continuity.py",
    "scripts/prepare_season_continuity_release.py", "tests/test_season_continuity.py",
    "tests/season_continuity_browser.cjs", "docs/preregistration/2026-10-20-season-continuity-v1.md",
    "docs/reports/2026-10-20-season-continuity.md",
)


def stage(previous: Path, destination: Path) -> dict:
    """Preserve prior data byte-for-byte and exclude raw inputs/private stores."""
    if sha(previous/"release-manifest.json") != BASE_SHA:
        raise ValueError("Unverified publication base")
    old=json.loads((previous/"release-manifest.json").read_text())
    destination.mkdir(parents=True,exist_ok=False);app=destination/"football-analytics"
    def copy(source: Path, name: str, expected: str | None = None) -> None:
        """Copy only public reviewed paths with no symlink or raw-input escape."""
        if not allowed(name) or name.startswith("data/downloads/") or source.is_symlink():
            raise ValueError("Unsafe release path: "+name)
        if expected and sha(source)!=expected:raise ValueError("Changed source: "+name)
        target=app/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,target)
    for name,digest in old["files"].items():copy(previous/"football-analytics"/name,name,digest)
    for name in CHANGES:copy(ROOT/name,name)
    prefix="outputs/team_style/"+RUN
    manifest=json.loads((ROOT/prefix/"manifest.json").read_text())
    if manifest["status"]!="completed" or manifest["raw_data_publication"]:raise ValueError("Unapproved batch")
    copy(ROOT/prefix/"manifest.json",prefix+"/manifest.json")
    for name,digest in manifest["files"].items():copy(ROOT/prefix/name,prefix+"/"+name,digest)
    packed=app/"data/processed/team_style_exports"/RUN;packed.mkdir(parents=True)
    for path in (app/prefix).glob("*.csv"):(packed/(path.name+".gz")).write_bytes(gzip.compress(path.read_bytes(),mtime=0))
    shutil.copy2(previous/".vercelignore",destination/".vercelignore")
    (destination/".vercel").mkdir();shutil.copy2(previous/".vercel/project.json",destination/".vercel/project.json")
    files={str(p.relative_to(app)):sha(p) for p in sorted(app.rglob("*")) if p.is_file()}
    frozen={n:h for n,h in old["files"].items() if n.startswith(("outputs/","data/","public/"))}
    assert all(files[n]==h for n,h in frozen.items())
    result={"release_id":RUN,"base_release":old["release_id"],"base_manifest_sha256":BASE_SHA,
            "files":files,"changed_whitelist":list(CHANGES),"new_data_batches":[RUN],
            "unchanged_old_artifacts":len(frozen),"personal_records":"excluded","raw_downloads":"excluded",
            "deployment_configuration":"unchanged_from_verified_base"}
    (destination/"release-manifest.json").write_text(json.dumps(result,indent=2)+"\n")
    return {k:v for k,v in result.items() if k not in {"files","changed_whitelist"}}


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("previous",type=Path);parser.add_argument("destination",type=Path)
    args=parser.parse_args();print(json.dumps(stage(args.previous,args.destination)))
