"""Stage source-bound PDFs without changing frozen reports or personal records."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil

from prepare_decision_game_release import allowed
from prepare_research_i18n_release import sha

ROOT = Path(__file__).resolve().parents[1]
CHANGES = (
    "vercel.json",
    "backend/app/api/report_translations.py",
    "frontend/static/js/report-downloads.js", "frontend/static/css/report-downloads.css",
    "frontend/static/research-reports/pdf-manifest.json",
    "scripts/build_report_pdfs.py", "scripts/render_report_pdfs.cjs",
    "scripts/audit_report_pdfs.py", "scripts/report_pdf.css", "scripts/prepare_report_pdf_release.py",
    "tests/test_report_pdfs.py", "tests/report_pdfs_browser.cjs", "tests/report_downloads_browser.cjs",
    "docs/reports/2026-10-19-report-pdfs.md", "README.md",
)


def stage(previous: Path, destination: Path) -> dict:
    """Copy the approved release, overlay a whitelist, and verify immutable inputs."""
    old = json.loads((previous / "release-manifest.json").read_text())
    pdfs = json.loads((ROOT / "frontend/static/research-reports/pdf-manifest.json").read_text())
    if pdfs["failures"] or len(pdfs["editions"]) != 38:
        raise ValueError("Incomplete PDF audit")
    changes = list(CHANGES)
    for entry in pdfs["editions"]:
        if old["files"].get(entry["source"]) != entry["markdown_sha256"]:
            raise ValueError("PDF is not bound to the approved report: " + entry["filename"])
        for figure in entry["figures"]:
            if old["files"].get(figure["source"]) != figure["sha256"]:
                raise ValueError("Changed figure")
        name = entry["pdf"]
        if name != f"public/report-pdfs/{entry['pdf_sha256']}/{entry['filename']}.pdf":
            raise ValueError("Invalid static PDF path")
        if sha(ROOT / name) != entry["pdf_sha256"]:
            raise ValueError("Changed PDF")
        changes.append(name)
    destination.mkdir(parents=True, exist_ok=False)
    app = destination / "football-analytics"

    def copy(source: Path, name: str, expected: str | None = None) -> None:
        """Reject private files, unexpected bytes, and symlinks."""
        if not allowed(name) or name.startswith("data/downloads/") or source.is_symlink():
            raise ValueError("Unsafe release path: " + name)
        if expected is not None and sha(source) != expected:
            raise ValueError("Changed release input: " + name)
        target = app / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)

    for name, expected in old["files"].items():
        copy(previous / "football-analytics" / name, name, expected)
    for name in changes:
        if name.startswith(("analytics/", "outputs/", "data/")):
            raise ValueError("Frozen research cannot be overwritten")
        copy(ROOT / name, name)
    shutil.copy2(previous / ".vercelignore", destination / ".vercelignore")
    (destination / ".vercel").mkdir()
    shutil.copy2(previous / ".vercel/project.json", destination / ".vercel/project.json")
    files = {str(p.relative_to(app)): sha(p) for p in sorted(app.rglob("*")) if p.is_file()}
    frozen = {n: h for n, h in old["files"].items()
              if n.startswith(("analytics/", "outputs/", "data/", "frontend/static/research-reports/"))}
    assert all(files.get(n) == h for n, h in frozen.items())
    receipt = {"release_id": "20261019-report-pdfs-v2", "base_release": old["release_id"],
               "base_manifest_sha256": sha(previous / "release-manifest.json"), "files": files,
               "changed_whitelist": changes, "unchanged_research_files": len(frozen),
               "pdf_editions": len(pdfs["editions"]), "personal_records": "excluded", "new_data_batches": []}
    (destination / "release-manifest.json").write_text(json.dumps(receipt, indent=2) + "\n")
    return {k: v for k, v in receipt.items() if k not in {"files", "changed_whitelist"}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    print(json.dumps(stage(args.previous, args.destination)))
