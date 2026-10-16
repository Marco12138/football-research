"""Staged player-view evidence with local-only immutable human observations."""
from __future__ import annotations

from datetime import datetime, timezone
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import uuid

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

from football_analytics import player_view as pv
from .pressing_lab import immutable_json, respond
from .target_dynamics import cached_json

router = APIRouter(prefix="/api/football/research/player-view", tags=["player view"])
RUN = "20261014-player-view-v1b"


def root(request: Request) -> Path:
    """Resolve only the explicitly published bounded batch."""
    return request.app.state.settings.project_root/"outputs/player_view"/RUN


@lru_cache(maxsize=64)
def decoded(path: str, modified: int, size: int) -> dict:
    """Cache disk decoding with change-aware keys; return immutable-by-convention values."""
    return json.loads(Path(path).read_text())


def read(path: Path) -> dict:
    """Read a cache entry or produce a readable data availability error."""
    try:
        stat = path.stat()
        return decoded(str(path), stat.st_mtime_ns, stat.st_size)
    except (OSError, ValueError) as exc:
        raise HTTPException(503, "球员视角数据尚未完成发布，请稍后重试。") from exc


def case_data(request: Request, case_id: str) -> dict:
    """Whitelist IDs and verify source bytes against the release manifest."""
    folder = root(request)
    if case_id not in {c["case_id"] for c in read(folder/"catalog.json")["cases"]}:
        raise HTTPException(404, "案例不存在。")
    path = folder/"cases"/f"{case_id}.json"
    manifest = read(folder/"manifest.json")
    if hashlib.sha256(path.read_bytes()).hexdigest() != manifest["files"][f"cases/{case_id}.json"]:
        raise HTTPException(409, "案例内容哈希不一致，已停止展示。")
    if manifest["analysis_code_sha256"] != hashlib.sha256(Path(pv.__file__).read_bytes()).hexdigest():
        raise HTTPException(409, "分析代码与发布批次不一致，请生成新批次。")
    return read(path)


def records(request: Request) -> Path:
    """Reuse atomic local observation storage under a separate review namespace."""
    return request.app.state.settings.var_dir/"player_view"/RUN


def annotated(case: dict, start: int, end: int, observer: str | None = None) -> list[dict]:
    """Attach causal motion and possession, never a fabricated pose or hidden future input."""
    return [f | {"motion": {p["id"]: pv.historical_velocity(case, i, p["id"]) for p in f["players"]},
                 "control": pv.possession(case, i),
                 **({"geometry": pv.frame_geometry(case, i, observer)} if observer else {})}
            for i, f in enumerate(case["frames"][start:end], start)]


@router.get("")
def catalog(request: Request):
    """List source-separated cases without retrospective outcomes or rankings."""
    return cached_json(request, read(root(request)/"catalog.json") | {
        "read_only": request.app.state.settings.serverless, "review_storage": "browser_only" if request.app.state.settings.serverless else "local_immutable_namespace"})


@router.get("/{case_id}/origin")
def origin(request: Request, case_id: str):
    """Serve only native observations at/before the fixed retrospective pause point."""
    case = case_data(request, case_id); value = pv.origin_packet(case)
    return respond({"packet": value | {"frames": annotated(value, 0, len(value["frames"]))},
                    "input_sha256": pv.content_hash(value), "phase": "observe"})


class ViewingConditions(BaseModel):
    """Presentation metadata is retained separately, never supplied to the judgment."""
    yaw: float = Field(0, ge=-100000, le=100000, allow_inf_nan=False)
    pitch: float = Field(0, ge=-1.2, le=1.2, allow_inf_nan=False)
    display_interpolation: bool = False


class Lock(BaseModel):
    """Bind an observer and input version; public requests must carry no private opinion."""
    input_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    observer_id: str = Field(min_length=1, max_length=100)
    assisted: bool = False
    reviewer_id: str | None = Field(None, max_length=100)
    choice: str | None = Field(None, max_length=200)
    reason: str | None = Field(None, max_length=2000)
    viewing_conditions: ViewingConditions = Field(default_factory=ViewingConditions)


@router.post("/{case_id}/lock")
def lock(request: Request, case_id: str, payload: Lock):
    """Save the pre-reveal choice locally; public visitors retain it in their own browser."""
    case = case_data(request, case_id)
    try:
        value = pv.judgment(case, payload.observer_id)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    if value["input_sha256"] != payload.input_sha256:
        raise HTTPException(409, "起点版本已变化，请重新观察。")
    public = request.app.state.settings.serverless
    if public and any((payload.reviewer_id, payload.choice, payload.reason)):
        raise HTTPException(403, "公网不接收私人意见，请仅保存在浏览器。")
    if not public and not all((payload.reviewer_id, payload.choice, payload.reason)):
        raise HTTPException(422, "请填写复核者、选择和简短依据。")
    binding = {"case_id": case_id, "run_id": RUN, "revision": case["revision"], "match_id": case["match_id"], "source": case["source"],
               "observer_id": payload.observer_id, "judgment_id": value["judgment_id"], "assisted": payload.assisted}
    if public:
        token = pv.content_hash(binding)
    else:
        token = str(uuid.uuid4())
        immutable_json(records(request)/f"{token}.json", binding | {"stage": "pre_reveal", "record_id": token,
            "reviewer_id": payload.reviewer_id, "choice": payload.choice, "reason": payload.reason,
            "saved_at": datetime.now(timezone.utc).isoformat(), "machine": value,
            "viewing_conditions": payload.viewing_conditions.model_dump() | {"mode": "assisted" if payload.assisted else "finite_view"}})
    return respond({"token": token, "binding": binding, "storage": "browser_only" if public else "local_only"})


