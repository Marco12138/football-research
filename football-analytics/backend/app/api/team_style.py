"""Read-only, hash-verified season profiles and bounded event-sequence evidence."""
from __future__ import annotations

import gzip
import hashlib
import json
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile

import requests

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import FileResponse, Response

from football_analytics import team_style as ts
from .target_dynamics import cached_json

router = APIRouter(prefix="/api/football/research/team-style", tags=["team style"])
RUN = "20261018-leverkusen-style-v1a"
EXPORTS = {"report.md", "protocol.md", "manifest.json", "sources.json", "execution_freeze.json",
           "protocol_addendum.md", "match_metrics.csv", "stability.csv", "rolling_prior.csv", "episodes.csv", "data_quality.csv", "evidence_manifest.csv"}


def root(request: Request) -> Path:
    """Use an explicit version, never silently select a newer experimental result."""
    return Path(os.getenv("FOOTBALL_TEAM_STYLE_DIR", str(request.app.state.settings.project_root/"outputs/team_style"/RUN)))


def verified(request: Request, relative: str) -> bytes:
    """Verify every served artifact against its completed publication manifest."""
    path = root(request)
    try:
        manifest = json.loads((path/"manifest.json").read_text())
        if manifest["status"] != "completed":
            raise HTTPException(503, "画像尚未完成。")
        artifact = path/relative
        if artifact.exists():
            raw = artifact.read_bytes()
        elif relative.endswith(".csv") and relative in EXPORTS:
            packed = request.app.state.settings.project_root/"data/processed/team_style_exports"/RUN/(relative+".gz")
            raw = gzip.decompress(packed.read_bytes())
        else:
            raise HTTPException(404, "画像或比赛证据不存在。")
        if hashlib.sha256(raw).hexdigest() != manifest["files"].get(relative):
            raise HTTPException(409, "画像数据校验不一致，暂停展示。")
        return raw
    except (OSError, ValueError, KeyError, EOFError) as exc:
        raise HTTPException(404, "画像或比赛证据不存在。") from exc


def match_package(request: Request, match_id: int) -> dict:
    """Prefer frozen local evidence; rebuild excluded cloud payloads from pinned inputs."""
    if (root(request)/f"matches/{match_id}.json.gz").exists():
        return json.loads(gzip.decompress(verified(request, f"matches/{match_id}.json.gz")))
    settings = request.app.state.settings
    transport_path = settings.project_root/"data/processed/team_style_transport.json"
    if not transport_path.exists():
        raise HTTPException(404, "比赛证据不存在。")
    transport = json.loads(transport_path.read_text())
    expected = transport.get("matches", {}).get(str(match_id))
    if transport.get("run_id") != RUN or not expected:
        raise HTTPException(404, "未知发布比赛。")
    cache = settings.var_dir/"team_style"/RUN/(expected+".json")
    if cache.exists():
        try:
            value = json.loads(cache.read_text())
            if ts.digest(value) == expected:
                return value
        except (OSError, ValueError):
            pass
    summary = json.loads(verified(request, "summary.json"))
    item = next((m for m in summary["matches"] if m["match_id"] == match_id), None)
    if item is None:
        raise HTTPException(404, "未知发布比赛。")
    sources = json.loads(verified(request, "sources.json"))
    relative = f"events/{match_id}.json"
    url = f"https://raw.githubusercontent.com/statsbomb/open-data/{ts.SOURCE_COMMIT}/data/{relative}"
    try:
        response = requests.get(url, timeout=(8, 30))
        response.raise_for_status()
        if hashlib.sha256(response.content).hexdigest() != sources[relative]:
            raise HTTPException(409, "官方源文件与冻结哈希不符，暂停展示。")
        match = {"match_id": match_id, "match_date": item["date"], "home_team": {"home_team_name": item["home"]},
                 "away_team": {"away_team_name": item["away"]}, "home_score": item["score"][0], "away_score": item["score"][1]}
        freeze = json.loads(verified(request, "execution_freeze.json"))
        value = ts.analyze_match(response.json(), match, item["split"], ts.StyleConfig(**freeze["config"]))
        if ts.digest(value) != expected:
            raise HTTPException(409, "重建事件证据与已发布结果不一致，暂停展示。")
    except (requests.RequestException, ValueError) as exc:
        raise HTTPException(503, "该场证据首次加载失败，请稍后重试；已发布统计不受影响。") from exc
    cache.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", dir=cache.parent, delete=False) as handle:
        json.dump(value, handle, ensure_ascii=False, allow_nan=False)
        pending = Path(handle.name)
    pending.replace(cache)
    return value


@router.get("")
def summary(request: Request):
    """Return the precomputed style/efficiency dashboard with evidence IDs."""
    return cached_json(request, json.loads(verified(request, "summary.json")))


@router.get("/matches/{match_id}/episodes")
def episodes(request: Request, match_id: int, offset: int = Query(0, ge=0), limit: int = Query(30, ge=1, le=100),
             outcome: str | None = None, state: str | None = None, kind: str | None = None):
    """Paginate all positive and negative episodes, including unavailable windows."""
    package = match_package(request, match_id)
    rows = [e for e in package["episodes"] if (not outcome or e["result"] == outcome)
            and (not state or e["state"] == state) and (not kind or e["kind"] == kind)]
    return cached_json(request, {"run_id": RUN, "match": package["match"], "total": len(rows),
                                 "offset": offset, "items": rows[offset:offset+limit], "quality": package["quality"]})


@router.get("/cases/{case_id}")
def case(request: Request, case_id: str):
    """Return an exact event sequence; clients must not turn it into tracking."""
    if not re.fullmatch(r"\d+-(?:p[12]-\d+|pressure-\d+)", case_id):
        raise HTTPException(404, "未知片段。")
    package = match_package(request, int(case_id.split("-")[0]))
    try:
        value = ts.clip(package, case_id)
    except KeyError as exc:
        raise HTTPException(404, "未知片段。") from exc
    return cached_json(request, value | {"run_id": RUN, "version": ts.VERSION, "source_commit": ts.SOURCE_COMMIT})


@router.get("/files/{filename}")
def download(request: Request, filename: str):
    """Export auditable derived evidence only; no private opinions or raw JSON."""
    if filename not in EXPORTS:
        raise HTTPException(404, "不支持的下载。")
    if filename != "manifest.json":
        content = verified(request, filename)
        if filename.endswith(".csv"):
            return Response(content, media_type="text/csv", headers={"Cache-Control": "no-cache",
                "Content-Disposition": f'attachment; filename="{filename}"'})
    return FileResponse(root(request)/filename, filename=filename, headers={"Cache-Control": "no-cache"})
