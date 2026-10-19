"""Stage additive report editions over the exact approved public release."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil

from prepare_decision_game_release import allowed
from prepare_research_i18n_release import sha

ROOT = Path(__file__).resolve().parents[1]
CHANGES = (
    "backend/app/api/report_translations.py", "backend/app/main.py", "vercel.json", ".vercelignore",
    "frontend/templates/base.html", "frontend/templates/strong_null_research.html",
    "frontend/static/js/report-downloads.js", "frontend/static/css/report-downloads.css",
    "frontend/static/i18n/research.json", "frontend/static/research-reports/manifest.json",
    "tests/test_report_translations.py", "tests/report_downloads_browser.cjs",
    "scripts/build_report_translations.py", "scripts/prepare_report_translation_release.py",
    "docs/translations/reports/registry.json", "docs/translations/reports/table-terms.json",
    "docs/reports/2026-10-19-report-translations.md", "README.md",
)


def stage(previous: Path, destination: Path) -> dict:
    """Copy a strict whitelist, verifying all old scientific artifacts unchanged."""
    old = json.loads((previous / "release-manifest.json").read_text())
    translations = json.loads((ROOT / "frontend/static/research-reports/manifest.json").read_text())
    changes = list(CHANGES)
    for item in translations["reports"]:
        if item["source"] not in old["files"] or old["files"][item["source"]] != item["source_sha256"]:
            raise ValueError("Translation does not match an approved original: " + item["id"])
        changes.extend(["frontend/static/research-reports/" + item["english"],
                        "docs/translations/reports/" + item["id"] + ".md"])
    destination.mkdir(parents=True, exist_ok=False)
    app = destination / "football-analytics"

    def copy(source: Path, name: str, expected: str | None = None) -> None:
        """Reject private stores and source changes outside the reviewed release."""
        if not allowed(name) or name.startswith("data/downloads/") or source.is_symlink():
            raise ValueError("Unsafe release path: " + name)
        if expected is not None and sha(source) != expected:
            raise ValueError("Changed source: " + name)
        target = app / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)

    for name, expected in old["files"].items():
        copy(previous / "football-analytics" / name, name, expected)
    for name in changes:
        if name.startswith(("analytics/", "outputs/", "data/")):
            raise ValueError("Frozen research cannot be overwritten")
        copy(ROOT / name, name)
    root_ignore = (previous / ".vercelignore").read_text()
    root_ignore += "\n" + historical_report_exception("football-analytics/")
    (destination / ".vercelignore").write_text(root_ignore)
    (destination / ".vercel").mkdir()
    shutil.copy2(previous / ".vercel/project.json", destination / ".vercel/project.json")
    files = {str(p.relative_to(app)): sha(p) for p in sorted(app.rglob("*")) if p.is_file()}
    frozen = {n: h for n, h in old["files"].items() if n.startswith(("analytics/", "outputs/", "data/"))}
    assert all(files.get(n) == h for n, h in frozen.items())
    receipt = {"release_id": "20261019-report-translations-v1", "base_release": old["release_id"],
               "base_manifest_sha256": sha(previous / "release-manifest.json"), "files": files,
               "changed_whitelist": changes, "unchanged_scientific_files": len(frozen),
               "translated_reports": len(translations["reports"]), "personal_records": "excluded", "new_data_batches": []}
    (destination / "release-manifest.json").write_text(json.dumps(receipt, indent=2) + "\n")
    return {k: v for k, v in receipt.items() if k not in {"files", "changed_whitelist"}}


def historical_report_exception(prefix: str = "") -> str:
    """Publish the historical report only, keeping its data directory excluded."""
    directory = prefix + "outputs/team_style/20261018-leverkusen-style-v1"
    return f"!/{directory}/\n/{directory}/*\n!/{directory}/report.md\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    print(json.dumps(stage(args.previous, args.destination)))
