"""Stage only reviewed concept pages and derived lane evidence on the verified public base."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import shutil
from prepare_decision_game_release import allowed
from prepare_research_i18n_release import sha

ROOT = Path(__file__).resolve().parents[1]
RUN = "20261021-lane-evidence-v1"
BASE_SHA = "4524046d5a204a2c0bb72482c112aeccd7ee943447c5023eaec0b250fdc1210b"
CHANGES = (
    "analytics/football_analytics/lane_evidence.py", "backend/app/api/lane_evidence.py", "backend/app/main.py",
    "backend/app/model_guide.py", "frontend/templates/model_guide.html", "frontend/static/css/model-guide.css",
    "frontend/templates/base.html", "frontend/templates/passing_network.html", "frontend/templates/lane_evidence_panel.html",
    "frontend/templates/pressing_lab.html", "frontend/static/js/pressing-lab.js", "frontend/static/js/lane-evidence.js",
    "frontend/static/css/lane-evidence.css", "frontend/templates/strong_null_research.html",
    "frontend/static/js/model-navigation.js",
    "frontend/templates/target_dynamics.html", "frontend/templates/target_diagnostics.html",
    "frontend/templates/temporal_response.html", "frontend/templates/residual_diagnostics.html",
    "frontend/templates/research_diagnostics.html", "frontend/templates/clock_audit.html",
    "scripts/build_lane_evidence.py", "scripts/prepare_lane_evidence_release.py",
    "tests/test_lane_evidence.py", "tests/test_model_guide.py", "tests/test_rare_action.py", "tests/lane_evidence_browser.cjs",
    "tests/lane_review_browser.cjs",
    "tests/verify_lane_evidence_public.py",
    "docs/preregistration/2026-10-21-lane-evidence-v1.md", "docs/model-guide-audit-2026-10-21.md",
    "docs/reports/2026-10-21-lane-evidence.md",
)


def stage(previous: Path, destination: Path) -> dict:
    """Copy a content-verified allowlist; preserve frozen data and exclude all personal stores."""
    if sha(previous/"release-manifest.json") != BASE_SHA:
        raise ValueError("Unverified base manifest")
    old = json.loads((previous/"release-manifest.json").read_text())
    destination.mkdir(parents=True, exist_ok=False); app = destination/"football-analytics"
    def copy(source: Path, name: str, expected: str | None = None) -> None:
        """Only regular safe public files may enter this release."""
        if not allowed(name) or name.startswith("data/downloads/") or source.is_symlink():
            raise ValueError("Unsafe release path: "+name)
        if expected and sha(source) != expected:
            raise ValueError("Source changed: "+name)
        target = app/name; target.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(source,target)
    for name,digest in old["files"].items(): copy(previous/"football-analytics"/name,name,digest)
    for name in CHANGES: copy(ROOT/name,name)
    prefix = "outputs/structure_diagnostics/"+RUN; folder = ROOT/prefix
    manifest = json.loads((folder/"manifest.json").read_text())
    if manifest["status"] != "completed" or manifest["private_reviews_published"] or manifest["raw_inputs_published"]:
        raise ValueError("Unapproved batch")
    freeze = json.loads((folder/"freeze.json").read_text())
    for name,digest in freeze["code_and_protocol"].items():
        if sha(ROOT/name) != digest: raise ValueError("Frozen code changed: "+name)
    for name,digest in manifest["files"].items(): copy(folder/name,prefix+"/"+name,digest)
    copy(folder/"manifest.json",prefix+"/manifest.json")
    shutil.copy2(previous/".vercelignore",destination/".vercelignore")
    (destination/".vercel").mkdir(); shutil.copy2(previous/".vercel/project.json",destination/".vercel/project.json")
    files = {str(p.relative_to(app)):sha(p) for p in sorted(app.rglob("*")) if p.is_file()}
    preserved = {n:h for n,h in old["files"].items() if n.startswith(("outputs/","data/","public/"))}
    if any(files[n] != h for n,h in preserved.items()): raise ValueError("Old public artifact changed")
    result = {"release_id":RUN,"base_release":old["release_id"],"base_manifest_sha256":BASE_SHA,
              "files":files,"changed_whitelist":list(CHANGES),"new_data_batches":[RUN],
              "unchanged_old_artifacts":len(preserved),"personal_records":"excluded","raw_downloads":"excluded"}
    (destination/"release-manifest.json").write_text(json.dumps(result,indent=2)+"\n")
    return {k:v for k,v in result.items() if k not in {"files","changed_whitelist"}}


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument("previous",type=Path); parser.add_argument("destination",type=Path)
    args=parser.parse_args(); print(json.dumps(stage(args.previous,args.destination)))
