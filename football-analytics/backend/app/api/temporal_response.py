"""Small read-only responses for completed temporal experiments, never live refitting."""

from __future__ import annotations

import json
import os
from pathlib import Path
import re

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, Response

from .target_dynamics import cached_json

router = APIRouter(prefix="/api/football/evaluation/temporal-response", tags=["temporal diagnostics"])
EXPORTS = {"evaluation.csv", "summary.csv", "coefficients.csv", "cell_diagnostics.csv", "offball_manifest.csv",
           "offball_summary.csv", "sample_audit.json", "manifest.json", "report.md"}
FIGURES = {"temporal_rmse.png", "temporal_paired.png"}


def completed(request: Request, run_id: str | None = None) -> Path:
    """Reject partial artifacts and traversal without affecting earlier research endpoints."""
    root = Path(os.getenv("FOOTBALL_TEMPORAL_DIAGNOSTICS_DIR", str(request.app.state.settings.project_root/"outputs/temporal_diagnostics")))
    if run_id is not None and not re.fullmatch(r"[A-Za-z0-9_-]+", run_id):
        raise HTTPException(404, "Unknown temporal run")
    for path in [root/run_id] if run_id else sorted(root.glob("*"), reverse=True):
        try:
            if json.loads((path/"manifest.json").read_text())["status"] == "completed" and (path/"public_summary.json").is_file():
                return path
        except (OSError, ValueError, KeyError):
            continue
    raise HTTPException(404, "时间响应诊断尚未完成，旧结果不受影响。")


@router.get("")
def summary(request: Request, run_id: str | None = None) -> Response:
    """Serve a content-ETag summary, not a cache keyed only by request path."""
    return cached_json(request, json.loads((completed(request, run_id)/"public_summary.json").read_text()))


@router.get("/{run_id}/files/{filename}")
def download(request: Request, run_id: str, filename: str) -> FileResponse:
    """Only export documented tables and figures; model internals remain private to disk."""
    if filename not in EXPORTS | FIGURES:
        raise HTTPException(404, "Unknown temporal export")
    root = completed(request, run_id)
    path = root/"figures"/filename if filename in FIGURES else root/filename
    if not path.is_file():
        raise HTTPException(404, "Temporal export unavailable")
    return FileResponse(path, filename=None if filename in FIGURES else filename, headers={"Cache-Control": "no-cache"})