def checked(request: Request, case_id: str, observer_id: str, token: str, assisted: bool) -> tuple[dict, dict]:
    """Verify the exact case/observer/version before revealing either explanation or outcomes."""
    case = case_data(request, case_id)
    try:
        value = pv.judgment(case, observer_id)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    binding = {"case_id": case_id, "run_id": RUN, "revision": case["revision"], "match_id": case["match_id"], "source": case["source"], "observer_id": observer_id,
               "judgment_id": value["judgment_id"], "assisted": assisted}
    if request.app.state.settings.serverless:
        if token != pv.content_hash(binding):
            raise HTTPException(409, "请先保存当前观察，再查看解释。")
    else:
        try:
            uuid.UUID(token)
        except ValueError as exc:
            raise HTTPException(422, "无效观察记录。") from exc
        path = records(request)/f"{token}.json"
        if not path.exists() or any(read(path).get(k) != v for k, v in binding.items()):
            raise HTTPException(409, "观察记录不属于当前案例、球员或版本。")
    return case, value


@router.get("/{case_id}/rules")
def rules(request: Request, case_id: str, observer_id: str, token: str, assisted: bool = False):
    """Unlock the current observer's geometry after the human choice is saved."""
    _, value = checked(request, case_id, observer_id, token, assisted)
    receipt = pv.content_hash({"token": token, "rules": value})
    if not request.app.state.settings.serverless:
        immutable_json(records(request)/f"{token}.rules.json", {"receipt": receipt})
    return respond(value | {"rules_receipt": receipt, "phase": "rules"})


def revealed(request: Request, case_id: str, observer_id: str, token: str, assisted: bool, receipt: str) -> dict:
    """Require the explanation-stage receipt; this is a workflow gate, not a blinded trial."""
    case, value = checked(request, case_id, observer_id, token, assisted)
    if receipt != pv.content_hash({"token": token, "rules": value}):
        raise HTTPException(409, "请先解锁规则解释，再揭晓后续。")
    if not request.app.state.settings.serverless and not (records(request)/f"{token}.rules.json").exists():
        raise HTTPException(409, "尚未查看规则解释。")
    return case


@router.get("/{case_id}/reveal")
def reveal(request: Request, case_id: str, observer_id: str, token: str, receipt: str, assisted: bool = False):
    """Expose outcome and full-window metadata only in the reveal response."""
    case = revealed(request, case_id, observer_id, token, assisted, receipt)
    frames = case["frames"]; pause = next(i for i, f in enumerate(frames) if f["timestamp"] == case["t0"])
    action_time = case["outcome"].get("action_time")
    keys = [{"index": 0, "label": "历史起点"}, {"index": pause, "label": "复盘暂停点"}]
    distances = []
    for i, f in enumerate(frames):
        carrier = next((p for p in f["players"] if p["id"] == case["carrier_id"]), None)
        if carrier:
            defenders = [p for p in f["players"] if p["team"] != carrier["team"]]
            if defenders:
                distances.append((min(pv.distance(carrier, p) for p in defenders), i))
    if distances:
        keys.append({"index": min(distances)[1], "label": "最近接近（事后）"})
    if action_time is not None and frames[0]["timestamp"] <= action_time <= frames[-1]["timestamp"]:
        action = min(range(len(frames)), key=lambda i: abs(frames[i]["timestamp"]-action_time))
        keys.extend([{"index": max(pause, action-1), "label": "标签动作前"}, {"index": action, "label": "标签动作时刻"}])
    keys.append({"index": len(frames)-1, "label": "片段末尾"})
    return respond({"outcome": case["outcome"], "frame_count": len(frames), "roster": case["roster"], "keyframes": keys,
                    "quality": next(q for q in read(root(request)/"quality.json") if q["case_id"] == case_id),
                    "phase": "revealed", "limitations": ["这些是已看过的固定案例，不能估计新预测准确率。", "无同步视频；供应商标签和几何代理不是直接的触球确认。"]})


@router.get("/{case_id}/frames")
def frames(request: Request, case_id: str, observer_id: str, token: str, receipt: str, assisted: bool = False,
           start: int = Query(0, ge=0), limit: int = Query(25, ge=1, le=25), view_observer_id: str | None = None):
    """Return all requested native frames in bounded chunks, never subsample."""
    case = revealed(request, case_id, observer_id, token, assisted, receipt)
    revision = pv.content_hash({"case": case, "code": hashlib.sha256(Path(pv.__file__).read_bytes()).hexdigest()})
    selected = view_observer_id or observer_id
    if selected not in case["roster"]:
        raise HTTPException(422, "观察球员不属于此案例。")
    return cached_json(request, {"frames": annotated(case, start, start+limit, selected), "start": start,
                                 "total": len(case["frames"]), "revision": revision})
