"""Whitelist the paired evidence bridge over the previously verified public release."""
from __future__ import annotations
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import shutil
from prepare_decision_game_release import allowed

ROOT = Path(__file__).resolve().parents[1]
RUN = "20261018-event-geometry-v1a"
CHANGES = (
    "analytics/football_analytics/event_geometry.py", "analytics/football_analytics/event_geometry_fit.py",
    "backend/app/api/event_geometry.py", "backend/app/api/team_style.py", "frontend/templates/team_style.html",
    "frontend/static/js/event-geometry.js", "frontend/static/css/event-geometry.css", "pyproject.toml",
    "docs/preregistration/2026-10-18-event-geometry-v1.md", "docs/preregistration/2026-10-18-event-geometry-v1a-audit.md",
    "docs/event-geometry-bridge.md", "scripts/download_event_geometry.py", "scripts/build_event_geometry.py",
    "scripts/prepare_event_geometry_release.py", "tests/test_event_geometry.py", "tests/test_event_geometry_api.py",
    "tests/event_geometry_browser.cjs",
)
PUBLIC = {"summary.json", "manifest.json", "report.md", "protocol.md", "amendment.md", "inventory.csv",
          "alignment.csv", "evaluation.csv", "calibration.csv", "case_manifest.csv", "eligibility.json",
          "sample_freeze.json", "failures.json"}


def sha(path: Path) -> str:
    """Hash exact publication bytes."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stage(previous: Path, destination: Path) -> dict:
    """Preserve prior assets and exclude raw uploads, training rows and personal opinions."""
    old = json.loads((previous/"release-manifest.json").read_text())
    destination.mkdir(parents=True, exist_ok=False)
    app = destination/"football-analytics"
    def copy(source: Path, name: str, expected: str | None = None) -> None:
        """Copy reviewed explicit paths only, without following symlinks."""
        if not allowed(name) or name.startswith("data/downloads/") or source.is_symlink() or (expected and sha(source) != expected):
            raise ValueError("Unsafe or changed artifact: "+name)
        target=app/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,target)
    for name,expected in old["files"].items():
        copy(previous/"football-analytics"/name,name,expected)
    for name in CHANGES:
        copy(ROOT/name,name)
    prefix=f"outputs/event_geometry/{RUN}"
    manifest=json.loads((ROOT/prefix/"manifest.json").read_text())
    if manifest["status"]!="completed" or manifest["private_records"] or manifest["raw_data_published"]:
        raise ValueError("Unapproved evidence release")
    copy(ROOT/prefix/"manifest.json",prefix+"/manifest.json")
    for name,expected in manifest["files"].items():
        if name in PUBLIC or name.startswith("cases/"):
            copy(ROOT/prefix/name,prefix+"/"+name,expected)
    packed=app/"data/processed/event_geometry_exports"/RUN;packed.mkdir(parents=True)
    for path in (app/prefix).glob("*.csv"):
        (packed/(path.name+".gz")).write_bytes(gzip.compress(path.read_bytes(),mtime=0))
    shutil.copy2(previous/".vercelignore",destination/".vercelignore")
    (destination/".vercel").mkdir();shutil.copy2(previous/".vercel/project.json",destination/".vercel/project.json")
    files={str(p.relative_to(app)):sha(p) for p in sorted(app.rglob("*")) if p.is_file()}
    receipt={"release_id":"20261018-event-geometry-public-v1a","base_release":old["release_id"],
             "base_manifest_sha256":sha(previous/"release-manifest.json"),"files":files,"changed_whitelist":list(CHANGES),
             "new_data_batches":[RUN],"personal_records":"excluded","raw_downloads":"excluded",
             "training_rows":"excluded","bytes":sum((app/n).stat().st_size for n in files)}
    (destination/"release-manifest.json").write_text(json.dumps(receipt,indent=2)+"\n")
    return {k:v for k,v in receipt.items() if k not in {"files","changed_whitelist"}}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("previous",type=Path);parser.add_argument("destination",type=Path)
    args=parser.parse_args();print(json.dumps(stage(args.previous,args.destination)))
