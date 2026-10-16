"""Public case evidence and local-only practice records in separate endpoints."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from football_analytics import decision_game as game
from . import player_view as pv_api
from .pressing_lab import immutable_json, respond


def local_only(request: Request) -> None:
    """Do not expose or accept game records on the public serverless deployment."""
    if request.app.state.settings.serverless:
        raise HTTPException(403, "公网不接收练习记录；选择与理由只保存在个人浏览器。")


router = APIRouter(prefix="/api/football/research/decision-game", tags=["decision practice"])


def get_case(request: Request, case_id: str) -> dict:
    """Reuse the source-verified eight-case batch; no new sampling or held-back data."""
    case = pv_api.case_data(request, case_id)
    if case["source"] != "SkillCorner" or not case_id.startswith("sc-"):
        raise HTTPException(422, "首版练习仅使用已有8个带传球目标标签的SkillCorner案例。")
    return case


@router.get("")
def catalog(request: Request) -> dict:
    """List already selected practice cases without target or comparator leakage."""
    cases = [c for c in pv_api.read(pv_api.root(request)/"catalog.json")["cases"] if c["source"] == "SkillCorner"]
    return {"version": game.VERSION, "cases": [{k: c[k] for k in ("case_id", "source", "match_id", "t0")} for c in cases],
            "rounds_per_session": 5, "storage": "browser_only" if request.app.state.settings.serverless else "local_practice_only", "research_evidence": False}


@router.get("/rounds/{case_id}")
def question(request: Request, case_id: str):
    """No rule ranking, supplier model value or actual recipient is sent before answering."""
    return respond(game.question(get_case(request, case_id)))


class Answer(BaseModel):
    """An explicit practice choice, not a scientific review or optimal-action label."""
    session_id: UUID
    attempt_id: UUID
    input_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    selected_id: str = Field(min_length=1, max_length=100)
    reason: str = Field("", max_length=1000)
    elapsed_seconds: float = Field(ge=0, le=86400, allow_inf_nan=False)
    assisted: bool = False
    seen_before: bool = False


def record_root(request: Request) -> Path:
    """Keep practice data separate from player-view and formal review records."""
    return request.app.state.settings.var_dir/"decision_game"/game.VERSION


@router.post("/rounds/{case_id}/answer", dependencies=[Depends(local_only)])
def answer(request: Request, case_id: str, payload: Answer):
    """Atomically lock the answer before providing outcome, comparators and future frames."""
    case = get_case(request, case_id); q = game.question(case)
    if payload.input_sha256 != q["input_sha256"]:
        raise HTTPException(409, "题目版本已改变，请重新载入。")
    try:
        result = game.comparison(case, payload.selected_id)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    path = record_root(request)/str(payload.session_id)/f"{payload.attempt_id}.json"
    binding = payload.model_dump(mode="json") | {"case_id": case_id, "run_id": case["run_id"], "revision": case["revision"],
        "observer_id": case["carrier_id"], "match_id": case["match_id"], "source": case["source"], "version": game.VERSION}
    if path.exists():
        stored = pv_api.read(path)
        if stored["binding"] != binding:
            raise HTTPException(409, "此轮选择已锁定，不能修改；可开始新一局。")
    else:
        stored = immutable_json(path, {"binding": binding, "result": result, "stage": "practice_choice_locked",
            "saved_at": datetime.now(timezone.utc).isoformat(), "research_evidence": False})
        if stored["binding"] != binding:
            raise HTTPException(409, "此轮选择已由另一个请求锁定。")
    return respond({"record_id": str(payload.attempt_id), "result": result,
                    "replay": {"case_id": case_id, "frames": pv_api.annotated(case, 0, len(case["frames"])), "roster": case["roster"]}})


class PublicReveal(BaseModel):
    """Only a public question version may leave the browser, never a practice record."""
    model_config = ConfigDict(extra="forbid")
    input_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")


@router.post("/rounds/{case_id}/reveal")
def public_reveal(request: Request, case_id: str, payload: PublicReveal):
    """Return generic evidence without storing, receiving or scoring personal choices."""
    case = get_case(request, case_id)
    if payload.input_sha256 != game.question(case)["input_sha256"]:
        raise HTTPException(409, "题目版本已改变，请重新载入。")
    result = game.comparison(case, "uncertain")
    evidence = {k: v for k, v in result.items() if k not in {"selected_id", "scored", "agreement"}}
    return respond({"storage": "browser_only", "evidence": evidence,
                    "replay": {"case_id": case_id, "frames": pv_api.annotated(case, 0, len(case["frames"])), "roster": case["roster"]}})
