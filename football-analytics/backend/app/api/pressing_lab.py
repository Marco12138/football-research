"""Origin-first pressing replay; published machine records and isolated local human reviews."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
from typing import Literal
import uuid

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse, Response, FileResponse
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError

from football_analytics import pressing_lanes, pressing_dynamics
from football_analytics import passing_structure
from .wide_pressure import case_data, read, resolve
from .target_dynamics import cached_json

router = APIRouter(prefix="/api/football/research/pressing-lab", tags=["local pressing prototype"])
PROTOCOL = "docs/preregistration/2026-10-11-pressing-lanes-local-v1.md"
PUBLIC_RELEASE = "public-20261012-dynamic-v1"


def local_only(request: Request) -> None:
    """Fail closed on public/serverless installations without changing other research routes."""
    if request.app.state.settings.serverless:
        raise HTTPException(403, "公网仅展示已发布机器判断，私人复核意见只在本地保存。")


def public_root(request: Request) -> Path:
    """Only this explicitly published artifact bundle can supply public judgments."""
    return request.app.state.settings.project_root/"outputs/pressing_lab"/PUBLIC_RELEASE


def published_record(request: Request, run_id: str, case_id: str) -> tuple[dict, dict, Path]:
    """Validate immutable publication, current inputs and origin code before serving it."""
    folder = resolve(request, run_id)
    case = case_data(folder, case_id)
    root = public_root(request)
    try:
        manifest = read(root/"manifest.json")
        raw = (root/"judgments"/f"{case_id}.json").read_bytes()
        record = json.loads(raw)
        assert manifest["status"] == "completed" and manifest["source_run"] == run_id
        assert hashlib.sha256(raw).hexdigest() == manifest["files"][f"judgments/{case_id}.json"]
        assert pressing_lanes.content_hash(record["packet"]) == record["judgment_id"]
        assert record["source_sha256"] == hashlib.sha256((folder/"cases"/f"{case_id}.json").read_bytes()).hexdigest()
        assert record["packet"]["code_sha256"] == hashlib.sha256(Path(pressing_lanes.__file__).read_bytes()).hexdigest()
        assert manifest["dynamic_code_sha256"] == hashlib.sha256(Path(pressing_dynamics.__file__).read_bytes()).hexdigest()
        assert record["packet"]["origin"]["case_id"] == case_id
    except (FileNotFoundError, KeyError, AssertionError, ValueError) as exc:
        raise HTTPException(409, "已发布判断与数据版本不一致，暂不揭示，请稍后重试。") from exc
    return record, case, folder


def respond(value: dict) -> JSONResponse:
    """Prevent stale or shared caching of staged evidence and private notes."""
    return JSONResponse(value, headers={"Cache-Control": "private, no-store"})


def packet(request: Request, run_id: str, case_id: str) -> tuple[dict, dict, Path]:
    """Read a frozen source, then cross the explicit origin-only analytics boundary."""
    if request.app.state.settings.serverless:
        record, case, folder = published_record(request, run_id, case_id)
        return record["packet"], case, folder
    folder = resolve(request, run_id)
    case = case_data(folder, case_id)
    root = request.app.state.settings.project_root
    try:
        value = pressing_lanes.origin_packet(case, hashlib.sha256((root/PROTOCOL).read_bytes()).hexdigest(),
                                            hashlib.sha256(Path(pressing_lanes.__file__).read_bytes()).hexdigest())
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return value, case, folder


def record_root(request: Request) -> Path:
    """Use a local experiment directory, never frozen research outputs or cloud storage."""
    return request.app.state.settings.var_dir/"pressing_lab"/"judgments"


def immutable_json(path: Path, value: dict) -> dict:
    """Install a complete record atomically without replacing a prior judgment."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as handle:
        temporary = Path(handle.name)
        json.dump(value, handle, ensure_ascii=False, sort_keys=True, allow_nan=False)
        handle.flush()
        os.fsync(handle.fileno())
    try:
        try:
            os.link(temporary, path)
        except FileExistsError:
            pass
    finally:
        temporary.unlink()
    return read(path)


@router.get("")
def catalog(request: Request) -> JSONResponse:
    """List the same frozen cases without action labels or future-dependent ranking."""
    value = read(resolve(request)/"summary.json")
    keys = ("case_id", "match_id", "timestamp", "period", "player_id", "team", "side")
    return respond({"run_id": value["run_id"], "cases": [{k: c[k] for k in keys} for c in value["cases"]],
                    "local_only": False, "model_version": pressing_lanes.CONFIG.version,
                    "publication": {"read_only": request.app.state.settings.serverless,
                                    "release_id": PUBLIC_RELEASE if request.app.state.settings.serverless else None,
                                    "review_storage": "not_published" if request.app.state.settings.serverless else "local_only"},
                    "source": "Metrica Sports Sample Data", "training": "not_started"})


