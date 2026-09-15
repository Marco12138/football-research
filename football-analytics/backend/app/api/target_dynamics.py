"""Read-only, bounded public access to versioned target-dynamics research."""

from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, Response

router = APIRouter(prefix="/api/football/evaluation/target-dynamics", tags=["target dynamics research"])


def artifact_root(request: Request) -> Path:
    """Resolve immutable artifacts without modifying the analysis database."""
    return Path(os.getenv("FOOTBALL_TARGET_DYNAMICS_DIR", str(request.app.state.settings.project_root/"outputs/target_dynamics")))


def completed_run(request: Request, run_id: str | None) -> Path:
    """Select only a completed run and reject traversal or partial artifacts."""
    root = artifact_root(request)
    if run_id is not None and not re.fullmatch(r"[A-Za-z0-9_-]+", run_id):
        raise HTTPException(404, "Unknown research run")
    paths = [root/run_id] if run_id else sorted(root.glob("*"), reverse=True)
    for path in paths:
        if not (path/"public_summary.json").is_file() or not (path/"manifest.json").is_file():
            continue
        if json.loads((path/"manifest.json").read_text())["status"] == "completed":
            return path
    raise HTTPException(404, "目标点实验结果尚未完成；原有研究仍可使用。")


def cached_json(request: Request, payload: dict) -> Response:
    """Use content ETags and mandatory revalidation so changed data cannot stay stale."""
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()
    etag = '"'+hashlib.sha256(body).hexdigest()+'"'
    headers = {"ETag": etag, "Cache-Control": "public, no-cache", "X-Research-Data-Revision": payload.get("data_revision", etag.strip('"'))}
    return Response(status_code=304, headers=headers) if request.headers.get("if-none-match") == etag else Response(body, media_type="application/json", headers=headers)


@router.get("")
def summary(request: Request, run_id: str | None = None) -> Response:
    """Return compact summaries; row-level exports and individual cases load separately."""
    path = completed_run(request, run_id)
    payload = json.loads((path/"public_summary.json").read_text())
    payload.pop("closeout_rows", None)
    payload.pop("target_rows", None)
    payload["case_count"] = len(payload["cases"])
    return cached_json(request, payload)


@router.get("/{run_id}/cases/{case_id}")
def case(request: Request, run_id: str, case_id: str) -> Response:
    """Serve one preselected identified tracking example, never a full-match payload."""
    if not re.fullmatch(r"[a-f0-9]{20}", case_id):
        raise HTTPException(404, "Unknown case")
    path = completed_run(request, run_id)/"cases"/(case_id+".json")
    if not path.is_file():
        raise HTTPException(404, "Unknown case")
    return cached_json(request, json.loads(path.read_text()))


@router.get("/{run_id}/files/{filename}")
def download(request: Request, run_id: str, filename: str) -> FileResponse:
    """Expose an allowlist of small research exports, excluding raw tracking and fits."""
    root = completed_run(request, run_id)
    files = {"closeout_evaluation.csv", "target_evaluation.csv", "target_parameters.csv", "case_manifest.csv", "report.md", "manifest.json"}
    figures = {"target_rmse.png", "closeout_gain.png"}
    if filename not in files | figures:
        raise HTTPException(404, "Unknown research export")
    path = root/"figures"/filename if filename in figures else root/filename
    if not path.is_file():
        raise HTTPException(404, "Export unavailable")
    return FileResponse(path, filename=None if filename in figures else filename, headers={"Cache-Control": "no-cache"})
