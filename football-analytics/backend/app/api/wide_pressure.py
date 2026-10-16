"""Published read-only observations and local immutable independent reviews."""

from __future__ import annotations

from collections import Counter
import json
import math
import os
from pathlib import Path
import re
from typing import Literal
import uuid

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from football_analytics.measurement_audit import case_identity_audit

from .target_dynamics import cached_json

router = APIRouter(prefix="/api/football/research/wide-pressure", tags=["wide pressure audit"])
EXPORTS = {"report.md", "protocol.md", "config.json", "freeze.json", "manifest.json", "screening_summary.csv",
           "tracking_audit.json", "sample_freeze.json", "sample_manifest.csv", "review_template.csv"}
ANSWERS = Literal["yes", "no", "uncertain"]
REVIEWERS = Literal["mentor_1", "mentor_2"]
PUBLIC_RUNS = ("20260928-wide-pressure-v1a",)
PUBLIC_NOTICE = "公开只读版本：可浏览轨迹和观测解读；人工初评仅在本地保存，评价记录不公开。"


def read(path: Path) -> dict:
    """Read one generated strict JSON artifact."""
    return json.loads(path.read_text(encoding="utf-8"))


def resolve(request: Request, run_id: str | None = None) -> Path:
    """Serve finished runs, restricting public access to explicitly published artifacts."""
    settings = request.app.state.settings
    root = settings.project_root / "outputs/wide_pressure"
    if settings.serverless:
        run_id = run_id or PUBLIC_RUNS[-1]
        if run_id not in PUBLIC_RUNS:
            raise HTTPException(404, "此研究批次尚未公开。")
    else:
        root = Path(os.getenv("FOOTBALL_WIDE_PRESSURE_DIR", str(root)))
    if run_id is not None and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", run_id):
        raise HTTPException(404, "未知研究批次。")
    for folder in [root/run_id] if run_id else sorted(root.glob("*"), reverse=True):
        try:
            if read(folder/"manifest.json")["status"] in {"completed", "partial"}:
                return folder
        except (OSError, ValueError, KeyError):
            continue
    raise HTTPException(404, "尚无完成的边路场景审计。")


def records(request: Request, summary: dict) -> list[dict]:
    """Read only feedback belonging to this run and version, without auto-filling."""
    if request.app.state.settings.serverless:
        return []
    rows = request.app.state.analysis_service.repository.list_feedback(summary["analysis_id"], summary["revision"], limit=1000)
    return [r.model_params_json["wide_pressure_review"] for r in rows
            if r.model_params_json.get("wide_pressure_review", {}).get("run_id") == summary["run_id"]]


def case_data(folder: Path, case_id: str) -> dict:
    """Require frozen sample membership and consistent version binding."""
    summary = read(folder/"summary.json")
    if not re.fullmatch(r"[a-f0-9]{20}", case_id) or case_id not in {r["case_id"] for r in summary["cases"]}:
        raise HTTPException(404, "案例不在冻结复核清单中。")
    value = read(folder/"cases"/f"{case_id}.json")
    member = next(r for r in summary["cases"] if r["case_id"] == case_id)
    if any(value[k] != member[k] for k in ("run_id", "case_id", "match_id", "analysis_id", "revision", "protocol_sha256")):
        raise HTTPException(409, "案例与冻结版本不一致。")
    return value


@router.get("")
def summary(request: Request, run_id: str | None = None) -> Response:
    """Return extraction and label audits without changing any model results."""
    value = read(resolve(request, run_id)/"summary.json")
    return cached_json(request, value | {"publication": {
        "release_id": "20261009-wide-pressure-identity",
        "read_only": request.app.state.settings.serverless,
        "notice": PUBLIC_NOTICE if request.app.state.settings.serverless else "本地独立复核；未启动预测训练。",
        "source": "Metrica Sports Sample Data",
        "source_url": "https://github.com/metrica-sports/sample-data",
    }})


@router.get("/{run_id}/reviews")
def review_status(request: Request, run_id: str, reviewer_id: REVIEWERS = "mentor_1") -> JSONResponse:
    """Show completion, and reveal agreement only after both independent sets finish."""
    value = read(resolve(request, run_id)/"summary.json")
    if request.app.state.settings.serverless:
        return JSONResponse({"run_id": run_id, "submitted": None, "expected": 2*len(value["cases"]),
                             "status": "not_published", "gate_changed": False, "storage_enabled": False,
                             "read_only": True, "notice": PUBLIC_NOTICE,
                             "cases": [r | {"submitted": False} for r in value["cases"]]},
                            headers={"Cache-Control": "private, no-store"})
    rows = records(request, value)
    own = {r["case_id"] for r in rows if r["reviewer_id"] == reviewer_id}
    completed = len(rows) == 2*len(value["cases"]) and bool(value["cases"])
    payload = {"run_id": run_id, "submitted": len(rows), "expected": 2*len(value["cases"]),
               "status": "completed" if completed else "pending", "gate_changed": False,
               "storage_enabled": request.app.state.analysis_service.repository.cloud is None,
               "cases": [r | {"submitted": r["case_id"] in own} for r in value["cases"]]}
    if completed:
        distributions = {}
        for field in ("is_possession", "is_pressure", "is_one_v_one", "action_clear", "manual_action"):
            by_case = {c["case_id"]: [next(r[field] for r in rows if r["case_id"] == c["case_id"] and r["reviewer_id"] == who)
                                         for who in ("mentor_1", "mentor_2")] for c in value["cases"]}
            distributions[field] = {"counts": dict(Counter(r[field] for r in rows)),
                                    "agreement": sum(a == b for a, b in by_case.values())/len(by_case)}
        payload["descriptive_summary"] = distributions
    return JSONResponse(payload, headers={"Cache-Control": "private, no-store"})


