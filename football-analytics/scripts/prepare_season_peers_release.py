"""Whitelist a derived peer batch over the verified PDF-enabled release."""
from __future__ import annotations
import argparse
import gzip
import json
from pathlib import Path
import shutil

from prepare_decision_game_release import allowed
from prepare_research_i18n_release import sha

ROOT = Path(__file__).resolve().parents[1]
RUN = "20261019-season-peer-support-v1"
CHANGES = (
    "analytics/football_analytics/season_peers.py", "backend/app/api/team_style.py",
    "frontend/templates/team_style.html", "frontend/static/js/team-formulas.js",
    "frontend/static/js/season-peers.js", "frontend/static/js/league-events.js",
    "frontend/static/js/team-style.js", "frontend/static/js/team-context.js",
    "frontend/static/css/team-style.css", "frontend/static/i18n/content.json",
    "scripts/build_season_peers.py", "scripts/prepare_season_peers_release.py",
    "tests/test_season_peers.py", "tests/season_peers_browser.cjs",
    "docs/preregistration/2026-10-19-season-peer-support.md",
    "docs/reports/2026-10-19-season-peer-support.md",
)


def stage(previous: Path, destination: Path) -> dict:
    """Keep old frozen evidence byte-identical and reject private/raw additions."""
    old = json.loads((previous/"release-manifest.json").read_text())
    destination.mkdir(parents=True, exist_ok=False)
    app = destination/"football-analytics"
    def copy(source: Path, name: str, expected: str | None = None) -> None:
        """Copy exact approved bytes without traversing local databases."""
        if not allowed(name) or name.startswith("data/downloads/") or source.is_symlink():
            raise ValueError("Unsafe release path: "+name)
        if expected and sha(source) != expected:
            raise ValueError("Hash mismatch: "+name)
        target = app/name;target.parent.mkdir(parents=True, exist_ok=True);shutil.copy2(source, target)
    for name, digest in old["files"].items():
        copy(previous/"football-analytics"/name, name, digest)
    for name in CHANGES:
        copy(ROOT/name, name)
    prefix = "outputs/team_style/"+RUN
    manifest = json.loads((ROOT/prefix/"manifest.json").read_text())
    if manifest["status"] != "completed" or manifest["raw_data_publication"]:
        raise ValueError("Unapproved run")
    copy(ROOT/prefix/"manifest.json", prefix+"/manifest.json")
    for name, digest in manifest["files"].items():
        copy(ROOT/prefix/name, prefix+"/"+name, digest)
    packed = app/"data/processed/team_style_exports"/RUN;packed.mkdir(parents=True)
    for path in (app/prefix).glob("*.csv"):
        (packed/(path.name+".gz")).write_bytes(gzip.compress(path.read_bytes(), mtime=0))
    # These immutable browser modules never need Python execution or API routing.
    static_vendor = []
    for path in (app/"frontend/static/vendor").rglob("*"):
        if path.is_file():
            name = "public/static/vendor/"+str(path.relative_to(app/"frontend/static/vendor"))
            copy(path, name, sha(path));static_vendor.append(name)
    config_path = app/"vercel.json"
    config = json.loads(config_path.read_text())
    exclusions = config["functions"]["api/index.py"]["excludeFiles"]
    exclusions = exclusions.replace("public/**,docs/**,tests/**,scripts/**,var/**",
                                    "public/**,var/**,frontend/static/vendor/**")
    if len(exclusions) > 256:
        raise ValueError("Vercel exclusion limit")
    config["functions"]["api/index.py"]["excludeFiles"] = exclusions
    config["rewrites"] = [{"source": "/((?!report-pdfs/|static/vendor/).*)", "destination": "/api/index.py"}]
    config["headers"].append({"source": "/static/vendor/(.*)", "headers": [
        {"key": "Cache-Control", "value": "public, max-age=31536000, immutable"}]})
    config_path.write_text(json.dumps(config, indent=2)+"\n")
    shutil.copy2(previous/".vercelignore", destination/".vercelignore")
    # The website consumes public_summary.json, not offline coefficient rows.
    # Preserve this frozen CSV in Git and the release tree; omit it only from upload.
    ignore_path = destination/".vercelignore"
    ignore_path.write_text(ignore_path.read_text()+"\n/football-analytics/outputs/strong_kinematic_null/fold_parameters.csv\n")
    (destination/".vercel").mkdir();shutil.copy2(previous/".vercel/project.json", destination/".vercel/project.json")
    files = {str(p.relative_to(app)):sha(p) for p in sorted(app.rglob("*")) if p.is_file()}
    frozen = {n:h for n,h in old["files"].items() if n.startswith(("outputs/", "data/", "public/report-pdfs/"))}
    assert all(files[n] == h for n,h in frozen.items())
    receipt = {"release_id": RUN, "base_release": old["release_id"], "base_manifest_sha256": sha(previous/"release-manifest.json"),
        "files": files, "changed_whitelist": list(CHANGES), "new_data_batches": [RUN],
        "unchanged_old_artifacts": len(frozen), "personal_records": "excluded", "raw_downloads": "excluded",
        "deployment_overrides": ["vercel.json", *static_vendor], "vendor_bytes_unchanged": True,
        "deployment_root_overrides": [".vercelignore"],
        "offline_only_upload_exclusions": ["outputs/strong_kinematic_null/fold_parameters.csv"]}
    (destination/"release-manifest.json").write_text(json.dumps(receipt, indent=2)+"\n")
    return {k:v for k,v in receipt.items() if k not in {"files", "changed_whitelist"}}


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous",type=Path);parser.add_argument("destination",type=Path)
    args=parser.parse_args();print(json.dumps(stage(args.previous,args.destination)))