@router.get("/{run_id}/cases/{case_id}/origin")
def origin(request: Request, run_id: str, case_id: str) -> JSONResponse:
    """Return no frames later than t0 and no retrospective labels or full-window statistics."""
    value, _, _ = packet(request, run_id, case_id)
    return respond({"packet": value, "packet_sha256": pressing_lanes.content_hash(value)})


class LockRequest(BaseModel):
    """Require the exact origin packet seen by the user; no client-supplied predictions."""

    packet_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")


@router.post("/{run_id}/cases/{case_id}/lock")
def lock(request: Request, run_id: str, case_id: str, payload: LockRequest) -> JSONResponse:
    """Persist all three machine judgments before permitting outcome access."""
    value, _, folder = packet(request, run_id, case_id)
    digest = pressing_lanes.content_hash(value)
    if payload.packet_sha256 != digest:
        raise HTTPException(409, "起点或规则已改变，请重新加载后保存判断。")
    if value["judgment"]["status"] != "ok":
        raise HTTPException(422, "起点数据不足，不能锁定有效线路判断。")
    if request.app.state.settings.serverless:
        saved, _, _ = published_record(request, run_id, case_id)
        return respond({k: saved[k] for k in ("judgment_id", "saved_at", "type")} | {
            "storage": "immutable_published_batch_not_visitor_submission", "release_id": PUBLIC_RELEASE})
    source_hash = hashlib.sha256((folder/"cases"/f"{case_id}.json").read_bytes()).hexdigest()
    record = {"judgment_id": digest, "packet": value, "source_sha256": source_hash,
              "saved_at": datetime.now(timezone.utc).isoformat(), "type": "machine_geometry_not_human_review"}
    saved = immutable_json(record_root(request)/f"{digest}.json", record)
    if saved["source_sha256"] != source_hash or saved["packet"] != value:
        raise HTTPException(409, "既有判断与当前文件不一致，旧记录保留，不能覆盖。")
    return respond({k: saved[k] for k in ("judgment_id", "saved_at", "type")})


def locked_record(request: Request, run_id: str, case_id: str, judgment_id: str) -> tuple[dict, dict]:
    """Require persisted provenance and exact case binding before any future evidence is returned."""
    if not re.fullmatch(r"[a-f0-9]{64}", judgment_id):
        raise HTTPException(422, "无效判断凭据。")
    if request.app.state.settings.serverless:
        record, case, _ = published_record(request, run_id, case_id)
        if record["judgment_id"] != judgment_id:
            raise HTTPException(409, "判断凭据与已发布案例不匹配。")
        return record, case
    path = record_root(request)/f"{judgment_id}.json"
    if not path.is_file():
        raise HTTPException(409, "请先保存起点判断，后续数据尚未开放。")
    record = read(path)
    binding = record["packet"]["origin"]
    if binding["run_id"] != run_id or binding["case_id"] != case_id:
        raise HTTPException(409, "判断不属于当前案例。")
    if pressing_lanes.content_hash(record["packet"]) != judgment_id:
        raise HTTPException(409, "判断记录校验失败，不揭示后续数据。")
    folder = resolve(request, run_id)
    if hashlib.sha256((folder/"cases"/f"{case_id}.json").read_bytes()).hexdigest() != record["source_sha256"]:
        raise HTTPException(409, "源案例已变化，保留旧判断，不混用新结果。")
    return record, case_data(folder, case_id)


@router.get("/{run_id}/cases/{case_id}/outcome")
def outcome(request: Request, run_id: str, case_id: str, judgment_id: str) -> JSONResponse:
    """Reveal actual native observations only after a server-side judgment exists."""
    record, case = locked_record(request, run_id, case_id, judgment_id)
    if not request.app.state.settings.serverless:
        immutable_json(record_root(request)/f"{judgment_id}.revealed.json", {
            "judgment_id": judgment_id, "revealed_at": datetime.now(timezone.utc).isoformat()})
    replay_keys = ("frames", "timestamp", "player_id", "defender_id", "team", "case_id", "match_id", "quality")
    return respond({"judgment_id": judgment_id, "frozen_packet": record["packet"],
                    "replay": {k: case[k] for k in replay_keys},
                    "outcome": pressing_lanes.observed_outcome(case, record["packet"]),
                    "keyframes": pressing_dynamics.replay_keyframes(case),
                    "dynamic_version": pressing_dynamics.CONFIG.version,
                    "dynamic_chunk_size": pressing_dynamics.CONFIG.chunk_size})


