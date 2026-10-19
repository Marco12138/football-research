"""Read-only downloads of hash-bound translations and unchanged Chinese reports."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse, Response

router = APIRouter(prefix="/api/football/research/reports", tags=["research report translations"])


def catalog(root: Path) -> dict:
    """Read only the explicit publication registry, never enumerate private reports."""
    try:
        return json.loads((root / "frontend/static/research-reports/manifest.json").read_text())
    except (OSError, ValueError) as exc:
        raise HTTPException(503, "Report translations are unavailable.") from exc


def verified_bytes(path: Path, expected: str, root: Path) -> bytes:
    """Reject missing, changed, or escaping artifacts before using any cached response."""
    if not path.resolve().is_relative_to(root.resolve()) or path.is_symlink():
        raise HTTPException(404, "Unknown report.")
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise HTTPException(404, "Report unavailable.") from exc
    if hashlib.sha256(raw).hexdigest() != expected:
        raise HTTPException(409, "Report version mismatch; translation must be reviewed again.")
    return raw


def pdf_catalog(root: Path) -> dict:
    """Read the additive PDF registry without making Markdown depend on PDFs."""
    path = root / "frontend/static/research-reports/pdf-manifest.json"
    if not path.exists():
        return {"editions": []}
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError) as exc:
        raise HTTPException(503, "PDF catalog unavailable.") from exc


@router.get("")
def list_reports(request: Request) -> dict:
    """Expose report titles, version hashes, and language-specific downloads."""
    value = catalog(request.app.state.settings.project_root)
    editions = pdf_catalog(request.app.state.settings.project_root)["editions"]
    return {"version": value["version"], "reports": [
        {key: entry[key] for key in ("id", "title_en", "title_zh", "source_sha256", "english_sha256", "aliases")}
        | {"downloads": {lang: f"{router.prefix}/{entry['id']}?lang={lang}" for lang in ("zh-CN", "en")},
           "pdf_downloads": {p["lang"]: f"{router.prefix}/{entry['id']}?lang={p['lang']}&format=pdf"
                             for p in editions if p["id"] == entry["id"]},
           "pdf_metadata": {p["lang"]: {"sha256": p["pdf_sha256"], "pages": p["pages"]}
                            for p in editions if p["id"] == entry["id"]}}
        for entry in value["reports"]]}


@router.get("/{report_id}")
def download_report(request: Request, report_id: str, lang: Literal["zh-CN", "en"] = "zh-CN",
                    format: Literal["markdown", "pdf"] = "markdown") -> Response:
    """Serve exact original bytes or an additive English edition with separate ETags."""
    root = request.app.state.settings.project_root
    entry = next((item for item in catalog(root)["reports"] if item["id"] == report_id), None)
    if entry is None:
        raise HTTPException(404, "Unknown report.")
    original = verified_bytes(root / entry["source"], entry["source_sha256"], root / "outputs")
    content = original if lang == "zh-CN" else verified_bytes(
        root / "frontend/static/research-reports" / entry["english"],
        entry["english_sha256"], root / "frontend/static/research-reports/en")
    if format == "pdf":
        pdf = next((p for p in pdf_catalog(root)["editions"]
                    if p["id"] == report_id and p["lang"] == lang), None)
        if pdf is None:
            raise HTTPException(404, "PDF edition unavailable.")
        if (pdf["markdown_sha256"] != hashlib.sha256(content).hexdigest()
                or pdf["source_sha256"] != entry["source_sha256"]):
            raise HTTPException(409, "PDF source changed; rebuild and check layout.")
        for figure in pdf["figures"]:
            verified_bytes(root / figure["source"], figure["sha256"], root / "outputs")
        expected_path = f"public/report-pdfs/{pdf['pdf_sha256']}/{report_id}.{lang}.pdf"
        if pdf["pdf"] != expected_path:
            raise HTTPException(409, "Invalid PDF publication path.")
        if os.getenv("VERCEL") == "1":
            # The release audit verifies these immutable CDN bytes before promotion.
            return RedirectResponse("/" + expected_path.removeprefix("public/"), status_code=307,
                                    headers={"Cache-Control": "no-store", "Content-Language": lang,
                                             "X-Report-PDF-SHA256": pdf["pdf_sha256"]})
        content = verified_bytes(root / pdf["pdf"], pdf["pdf_sha256"], root / "public/report-pdfs")
    tag = '"' + hashlib.sha256(content).hexdigest() + '"'
    extension = "pdf" if format == "pdf" else "md"
    headers = {"Content-Language": lang, "Content-Disposition": f'attachment; filename="{report_id}.{lang}.{extension}"',
               "Cache-Control": "public, no-cache", "ETag": tag,
               "X-Report-Source-SHA256": entry["source_sha256"], "X-Report-Edition": "translation" if lang == "en" else "original"}
    if request.headers.get("if-none-match") == tag:
        return Response(status_code=304, headers=headers)
    return Response(content, media_type="application/pdf" if format == "pdf" else "text/markdown", headers=headers)