@router.get("/{run_id}/cases/{case_id}")
def case(request: Request, run_id: str, case_id: str, reviewer_id: REVIEWERS = "mentor_1", reveal: bool = False) -> JSONResponse:
    """Hide algorithm action/evidence until that reviewer saves an independent label."""
    folder = resolve(request, run_id)
    value = case_data(folder, case_id)
    own = next((r for r in records(request, read(folder/"summary.json"))
                if r["case_id"] == case_id and r["reviewer_id"] == reviewer_id), None)
    if reveal and own is None:
        raise HTTPException(403, "请先提交独立初评，再查看算法动作与依据。")
    if not reveal:
        value.pop("label", None)
    else:
        value["own_review"] = own
    return JSONResponse(value | {"review_submitted": own is not None, "blinded_action": not reveal,
                                "identity_audit": case_identity_audit(value)},
                        headers={"Cache-Control": "private, no-store"})


class WideReview(BaseModel):
    """A real reviewer supplies all judgments; no positive defaults exist."""
    analysis_id: str
    revision: int
    match_id: str
    protocol_sha256: str
    reviewer_id: REVIEWERS
    is_possession: ANSWERS
    is_pressure: ANSWERS
    is_one_v_one: ANSWERS
    action_clear: ANSWERS
    manual_action: Literal["pass", "carry", "other", "no_action", "unknown"]
    raw_subtype: str = Field(default="", max_length=200)
    evidence_time: float
    notes: str = Field(min_length=3, max_length=2000)


@router.post("/{run_id}/cases/{case_id}/reviews", status_code=201)
def save_review(request: Request, run_id: str, case_id: str, payload: WideReview) -> dict:
    """Bind an immutable first review to case, match, protocol, analysis and revision."""
    folder = resolve(request, run_id)
    if request.app.state.settings.serverless:
        raise HTTPException(403, PUBLIC_NOTICE)
    value = case_data(folder, case_id)
    repository = request.app.state.analysis_service.repository
    if repository.cloud is not None:
        raise HTTPException(503, "本轮不写入云端评价库，请使用本地持久化。")
    if any(getattr(payload, k) != value[k] for k in ("analysis_id", "revision", "match_id", "protocol_sha256")):
        raise HTTPException(409, "评价与案例的比赛、分析或冻结版本不一致。")
    if not math.isfinite(payload.evidence_time) or not value["start_time"] <= payload.evidence_time <= value["end_time"]:
        raise HTTPException(422, "证据时间不在此片段内。")
    if len(payload.notes.strip()) < 3:
        raise HTTPException(422, "请填写非空的简短依据。")
    if payload.action_clear == "yes" and payload.manual_action == "unknown":
        raise HTTPException(422, "动作明确时请选择实际动作类别。")
    feedback_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"wide-pressure:{run_id}:{case_id}:{payload.reviewer_id}"))
    row = payload.model_dump() | {"run_id": run_id, "case_id": case_id, "review_stage": "independent_first"}
    try:
        repository.create_feedback(feedback_id, value["analysis_id"], value["revision"], case_id,
                                   value["start_time"], value["end_time"], {"wide_pressure_review": row}, "wide_pressure_review", payload.notes)
    except IntegrityError as exc:
        raise HTTPException(409, "初评已存在，不能覆盖。") from exc
    return {"status": "saved", "feedback_id": feedback_id, "gate_changed": False, "model_training": "not_started"}


@router.get("/{run_id}/files/{name}")
def download(request: Request, run_id: str, name: str) -> FileResponse:
    """Export audit documents; case-level algorithm answers stay local until review."""
    if name not in EXPORTS:
        raise HTTPException(404, "未知导出；动作标签明细仅保存在本地研究目录。")
    path = resolve(request, run_id)/name
    if not path.is_file():
        raise HTTPException(404, "文件未生成。")
    return FileResponse(path, filename=name, headers={"Cache-Control": "no-cache"})