@router.get("/{run_id}/cases/{case_id}/dynamics")
def dynamics(request: Request, run_id: str, case_id: str, judgment_id: str,
             start: int = Query(0, ge=0), limit: int = Query(25, ge=1, le=25)) -> Response:
    """Compute a bounded native-frame chunk; content ETags include data and code revisions."""
    record, case = locked_record(request, run_id, case_id, judgment_id)
    if not request.app.state.settings.serverless and not (record_root(request)/f"{judgment_id}.revealed.json").exists():
        raise HTTPException(409, "请先揭示后续，再加载动态读数。")
    try:
        chunk = pressing_dynamics.geometry_chunk(case, start, limit)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    revision = pressing_lanes.content_hash({"source": record["source_sha256"], "origin": judgment_id,
                 "dynamic_code": hashlib.sha256(Path(pressing_dynamics.__file__).read_bytes()).hexdigest(),
                 "version": pressing_dynamics.CONFIG.version})
    return cached_json(request, chunk | {"judgment_id": judgment_id, "data_revision": revision})


@router.get("/{run_id}/cases/{case_id}/structure-origin")
def structure_origin(request: Request, run_id: str, case_id: str) -> Response:
    """Expose only origin structure without a full-window curve or outcome fields."""
    _, case, _ = packet(request, run_id, case_id)
    indices = [i for i, f in enumerate(case["frames"]) if f["timestamp"] <= case["timestamp"]]
    if not indices:
        raise HTTPException(422, "No origin observations")
    row = passing_structure.diagnostic_frame(case, indices[-1])
    return cached_json(request, {"case_id": case_id, "run_id": run_id, "frame": row,
        "code_sha256": hashlib.sha256(Path(passing_structure.__file__).read_bytes()).hexdigest()})


@router.get("/{run_id}/cases/{case_id}/structure")
def structure(request: Request, run_id: str, case_id: str, judgment_id: str,
              start: int = Query(0, ge=0), limit: int = Query(25, ge=1, le=25)) -> Response:
    """Reuse lock/reveal binding for current-frame graphs; no graph model changes old judgments."""
    record, case = locked_record(request, run_id, case_id, judgment_id)
    if not request.app.state.settings.serverless and not (record_root(request)/f"{judgment_id}.revealed.json").exists():
        raise HTTPException(409, "Reveal observations before loading full structure")
    try:
        chunk = passing_structure.structure_chunk(case, start, limit)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    revision = passing_structure.digest({"source": record["source_sha256"],
        "code": hashlib.sha256(Path(passing_structure.__file__).read_bytes()).hexdigest()})
    return cached_json(request, chunk | {"case_id": case_id, "data_revision": revision})


@router.get("/{run_id}/cases/{case_id}/reception-network")
def reception_network(request: Request, run_id: str, case_id: str, judgment_id: str,
                      start: int = Query(0, ge=0), limit: int = Query(25, ge=1, le=25)) -> Response:
    """Serve receipt-bound two-hop geometry; public access uses immutable machine records."""
    from football_analytics import reception_network as network
    from football_analytics import bridge_scope
    record, case = locked_record(request, run_id, case_id, judgment_id)
    if not request.app.state.settings.serverless and not (record_root(request)/f"{judgment_id}.revealed.json").exists():
        raise HTTPException(409, "Reveal observations before loading the reception network")
    try:
        chunk = network.reception_chunk(case, start, limit)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    revision = passing_structure.digest({"source": record["source_sha256"], "judgment": judgment_id,
        "code": {m.__name__: hashlib.sha256(Path(m.__file__).read_bytes()).hexdigest()
                 for m in (network, bridge_scope, passing_structure, pressing_dynamics)}})
    return cached_json(request, chunk | {"case_id": case_id, "run_id": run_id, "data_revision": revision})


@router.get("/{run_id}/cases/{case_id}/partition-network")
def partition_network(request: Request, run_id: str, case_id: str, judgment_id: str,
                      grouping: str = "local", group_radius_m: float = 15., edge_length_m: float = 20.,
                      start: int = Query(0, ge=0), limit: int = Query(25, ge=1, le=25)) -> Response:
    """Serve receipt-bound geometry; public access reads immutable machine records only."""
    from football_analytics import partition_network as network
    record, case = locked_record(request, run_id, case_id, judgment_id)
    if not request.app.state.settings.serverless and not (record_root(request)/f"{judgment_id}.revealed.json").exists():
        raise HTTPException(409, "Reveal observations before loading the partition network")
    try:
        config = network.PartitionConfig(grouping=grouping, group_radius_m=group_radius_m,
                                         edge_length_m=edge_length_m)
        chunk = network.partition_chunk(case, start, limit, config)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    from football_analytics import reception_network as reception
    revision = passing_structure.digest({"source": record["source_sha256"], "judgment": judgment_id,
        "code": {m.__name__: hashlib.sha256(Path(m.__file__).read_bytes()).hexdigest()
                 for m in (network, reception, passing_structure, pressing_dynamics)}})
    return cached_json(request, chunk | {"case_id": case_id, "run_id": run_id, "data_revision": revision})


