"""Small diagnostic API reusing the existing model-feedback repository."""

from __future__ import annotations

import csv
import json
import os
from pathlib import Path
import uuid
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError

from football_analytics.research_diagnostics import REVIEW_CATEGORIES, content_hash, review_agreement

router = APIRouter(prefix="/api/football/research-diagnostics", tags=["research diagnostics"])


def root(request: Request) -> Path:
    """Resolve additive local artifacts without changing runtime data settings."""
    return Path(os.getenv("FOOTBALL_DIAGNOSTICS_DIR", str(request.app.state.settings.project_root/"outputs/research_diagnostics")))


def run_dir(request: Request, run_id: str) -> Path:
    """Validate identifiers before reading any artifact."""
    if not run_id or not all(c.isalnum() or c in "-_" for c in run_id):
        raise HTTPException(404, "Unknown diagnostic run")
    path = root(request)/run_id
    if not (path/"manifest.json").exists():
        raise HTTPException(404, "Unknown diagnostic run")
    return path


def read_json(path: Path) -> dict:
    """Load one structured, locally generated research artifact."""
    return json.loads(path.read_text(encoding="utf-8"))


def table(path: Path) -> list[dict]:
    """Read small tables without importing the heavy analytics runtime."""
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig") as stream:
        return list(csv.DictReader(stream))


def case_data(request: Request, run_id: str, case_id: str) -> dict:
    """Return one case after strict path and run-binding validation."""
    path = run_dir(request, run_id)
    if len(case_id) != 20 or any(c not in "0123456789abcdef" for c in case_id):
        raise HTTPException(404, "Unknown diagnostic case")
    if not (path/"cases"/(case_id+".json")).exists():
        raise HTTPException(404, "Unknown diagnostic case")
    case = read_json(path/"cases"/(case_id+".json"))
    manifest = read_json(path/"manifest.json")
    if case["analysis_id"] != manifest["analysis_id"] or case["revision"] != manifest["revision"]:
        raise HTTPException(409, "Case does not match the frozen analysis revision")
    return case


def reviews(request: Request, analysis_id: str) -> list[dict]:
    """Return only diagnosis-specific metadata from real existing feedback rows."""
    rows = request.app.state.analysis_service.repository.list_feedback(analysis_id, 1, limit=1000)
    return [r.model_params_json["diagnostic_review"] for r in rows if "diagnostic_review" in r.model_params_json]


@router.get("")
def list_runs(request: Request) -> dict:
    """List completed or failed runs without silently selecting an incomplete run."""
    rows = []
    for path in sorted(root(request).glob("*/manifest.json"), reverse=True):
        data = read_json(path)
        rows.append({key: data.get(key) for key in ("run_id", "phase", "created_at", "case_count", "analysis_id", "revision")})
    return {"runs": rows}


@router.get("/{run_id}")
def summary(request: Request, run_id: str) -> dict:
    """Expose descriptive results while keeping blind case selection anonymous."""
    path = run_dir(request, run_id); manifest = read_json(path/"manifest.json")
    records = reviews(request, manifest["analysis_id"])
    return {"run_id": run_id, "manifest": manifest,
            "directional": table(path/"directional_errors.csv"),
            "reconstruction": table(path/"reconstruction_metrics.csv"),
            "sensitivity": table(path/"preprocessing_sensitivity.csv"),
            "sampling_shortages": table(path/"sampling_shortages.csv"),
            "review_summary": review_agreement(records),
            "category_distribution": {c: sum(r["category"] == c for r in records) for c in REVIEW_CATEGORIES},
            "cases": [{key: row[key] for key in ("case_id", "source", "match_id", "player_id", "period", "start_time", "end_time")}
                      | {"review_count": sum(r["case_id"] == row["case_id"] for r in records)}
                      for row in sorted(table(path/"case_manifest.csv"), key=lambda r: content_hash(["blind-list", r["case_id"]]))]}


