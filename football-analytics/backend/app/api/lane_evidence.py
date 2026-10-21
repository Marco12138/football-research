"""Receipt-gated retrospective lane comparisons and private, immutable local reviews."""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Literal
import uuid

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError

from football_analytics import lane_evidence
from .pressing_lab import locked_record, local_only, record_root, respond
from .target_dynamics import cached_json
from .wide_pressure import read

router = APIRouter(prefix="/api/football/research/passing-network", tags=["passing network evidence"])


@router.get("/artifacts/{filename}")
def artifact(request: Request, filename: str) -> Response:
    """Expose only public derived artifacts; never feedback or raw tracking."""
    allowed = {"summary.json", "manifest.json", "legacy_audit.json", "comparison.csv", "review_template.csv",
               "report.md", "report.en.md", "protocol.md", "freeze.json"}
    if filename not in allowed:
        raise HTTPException(404, "Unknown public artifact")
    root = request.app.state.settings.project_root/"outputs/structure_diagnostics"/lane_evidence.RUN
    try:
        manifest = read(root/"manifest.json")
        path = root/filename
        if manifest["status"] != "completed" or (filename != "manifest.json" and
                hashlib.sha256(path.read_bytes()).hexdigest() != manifest["files"][filename]):
            raise HTTPException(409, "Artifact integrity mismatch")
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        headers = {"Cache-Control": "no-cache", "ETag": '"'+digest+'"'}
        if request.headers.get("if-none-match") == headers["ETag"]:
            return Response(status_code=304, headers=headers)
        if filename.endswith(".json"):
            return Response(path.read_bytes(), media_type="application/json", headers=headers)
        return FileResponse(path, filename=filename, headers=headers)
    except (OSError, KeyError, ValueError) as exc:
        raise HTTPException(404, "Evidence batch unavailable") from exc


def comparison(request: Request, source_run: str, case_id: str, judgment_id: str) -> tuple[dict, dict]:
    """Maintain the original reveal boundary, including on new research entry points."""
    _, case = locked_record(request, source_run, case_id, judgment_id)
    if not request.app.state.settings.serverless and not (record_root(request)/f"{judgment_id}.revealed.json").exists():
        raise HTTPException(409, "Reveal observations before comparing passes")
    try:
        return lane_evidence.compare_case(case), case
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("/{source_run}/cases/{case_id}/comparison")
def get_comparison(request: Request, source_run: str, case_id: str, judgment_id: str) -> Response:
    """Return origin and strictly pre-event readings separately from retrospective labels."""
    value, _ = comparison(request, source_run, case_id, judgment_id)
    return cached_json(request, value | {"read_only": request.app.state.settings.serverless})


@router.get("/{source_run}/cases/{case_id}/pass-network")
def get_pass_network(request: Request, source_run: str, case_id: str, judgment_id: str) -> Response:
    """Read-only actual-pair comparison shares the existing receipt and reveal boundary."""
    from football_analytics import pass_network
    _, case = comparison(request, source_run, case_id, judgment_id)
    return cached_json(request, pass_network.compare_case(case))


Answer = Literal["yes", "no", "uncertain"]


class LaneReview(BaseModel):
    """No positive defaults; all answers come from the reviewer after viewing evidence."""
    judgment_id: str = Field(pattern=r"^[a-f0-9]{64}$")
    comparison_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    comparison_id: str = Field(pattern=r"^[a-f0-9]{24}$")
    reviewer_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,40}$")
    alignment_clear: Answer
    proximity_useful: Answer
    counterexample: Answer
    evidence_time: float = Field(allow_inf_nan=False)
    notes: str = Field(min_length=3, max_length=2000)


@router.post("/{source_run}/cases/{case_id}/reviews", status_code=201)
def save_review(request: Request, source_run: str, case_id: str, payload: LaneReview) -> dict:
    """Save to the existing feedback repository under a separate immutable namespace."""
    local_only(request)
    value, case = comparison(request, source_run, case_id, payload.judgment_id)
    if payload.comparison_sha256 != value["comparison_sha256"] or payload.comparison_id not in {
            row["comparison_id"] for row in value["comparisons"]}:
        raise HTTPException(409, "Review does not match the case/version/reading")
    if not case["start_time"] <= payload.evidence_time <= case["end_time"] or len(payload.notes.strip()) < 3:
        raise HTTPException(422, "Provide an in-clip evidence time and explanation")
    repository = request.app.state.analysis_service.repository
    if repository.cloud is not None:
        raise HTTPException(503, "Local feedback storage required")
    review_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"lane-evidence:{value['comparison_sha256']}:{payload.comparison_id}:{payload.reviewer_id}"))
    row = payload.model_dump() | {"run_id": lane_evidence.RUN, "source_run": source_run, "case_id": case_id,
        "match_id": case["match_id"], "analysis_id": case["analysis_id"], "revision": case["revision"],
        "review_stage": "post_reveal_exploratory", "model_gate_changed": False}
    try:
        repository.create_feedback(review_id, case["analysis_id"], case["revision"], case_id,
            case["timestamp"], case["end_time"], {"lane_evidence_review": row}, "lane_evidence_review", payload.notes)
    except IntegrityError as exc:
        raise HTTPException(409, "First review already exists; not overwritten") from exc
    return {"status": "saved", "review_id": review_id, "gate_changed": False, "private": True}


@router.get("/{source_run}/cases/{case_id}/reviews")
def get_reviews(request: Request, source_run: str, case_id: str, judgment_id: str, reviewer_id: str) -> Response:
    """Read only the requested local reviewer and exact current comparison revision."""
    local_only(request)
    value, case = comparison(request, source_run, case_id, judgment_id)
    repository = request.app.state.analysis_service.repository
    if repository.cloud is not None:
        raise HTTPException(503, "Local feedback storage required")
    rows = [r.model_params_json.get("lane_evidence_review", {}) for r in
            repository.list_feedback(case["analysis_id"], case["revision"], limit=1000)]
    own = [r for r in rows if r.get("comparison_sha256") == value["comparison_sha256"] and r.get("reviewer_id") == reviewer_id]
    return respond({"status": "saved" if own else "pending", "own_reviews": own, "gate_changed": False})