@router.get("/structure-audit/{filename}")
def structure_audit(request: Request, filename: str) -> Response:
    """Serve only explicit aggregate diagnostic artifacts, never private reviews or raw tracking."""
    allowed = {"summary.json", "manifest.json", "legacy_audit.json", "case_manifest.csv",
               "frame_metrics.csv", "case_summary.csv", "protocol.md", "report.md", "report.en.md"}
    if filename not in allowed:
        raise HTTPException(404, "Unknown structure export")
    folder = request.app.state.settings.project_root/"outputs/structure_diagnostics/20261021-passing-structure-v1"
    try:
        manifest = read(folder/"manifest.json")
        path = folder/filename
        if manifest["status"] != "completed" or (filename != "manifest.json" and
                hashlib.sha256(path.read_bytes()).hexdigest() != manifest["files"][filename]):
            raise HTTPException(409, "Structure artifact integrity mismatch")
        if filename.endswith(".json"):
            return cached_json(request, read(path))
        return FileResponse(path, filename=filename, headers={"Cache-Control": "no-cache"})
    except (OSError, KeyError, ValueError) as exc:
        raise HTTPException(404, "Structure audit not published") from exc


@router.get("/method")
def method(request: Request) -> FileResponse:
    """Serve the public methodology without exposing private logs or review records."""
    path = public_root(request)/"method.md" if request.app.state.settings.serverless else (
        request.app.state.settings.project_root/"docs/pressing-lanes-method.md")
    if not path.is_file():
        raise HTTPException(404, "方法说明尚未发布。")
    return FileResponse(path, filename="pressing-lanes-method.md", headers={"Cache-Control": "no-cache"})


class ReviewRequest(BaseModel):
    """A user supplies a separate descriptive review; there is no positive default."""

    judgment_id: str = Field(pattern=r"^[a-f0-9]{64}$")
    reviewer_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,40}$")
    rating: Literal["matches", "partly", "different", "insufficient"]
    notes: str = Field(min_length=3, max_length=2000)
    evidence_time: float = Field(allow_inf_nan=False)


@router.post("/{run_id}/cases/{case_id}/reviews", status_code=201)
def save_review(request: Request, run_id: str, case_id: str, payload: ReviewRequest) -> dict:
    """Reuse local feedback persistence with a new namespace, separate from frozen independent reviews."""
    local_only(request)
    record, case = locked_record(request, run_id, case_id, payload.judgment_id)
    if not (record_root(request)/f"{payload.judgment_id}.revealed.json").exists():
        raise HTTPException(409, "请先查看后续观测，再记录对照意见。")
    if not case["start_time"] <= payload.evidence_time <= case["end_time"] or len(payload.notes.strip()) < 3:
        raise HTTPException(422, "请提供片段内证据时间和非空依据。")
    repository = request.app.state.analysis_service.repository
    if repository.cloud is not None:
        raise HTTPException(503, "此实验只允许本地评价存储。")
    review_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"pressing-lab:{payload.judgment_id}:{payload.reviewer_id}"))
    review = payload.model_dump() | {"case_id": case_id, "run_id": run_id, "match_id": case["match_id"],
                                     "review_stage": "post_reveal_exploratory_not_blind"}
    try:
        repository.create_feedback(review_id, case["analysis_id"], case["revision"], case_id,
                                   case["timestamp"], case["end_time"], {"pressing_lane_review": review},
                                   payload.rating, payload.notes)
    except IntegrityError as exc:
        raise HTTPException(409, "该复核者已有记录，不覆盖初次意见。") from exc
    return {"status": "saved", "review_id": review_id, "gate_changed": False}


@router.get("/{run_id}/cases/{case_id}/reviews")
def review_status(request: Request, run_id: str, case_id: str, judgment_id: str, reviewer_id: str) -> JSONResponse:
    """Return only this local reviewer and judgment, without filling missing opinions."""
    local_only(request)
    _, case = locked_record(request, run_id, case_id, judgment_id)
    repository = request.app.state.analysis_service.repository
    if repository.cloud is not None:
        raise HTTPException(503, "此实验不读取云端评价。")
    rows = repository.list_feedback(case["analysis_id"], case["revision"], limit=1000)
    own = next((r.model_params_json["pressing_lane_review"] for r in rows
                if r.model_params_json.get("pressing_lane_review", {}).get("judgment_id") == judgment_id
                and r.model_params_json["pressing_lane_review"].get("reviewer_id") == reviewer_id), None)
    return respond({"status": "saved" if own else "pending", "own_review": own, "gate_changed": False})
