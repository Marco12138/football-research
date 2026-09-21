"""Versioned residual diagnostics and independent off-ball reviews on existing storage."""

from __future__ import annotations

import csv
import json
import math
import os
from pathlib import Path
import re
import uuid
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, Field
from requests import HTTPError, RequestException
from sqlalchemy.exc import IntegrityError

from football_analytics.offball_review import CATEGORIES, review_summary
from football_analytics.review_design import audit_review_design, completed_disagreements
from football_analytics.review_srs import DESIGN, assigned_reviewers, summarize_reviews
from .target_dynamics import cached_json

router = APIRouter(prefix="/api/football/evaluation/residual-diagnostics", tags=["residual diagnostics"])
EXPORTS = {"evaluation.csv", "summary.csv", "legacy_e.csv", "inner_baseline.csv", "fit_cells.csv", "correction_alignment.csv",
           "sample_audit.csv", "review_template.csv", "sampling_freeze.json", "execution_freeze.json", "manifest.json", "report.md"}
EXPORTS |= {"inner_selection.csv", "selected_parameters.csv", "crossfit_audit.csv", "precision_budget.json",
            "offball_checks_summary.csv", "engagement_summary.csv"}
FIGURES = {"residual_comparison.png", "correction_alignment.png", "cover_ratio.png"}


def completed(request: Request, run_id: str | None = None) -> Path:
    """Resolve immutable finished runs without serving partial evaluations."""
    root = Path(os.getenv("FOOTBALL_RESIDUAL_DIAGNOSTICS_DIR", str(request.app.state.settings.project_root/"outputs/residual_diagnostics")))
    if run_id is not None and not re.fullmatch(r"[A-Za-z0-9_-]+", run_id):
        raise HTTPException(404, "未知诊断运行。")
    for path in [root/run_id] if run_id else sorted(root.glob("*"), reverse=True):
        try:
            if read(path/"manifest.json")["status"] == "completed" and (path/"public_summary.json").is_file():
                return path
        except (OSError, ValueError, KeyError):
            continue
    raise HTTPException(404, "残差诊断尚未完成，历史结果保留。")


def read(path: Path) -> dict:
    """Read one strictly generated research artifact."""
    return json.loads(path.read_text(encoding="utf-8"))


def table(path: Path) -> list[dict]:
    """Read small frozen CSV files without a dataframe dependency."""
    with path.open(encoding="utf-8-sig") as stream:
        return list(csv.DictReader(stream))


def get_case_data(path: Path, case_id: str) -> dict:
    """Validate membership and revision before revealing or accepting review data."""
    if not re.fullmatch(r"[a-f0-9]{20}", case_id) or not (path/"cases"/(case_id+".json")).is_file():
        raise HTTPException(404, "未知复核案例。")
    case, manifest = read(path/"cases"/(case_id+".json")), read(path/"manifest.json")
    if case["analysis_id"] != manifest["analysis_id"] or case["revision"] != manifest["revision"]:
        raise HTTPException(409, "案例与冻结的分析版本不一致。")
    return case


def records(request: Request, manifest: dict) -> list[dict]:
    """Fetch genuine review records through the local or durable cloud repository."""
    rows = request.app.state.analysis_service.repository.list_feedback(manifest["analysis_id"], manifest["revision"], limit=1000)
    return [row.model_params_json["offball_review"] for row in rows if "offball_review" in row.model_params_json
            and row.model_params_json["offball_review"].get("run_id") == manifest["run_id"]]


def review_storage(request: Request, minimum_read_limit: int = 120) -> dict:
    """Fail closed while the durable gateway lacks full-read and first-review guarantees."""
    settings = request.app.state.settings
    cloud = request.app.state.analysis_service.repository.cloud
    if cloud is None:
        enabled = not settings.serverless
        return {"enabled": enabled, "message": "本地持久化已就绪。" if enabled else "云端持久化尚未启用，初评提交暂不可用。"}
    try:
        capabilities = cloud.health().get("capabilities", {})
        enabled = capabilities.get("feedback_read_limit", 0) >= minimum_read_limit and capabilities.get("immutable_offball_reviews") is True
    except (RequestException, ValueError, TypeError):
        enabled = False
    return {"enabled": enabled, "message": "云端初评存储已就绪。" if enabled else "云端评价存储待升级或暂不可用；案例可查看，初评提交暂停。"}


