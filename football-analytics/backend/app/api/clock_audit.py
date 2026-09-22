"""Read-only, content-addressed publication of completed clock audits."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, Response

from .target_dynamics import cached_json

router = APIRouter(prefix="/api/football/evaluation/clock-audit", tags=["research clock audit"])
EXPORTS = {"event_clock_checks.csv", "event_clock_summary.csv", "phase_checks.csv", "timestamp_quality.csv", "state_checks.csv",
           "state_dependency.json", "offball_denominators.csv", "inner_grid_envelope.csv", "inner_grid_profile.csv",
           "execution_freeze.json", "manifest.json", "report.md"}
FIGURES = {"event_clock_semantics.png", "offball_denominators.png"}


def completed(request: Request, run_id: str | None = None) -> tuple[Path, dict]:
    """Reject incomplete or changed summaries instead of serving a stale scientific result."""
    root = Path(os.getenv("FOOTBALL_CLOCK_AUDIT_DIR", str(request.app.state.settings.project_root/"outputs/skillcorner_clock_audit")))
    if run_id is not None and not re.fullmatch(r"[A-Za-z0-9_-]+", run_id):
        raise HTTPException(404, "未知审计版本。")
    paths = [root/run_id] if run_id else sorted(root.glob("*"), reverse=True)
    for path in paths:
        try:
            manifest = json.loads((path/"manifest.json").read_text())
            raw = (path/"public_summary.json").read_bytes()
            if manifest["status"] != "completed":
                continue
            if hashlib.sha256(raw).hexdigest() != manifest["public_summary_sha256"]:
                raise HTTPException(409, "审计摘要校验不一致，请核对发布版本。")
            return path, json.loads(raw)
        except (OSError, ValueError, KeyError):
            continue
    raise HTTPException(404, "审计尚未完成，未发布部分结果。")


@router.get("")
def summary(request: Request, run_id: str | None = None) -> Response:
    """Return a compact summary; detailed event and phase rows are separate downloads."""
    _, value = completed(request, run_id)
    return cached_json(request, value)


def asset(request: Request, path: Path, inline: bool = False, expected: str | None = None) -> Response:
    """Revalidate downloadable evidence by content rather than by URL or mtime alone."""
    if not path.is_file():
        raise HTTPException(404, "审计文件不存在。")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if expected is not None and digest != expected:
        raise HTTPException(409, "审计文件校验不一致，请核对发布版本。")
    tag = '"'+digest+'"'
    headers = {"ETag": tag, "Cache-Control": "public, no-cache"}
    if request.headers.get("if-none-match") == tag:
        return Response(status_code=304, headers=headers)
    return FileResponse(path, filename=None if inline else path.name, headers=headers,
                        media_type="image/png" if inline else None)


@router.get("/{run_id}/exports/{filename}")
def download(request: Request, run_id: str, filename: str) -> Response:
    """Serve only whitelisted derived evidence, never raw tracking or credentials."""
    if filename not in EXPORTS:
        raise HTTPException(404, "不支持的审计下载。")
    path, _ = completed(request, run_id)
    manifest = json.loads((path/"manifest.json").read_text())
    return asset(request, path/filename, expected=manifest.get("result_hashes", {}).get(filename))


@router.get("/{run_id}/figures/{filename}")
def figure(request: Request, run_id: str, filename: str) -> Response:
    """Expose the two measured diagnostic figures."""
    if filename not in FIGURES:
        raise HTTPException(404, "未知审计图。")
    path, _ = completed(request, run_id)
    manifest = json.loads((path/"manifest.json").read_text())
    return asset(request, path/"figures"/filename, inline=True, expected=manifest.get("result_hashes", {}).get("figures/"+filename))
