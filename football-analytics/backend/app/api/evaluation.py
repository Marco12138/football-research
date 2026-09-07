"""Read-only access to the latest local model evaluation."""

from __future__ import annotations

import hashlib
import json

from fastapi import APIRouter, Request
from fastapi.responses import Response


router = APIRouter(prefix="/api/football/evaluation", tags=["football evaluation"])


@router.get("/latest")
def latest_evaluation(request: Request):
    """Return the latest compact v1/v2 comparison summary."""
    return request.app.state.analysis_service.load_latest_evaluation()


@router.get("/marking-network-validity")
def marking_network_validity(request: Request):
    """Return visibility, threshold and construct-validity gate evidence."""
    return request.app.state.analysis_service.load_marking_validation()


@router.get("/strong-kinematic-null")
def strong_kinematic_null(request: Request):
    """Return compact held-out evidence for the strong kinematic null."""
    payload = request.app.state.analysis_service.load_strong_kinematic_null()
    content = json.dumps(
        payload, ensure_ascii=False, separators=(",", ":"), default=str
    ).encode("utf-8")
    etag = f'"{hashlib.sha256(content).hexdigest()}"'
    headers = {
        "Cache-Control": "public, max-age=300, s-maxage=3600, stale-while-revalidate=86400",
        "ETag": etag,
        "X-Research-Data-Revision": str(payload.get("data_revision") or "unknown"),
    }
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers=headers)
    return Response(
        content=content,
        media_type="application/json",
        headers=headers,
    )