@router.get("")
def summary(request: Request, run_id: str | None = None) -> Response:
    """Cache research results by content; keep changing human reviews separate."""
    return cached_json(request, read(completed(request, run_id)/"public_summary.json"))


@router.get("/runs")
def runs(request: Request) -> dict:
    """List completed append-only runs so older research stays directly accessible."""
    latest = completed(request)
    items = []
    for path in sorted(latest.parent.glob("*"), reverse=True):
        try:
            value = read(completed(request, path.name)/"public_summary.json")
            items.append({"run_id": value["run_id"], "kind": value.get("kind", "residual_crossfit")})
        except (HTTPException, OSError, ValueError, KeyError):
            continue
    return {"runs": items}


@router.get("/{run_id}/reviews")
def reviews(request: Request, run_id: str, reviewer_id: Literal["reviewer_1", "reviewer_2"] = "reviewer_1") -> JSONResponse:
    """Expose completion counts but no opinions until both independent sets are complete."""
    path = completed(request, run_id); manifest = read(path/"manifest.json")
    rows, cases = records(request, manifest), table(path/"sampling_manifest.csv")
    srs = manifest.get("review_design") == DESIGN
    if srs:
        summary = summarize_reviews(cases, rows, manifest["pool_size"])
        design = read(path/"precision_budget.json")
        visible_cases = [c for c in cases if reviewer_id in assigned_reviewers(c)]
    else:
        strata = table(path/"strata.csv")
        summary = review_summary(cases, strata, rows)
        summary |= completed_disagreements(summary, rows)
        design, visible_cases = audit_review_design(strata), cases
    payload = {"run_id": run_id, "summary": summary, "design_audit": design,
               "review_storage": review_storage(request, 1000 if srs else 120),
               "cases": [{k: c[k] for k in ("case_id", "source", "match_id", "player_id", "period", "timestamp", "start_time", "end_time")}
                         | {"submitted": any(r["case_id"] == c["case_id"] and r["reviewer_id"] == reviewer_id for r in rows)} for c in visible_cases]}
    return JSONResponse(payload, headers={"Cache-Control": "private, no-store"})


@router.get("/{run_id}/cases/{case_id}")
def case(request: Request, run_id: str, case_id: str,
         reviewer_id: Literal["reviewer_1", "reviewer_2"] = "reviewer_1", reveal: bool = False) -> JSONResponse:
    """Strip algorithm identity and candidate strata server-side before the first review."""
    path = completed(request, run_id); value = get_case_data(path, case_id)
    if "primary_reviewer" in value and reviewer_id not in assigned_reviewers(value):
        raise HTTPException(403, "该案例未分配给此复核者。")
    existing = records(request, read(path/"manifest.json"))
    submitted = any(r["case_id"] == case_id and r["reviewer_id"] == reviewer_id for r in existing)
    if reveal and not submitted:
        raise HTTPException(403, "请先保存独立初评，再查看算法选择。")
    safe = {k: value[k] for k in ("case_id", "analysis_id", "revision", "protocol_id", "run_id", "source", "match_id", "player_id",
                                    "period", "timestamp", "start_time", "end_time", "possession_team", "possession_source",
                                    "frames", "opponents", "quality", "status")}
    if reveal:
        safe["algorithm"] = {k: value[k] for k in ("opponent_id", "candidate_count", "pair_distance_m", "candidate_type")}
        safe["own_review"] = next(r for r in existing if r["case_id"] == case_id and r["reviewer_id"] == reviewer_id)
    return JSONResponse(safe | {"blinded": not reveal, "review_submitted": submitted}, headers={"Cache-Control": "private, no-store"})


