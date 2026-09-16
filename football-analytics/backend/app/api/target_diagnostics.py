"""Bounded read-only delivery of append-only exploratory diagnostics."""

from __future__ import annotations

import json
import os
from pathlib import Path
import re

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, Response

from .target_dynamics import cached_json

router = APIRouter(prefix="/api/football/evaluation/target-diagnostics", tags=["target diagnostics"])
EXPORTS = {"training_comparison.csv", "normalization.csv", "profile_loss.csv", "profile_ranges.csv",
           "anchor_sensitivity.csv", "synthetic_recovery.csv", "environment_comparison.csv",
           "environment_coverage.csv", "scenario_summary.csv", "report.md", "manifest.json"}
FIGURES = {"training_comparison.png", "environment_comparison.png", "profile_ranges.png"}


def completed(request: Request, run_id: str | None = None) -> Path:
    """Never expose partial fits, raw tracking or unsafe paths."""
    root = Path(os.getenv("FOOTBALL_TARGET_DIAGNOSTICS_DIR", str(request.app.state.settings.project_root/"outputs/target_diagnostics")))
    if run_id is not None and not re.fullmatch(r"[A-Za-z0-9_-]+", run_id):
        raise HTTPException(404, "Unknown diagnostic run")
    for path in [root/run_id] if run_id else sorted(root.glob("*"), reverse=True):
        if (path/"manifest.json").is_file() and (path/"public_summary.json").is_file():
            if json.loads((path/"manifest.json").read_text())["status"] == "completed":
                return path
    raise HTTPException(404, "目标动力学诊断尚未完成；原研究结果不受影响。")


@router.get("")
def summary(request: Request, run_id: str | None = None) -> Response:
    """Return compact equal-match descriptions, retaining explicit evidence boundaries."""
    path = completed(request, run_id)
    return cached_json(request, json.loads((path/"public_summary.json").read_text()))


@router.get("/{run_id}/files/{filename}")
def download(request: Request, run_id: str, filename: str) -> FileResponse:
    """Serve a named table, report or figure only after a completed run."""
    if filename not in EXPORTS | FIGURES:
        raise HTTPException(404, "Unknown diagnostic export")
    root = completed(request, run_id)
    path = root/"figures"/filename if filename in FIGURES else root/filename
    if not path.is_file():
        raise HTTPException(404, "Diagnostic file unavailable")
    return FileResponse(path, filename=None if filename in FIGURES else filename, headers={"Cache-Control": "no-cache"})
