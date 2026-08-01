"""Read-only access to the latest local model evaluation."""

from __future__ import annotations

from fastapi import APIRouter, Request


router = APIRouter(prefix="/api/football/evaluation", tags=["football evaluation"])


@router.get("/latest")
def latest_evaluation(request: Request):
    """Return the latest compact v1/v2 comparison summary."""
    return request.app.state.analysis_service.load_latest_evaluation()
