"""Overlay the source audit on a verified release without copying local stores."""
from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path
import shutil

from prepare_decision_game_release import allowed
from prepare_research_i18n_release import sha

ROOT = Path(__file__).resolve().parents[1]
RUN = "20261020-recent-source-readiness-v1"
BASE_SHA = "1aa318b404e8ee7b31b2e76c13f331a0327727e0ed3ec4b65add5d20fab6601a"
CHANGES = (
    "analytics/football_analytics/source_readiness.py", "backend/app/api/team_style.py",
    "frontend/templates/team_style.html", "frontend/static/js/source-readiness.js",
    "frontend/static/css/source-readiness.css", "scripts/audit_recent_sources.py",
    "scripts/build_source_readiness.py", "scripts/prepare_source_readiness_release.py",
    "tests/test_source_readiness.py", "tests/source_readiness_browser.cjs",
    "docs/preregistration/2026-10-20-recent-source-admission.md",
    "docs/reports/2026-10-20-recent-source-readiness.md",
)


def stage(previous: Path, destination: Path) -> dict:
    """Keep prior artifacts byte-identical and publish only small derived audits."""
    if sha(previous/"release-manifest.json") != BASE_SHA:
        raise ValueError("Unverified publication base")
    old = json.loads((previous/"release-manifest.json").read_text())
    destination.mkdir(parents=True, exist_ok=False)
    app = destination/"football-analytics"
    def copy(source: Path, name: str, expected: str | None = None) -> None:
        """Reject raw downloads, secrets, private opinions and changed base files."""
        if not allowed(name) or name.startswith("data/downloads/") or source.is_symlink():
            raise ValueError("Unsafe release path: "+name)
        if expected and sha(source) != expected:
            raise ValueError("Changed source: "+name)
        target=app/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,target)
    for name,digest in old["files"].items():
        copy(previous/"football-analytics"/name,name,digest)
    for name in CHANGES:
        copy(ROOT/name,name)
    prefix="outputs/team_style/"+RUN
    manifest=json.loads((ROOT/prefix/"manifest.json").read_text())
    if manifest["status"] != "completed" or manifest["raw_data_publication"]:
        raise ValueError("Unapproved derived audit")
    copy(ROOT/prefix/"manifest.json",prefix+"/manifest.json")
    for name,digest in manifest["files"].items():
        copy(ROOT/prefix/name,prefix+"/"+name,digest)
    packed=app/"data/processed/team_style_exports"/RUN
    packed.mkdir(parents=True)
    for path in (app/prefix).glob("*.csv"):
        (packed/(path.name+".gz")).write_bytes(gzip.compress(path.read_bytes(),mtime=0))
    shutil.copy2(previous/".vercelignore",destination/".vercelignore")
    (destination/".vercel").mkdir();shutil.copy2(previous/".vercel/project.json",destination/".vercel/project.json")
    files={str(p.relative_to(app)):sha(p) for p in sorted(app.rglob("*")) if p.is_file()}
    frozen={n:h for n,h in old["files"].items() if n.startswith(("outputs/","data/","public/"))}
    assert all(files[n] == h for n,h in frozen.items())
    result={"release_id":RUN,"base_release":old["release_id"],"base_manifest_sha256":BASE_SHA,
            "files":files,"changed_whitelist":list(CHANGES),"new_data_batches":[RUN],
            "unchanged_old_artifacts":len(frozen),"personal_records":"excluded","raw_downloads":"excluded",
            "deployment_configuration":"unchanged_from_verified_base"}
    (destination/"release-manifest.json").write_text(json.dumps(result,indent=2)+"\n")
    return {k:v for k,v in result.items() if k not in {"files","changed_whitelist"}}


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous",type=Path);parser.add_argument("destination",type=Path)
    args=parser.parse_args();print(json.dumps(stage(args.previous,args.destination)))