class ReviewRequest(BaseModel):
    """Immutable initial human choice, separately bound to each reviewer and revision."""
    analysis_id: str
    revision: int
    reviewer_id: Literal["reviewer_1", "reviewer_2"]
    chosen_opponent_id: str | None = None
    relation: Literal["clear", "no_clear", "insufficient"]
    possession: Literal["supported", "rejected", "insufficient"]
    category: str
    secondary_categories: list[str] = Field(default_factory=list, max_length=8)
    evidence_time: float
    notes: str = Field(min_length=3, max_length=2000)
    overinterpretation: Literal["yes", "no", "uncertain"]


@router.post("/{run_id}/cases/{case_id}/reviews", status_code=201)
def save_review(request: Request, run_id: str, case_id: str, payload: ReviewRequest) -> dict:
    """Append a real judgment without generating ratings or altering old evidence gates."""
    path = completed(request, run_id); value = get_case_data(path, case_id)
    settings = request.app.state.settings
    if settings.serverless and not settings.cloud_writes_enabled:
        raise HTTPException(503, "持久化存储未启用，未保存评价。请联系管理员。")
    if "primary_reviewer" in value and payload.reviewer_id not in assigned_reviewers(value):
        raise HTTPException(403, "该案例未分配给此复核者，不能代替主评价。")
    storage = review_storage(request, 1000 if "primary_reviewer" in value else 120)
    if not storage["enabled"]:
        raise HTTPException(503, storage["message"])
    if payload.analysis_id != value["analysis_id"] or payload.revision != value["revision"]:
        raise HTTPException(409, "分析或revision不一致。")
    if payload.category not in CATEGORIES or any(c not in CATEGORIES for c in payload.secondary_categories):
        raise HTTPException(422, "未知复核类别。")
    if not math.isfinite(payload.evidence_time) or not value["start_time"] <= payload.evidence_time < value["end_time"]:
        raise HTTPException(422, "证据时间必须在当前六秒片段内。")
    if payload.chosen_opponent_id is not None and payload.chosen_opponent_id not in {r["id"] for r in value["opponents"]}:
        raise HTTPException(422, "请选择起点时刻可见的进攻球员。")
    if (payload.relation == "clear") != (payload.chosen_opponent_id is not None):
        raise HTTPException(422, "关系明确时请选择球员；不明确或不足时不能指定答案。")
    if len(payload.notes.strip()) < 3:
        raise HTTPException(422, "请写出简短证据，不能只填空白。")
    manifest = read(path/"manifest.json")
    if any(r["case_id"] == case_id and r["reviewer_id"] == payload.reviewer_id for r in records(request, manifest)):
        raise HTTPException(409, "该复核者已提交初评，不能覆盖。")
    row = payload.model_dump() | {"run_id": run_id, "case_id": case_id, "review_stage": "blind_first"}
    feedback_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"offball:{run_id}:{case_id}:{payload.reviewer_id}"))
    try:
        request.app.state.analysis_service.repository.create_feedback(feedback_id, value["analysis_id"], value["revision"], case_id,
            value["start_time"], value["end_time"], {"offball_review": row}, "offball_review", payload.notes)
    except IntegrityError as exc:
        raise HTTPException(409, "初评已存在，请刷新。") from exc
    except HTTPError as exc:
        if exc.response is not None and exc.response.status_code == 409:
            raise HTTPException(409, "云端初评已存在，不能覆盖。请刷新核对。") from exc
        raise HTTPException(503, "尚未确认云端保存，请刷新核对后再试。") from exc
    except RequestException as exc:
        raise HTTPException(503, "尚未确认云端保存，请刷新核对后再试。") from exc
    return {"status": "saved", "feedback_id": feedback_id, "gate_changed": False}


@router.get("/{run_id}/files/{filename}")
def download(request: Request, run_id: str, filename: str) -> FileResponse:
    """Never serve case choices or the stratified sampling identities before review."""
    if filename not in EXPORTS | FIGURES:
        raise HTTPException(404, "未知导出。")
    root = completed(request, run_id)
    path = root/"figures"/filename if filename in FIGURES else root/filename
    if not path.is_file():
        raise HTTPException(404, "导出尚未生成。")
    return FileResponse(path, filename=None if filename in FIGURES else filename, headers={"Cache-Control": "no-cache"})