@router.get("/{run_id}/cases/{case_id}")
def get_case(request: Request, run_id: str, case_id: str,
             reviewer_id: Literal["reviewer_1", "reviewer_2"] = "reviewer_1", reveal: bool = False) -> dict:
    """Enforce first-review blinding server-side, not by CSS or hidden fields."""
    case = case_data(request, run_id, case_id)
    submitted = any(r["case_id"] == case_id and r["reviewer_id"] == reviewer_id for r in reviews(request, case["analysis_id"]))
    if reveal and not submitted:
        raise HTTPException(403, "Submit your independent first review before revealing the model")
    if reveal:
        return case | {"blinded": False, "review_submitted": submitted}
    swap = int(content_hash([case_id, reviewer_id])[-1], 16) % 2
    base, other = ("candidate", "baseline") if swap else ("baseline", "candidate")
    safe = {k: case[k] for k in ("analysis_id", "revision", "case_id", "source", "match_id", "player_id", "period",
                                 "start_time", "end_time", "horizon_seconds", "protocol_id", "observed_trajectory")}
    safe["frames"] = [{k: f[k] for k in ("timestamp", "target_timestamp", "actual_start", "actual_end", "provider_detected", "target_detected")}
                      | {"prediction_a": f[base], "prediction_b": f[other]} for f in case["frames"]]
    return safe | {"blinded": True, "review_submitted": submitted}


class ReviewRequest(BaseModel):
    """Explicit immutable first-review metadata, bound to a frozen case."""
    analysis_id: str
    revision: int
    reviewer_id: Literal["reviewer_1", "reviewer_2"]
    category: str
    secondary_categories: list[str] = Field(default_factory=list, max_length=7)
    evidence_time: float
    notes: str = Field(min_length=3, max_length=2000)
    overinterpretation: Literal["yes", "no", "uncertain"]


@router.post("/{run_id}/cases/{case_id}/reviews", status_code=201)
def save_review(request: Request, run_id: str, case_id: str, payload: ReviewRequest) -> dict:
    """Append a real first review through the unchanged model-feedback repository."""
    case = case_data(request, run_id, case_id)
    if payload.analysis_id != case["analysis_id"] or payload.revision != case["revision"]:
        raise HTTPException(409, "Analysis/revision mismatch")
    if payload.category not in REVIEW_CATEGORIES or any(c not in REVIEW_CATEGORIES for c in payload.secondary_categories):
        raise HTTPException(422, "Unknown review category")
    if not case["start_time"] <= payload.evidence_time <= case["end_time"]+case["horizon_seconds"]:
        raise HTTPException(422, "Evidence timestamp is outside the case")
    record = payload.model_dump() | {"run_id": run_id, "case_id": case_id, "review_stage": "blind_first"}
    feedback_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"diagnostic:{run_id}:{case_id}:{payload.reviewer_id}"))
    repository = request.app.state.analysis_service.repository
    if any(r["case_id"] == case_id and r["reviewer_id"] == payload.reviewer_id for r in reviews(request, case["analysis_id"])):
        raise HTTPException(409, "First review is immutable; duplicate submission rejected")
    try:
        repository.create_feedback(feedback_id, case["analysis_id"], case["revision"], case_id,
                                   case["start_time"], case["end_time"], {"diagnostic_review": record},
                                   "diagnostic_review", payload.notes)
    except IntegrityError as exc:
        raise HTTPException(409, "First review already exists") from exc
    return {"feedback_id": feedback_id, "status": "saved", "gate_changed": False}


@router.get("/{run_id}/files/{filename}")
def download(request: Request, run_id: str, filename: str) -> FileResponse:
    """Serve a fixed allowlist, never arbitrary raw cases or input tracking."""
    path = run_dir(request, run_id)
    tables = {"directional_errors.csv", "reconstruction_metrics.csv", "preprocessing_sensitivity.csv", "synthetic_derivatives.csv"}
    figures = {f"{kind}_{source}.png" for kind in ("directional", "paired") for source in ("Metrica", "SkillCorner")}
    if filename in tables:
        selected = path/filename
    elif filename in figures:
        selected = path/"figures"/filename
    else:
        raise HTTPException(404, "Unknown export")
    if not selected.is_file():
        raise HTTPException(404, "Export not ready")
    return FileResponse(selected, headers={"Cache-Control": "no-cache"})
