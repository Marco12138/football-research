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
from football_analytics import team_context as tc
from football_analytics import league_events as le
from football_analytics import season_peers as sp
from football_analytics import cross_season as cs
from football_analytics import source_readiness as sr
from football_analytics import season_continuity as sc
from .target_dynamics import cached_json
from .event_geometry import router as event_geometry_router

router = APIRouter(prefix="/api/football/research/team-style", tags=["team style"])
router.include_router(event_geometry_router)
RUN = "20261018-leverkusen-style-v1a"
EXPORTS = {"report.md", "protocol.md", "manifest.json", "sources.json", "execution_freeze.json",
           "protocol_addendum.md", "match_metrics.csv", "stability.csv", "rolling_prior.csv", "episodes.csv", "data_quality.csv", "evidence_manifest.csv"}
CONTEXT_EXPORTS = {"report.md", "protocol.md", "manifest.json", "execution_freeze.json",
    "league_comparison.csv", "prematch_strength.csv", "cross_source_audit.csv", "context_standardization.csv",
    "context_cells.csv", "feature_cases.csv", "selection_audit.csv"}


def continuity_artifact(request: Request, filename: str) -> bytes:
    """Read immutable result records with a hash-checked compressed fallback."""
    root = request.app.state.settings.project_root
    directory = root/"outputs/team_style"/sc.RUN
    try:
        manifest = json.loads((directory/"manifest.json").read_text())
        if manifest["run_id"] != sc.RUN or manifest["status"] != "completed":
            raise HTTPException(503, "Season continuity is incomplete")
        path = directory/filename
        raw = path.read_bytes() if path.exists() else gzip.decompress(
            (root/"data/processed/team_style_exports"/sc.RUN/(filename+".gz")).read_bytes())
        if filename != "manifest.json" and hashlib.sha256(raw).hexdigest() != manifest["files"].get(filename):
            raise HTTPException(409, "Season continuity hash mismatch")
        return raw
    except (OSError, ValueError, KeyError, EOFError) as exc:
        raise HTTPException(404, "Season continuity unavailable") from exc


@router.get("/continuity")
def season_continuity(request: Request):
    """Expose three result seasons without implying event or tracking coverage."""
    return cached_json(request, json.loads(continuity_artifact(request, "summary.json")))


@router.get("/continuity/files/{filename}")
def season_continuity_export(request: Request, filename: str):
    """Export only derived result tables, permission receipts and bilingual reports."""
    if filename not in {"report.md", "report.en.md", "protocol.md", "manifest.json", "config.json",
                        "execution_freeze.json", "sources.json", "match_records.csv", "league_matches.csv",
                        "league_summary.csv", "field_coverage.csv", "legacy_links.csv", "failures.csv"}:
        raise HTTPException(404, "Unsupported continuity export")
    return Response(continuity_artifact(request, filename), media_type="text/csv" if filename.endswith(".csv") else "text/plain",
                    headers={"Cache-Control": "no-cache", "Content-Disposition": f'attachment; filename="{filename}"'})


def readiness_artifact(request: Request, filename: str) -> bytes:
    """Serve hash-bound admission evidence, never raw supplier responses."""
    directory = request.app.state.settings.project_root/"outputs/team_style"/sr.RUN
    try:
        manifest = json.loads((directory/"manifest.json").read_text())
        if manifest["run_id"] != sr.RUN or manifest["status"] != "completed":
            raise HTTPException(503, "Source audit is not complete")
        path = directory/filename
        raw = path.read_bytes() if path.exists() else gzip.decompress(
            (request.app.state.settings.project_root/"data/processed/team_style_exports"/sr.RUN/(filename+".gz")).read_bytes())
        if filename != "manifest.json" and hashlib.sha256(raw).hexdigest() != manifest["files"].get(filename):
            raise HTTPException(409, "Source audit hash mismatch")
        return raw
    except (OSError, ValueError, KeyError, EOFError) as exc:
        raise HTTPException(404, "Source audit unavailable") from exc


@router.get("/source-readiness")
def source_readiness(request: Request):
    """Distinguish completed source search from blocked statistical validation."""
    return cached_json(request, json.loads(readiness_artifact(request, "summary.json")))


@router.get("/source-readiness/files/{filename}")
def source_readiness_export(request: Request, filename: str):
    """Download only the public metadata audit and additive admission document."""
    if filename not in {"report.md", "report.en.md", "protocol.md", "admission.csv", "coverage.csv",
                        "failures.csv", "source_receipts.json", "execution_record.json", "manifest.json"}:
        raise HTTPException(404, "Unsupported source audit export")
    return Response(readiness_artifact(request, filename), media_type="text/csv" if filename.endswith(".csv") else "text/plain",
                    headers={"Cache-Control":"no-cache", "Content-Disposition":f'attachment; filename="{filename}"'})


def cross_artifact(request: Request, filename: str) -> bytes:
    """Verify the fixed new batch without falling back to older or raw data."""
    directory = request.app.state.settings.project_root/"outputs/team_style"/cs.RUN
    try:
        manifest = json.loads((directory/"manifest.json").read_text())
        if manifest["run_id"] != cs.RUN or manifest["status"] != "completed":
            raise HTTPException(503, "Historical comparison has not completed")
        if filename == "manifest.json":
            return (directory/filename).read_bytes()
        path = directory/filename
        raw = path.read_bytes() if path.exists() else gzip.decompress(
            (request.app.state.settings.project_root/"data/processed/team_style_exports"/cs.RUN/(filename+".gz")).read_bytes())
        if hashlib.sha256(raw).hexdigest() != manifest["files"].get(filename):
            raise HTTPException(409, "Historical artifact hash mismatch")
        return raw
    except (OSError, ValueError, KeyError, EOFError) as exc:
        raise HTTPException(404, "Historical artifact unavailable") from exc


@router.get("/cross-season")
def cross_season_summary(request: Request):
    """Distinguish completed team-only comparison from blocked distinctiveness."""
    return cached_json(request, json.loads(cross_artifact(request, "summary.json")))


@router.get("/cross-season/cases/{case_id}")
def cross_season_case(request: Request, case_id: str):
    """Return one predefined native-event example, never an inferred trajectory."""
    cases = json.loads(cross_artifact(request, "cases.json"))
    if case_id not in cases:
        raise HTTPException(404, "Unknown historical case")
    return cached_json(request, cases[case_id])


@router.get("/cross-season/files/{filename}")
def cross_season_export(request: Request, filename: str):
    """Export derived audits only; exclude raw inputs and private reviews."""
    if filename not in {"report.md", "report.en.md", "protocol.md", "manifest.json", "execution_freeze.json",
                        "comparisons.csv", "support.csv", "prematch_strength.csv", "quality.csv",
                        "case_selection.csv", "match_reconciliation.csv", "source_inventory.json", "failures.csv"}:
        raise HTTPException(404, "Unsupported historical export")
    return Response(cross_artifact(request, filename), media_type="text/csv" if filename.endswith(".csv") else "text/plain",
                    headers={"Cache-Control": "no-cache", "Content-Disposition": f'attachment; filename="{filename}"'})


def peer_artifact(request: Request, filename: str) -> bytes:
    """Verify additive derived peer results; never expose raw input or reviews."""
    base = request.app.state.settings.project_root
    directory = base/"outputs/team_style"/sp.RUN
    try:
        manifest = json.loads((directory/"manifest.json").read_text())
        if manifest["run_id"] != sp.RUN or manifest["status"] != "completed":
            raise HTTPException(503, "Peer comparison is not complete")
        if filename == "manifest.json":
            return (directory/filename).read_bytes()
        path = directory/filename
        raw = path.read_bytes() if path.exists() else gzip.decompress(
            (base/"data/processed/team_style_exports"/sp.RUN/(filename+".gz")).read_bytes())
        if hashlib.sha256(raw).hexdigest() != manifest["files"].get(filename):
            raise HTTPException(409, "Peer artifact hash mismatch")
        return raw
    except (OSError, ValueError, KeyError, EOFError) as exc:
        raise HTTPException(404, "Peer artifact unavailable") from exc


@router.get("/season-peers")
def season_peers(request: Request):
    """Return point differences, support and uncertainty as separate evidence."""
    return cached_json(request, json.loads(peer_artifact(request, "summary.json")))


@router.get("/season-peers/files/{filename}")
def season_peer_export(request: Request, filename: str):
    """Allowlist only aggregate audits and the bilingual additive report."""
    if filename not in {"report.md", "report.en.md", "protocol.md", "manifest.json", "execution_freeze.json",
                        "comparisons.csv", "support.csv", "eligibility.csv", "balance.csv", "synthetic_interval_audit.csv"}:
        raise HTTPException(404, "Unsupported derived export")
    return Response(peer_artifact(request, filename), media_type="text/csv" if filename.endswith(".csv") else "text/plain",
                    headers={"Cache-Control": "no-cache", "Content-Disposition": f'attachment; filename="{filename}"'})


def league_artifact(request: Request, filename: str) -> bytes:
    """Verify derived aggregate insights; no raw IMPECT records are served."""
    base = request.app.state.settings.project_root
    directory = base/"outputs/team_style"/le.RUN
    try:
        manifest = json.loads((directory/"manifest.json").read_text())
        if manifest["status"] != "completed" or manifest["run_id"] != le.RUN:
            raise HTTPException(503, "全联赛事件审计尚未完成。")
        if filename == "manifest.json":
            return (directory/filename).read_bytes()
        path = directory/filename
        raw = path.read_bytes() if path.exists() else gzip.decompress(
            (base/"data/processed/team_style_exports"/le.RUN/(filename+".gz")).read_bytes())
        if hashlib.sha256(raw).hexdigest() != manifest["files"].get(filename):
            raise HTTPException(409, "全联赛统计校验不一致。")
        return raw
    except (OSError, ValueError, KeyError, EOFError) as exc:
        raise HTTPException(404, "该研究产物不存在。") from exc


@router.get("/league-events")
def league_events_summary(request: Request):
    """Return source-isolated descriptive comparisons and the evidence bridge status."""
    return cached_json(request, json.loads(league_artifact(request, "summary.json")))


@router.get("/league-events/files/{filename}")
def league_events_export(request: Request, filename: str):
    """Allow only derived aggregate exports, never supplier event payloads."""
    if filename not in {"league_features.csv", "comparisons.csv", "report.md", "protocol.md", "manifest.json"}:
        raise HTTPException(404, "仅开放衍生统计；不提供供应商原始数据。")
    return Response(league_artifact(request, filename), media_type="text/csv" if filename.endswith(".csv") else "text/plain",
        headers={"Cache-Control": "no-cache", "Content-Disposition": f'attachment; filename="{filename}"'})


def context_artifact(request: Request, filename: str) -> bytes:
    """Serve only the explicit additive context release and verify content hashes."""
    base = request.app.state.settings.project_root
    directory = Path(os.getenv("FOOTBALL_TEAM_CONTEXT_DIR", str(base/"outputs/team_style"/tc.RUN)))
    try:
        manifest = json.loads((directory/"manifest.json").read_text())
        if manifest["status"] != "completed" or manifest["run_id"] != tc.RUN:
            raise HTTPException(503, "情境比较尚未完成。")
        if filename == "manifest.json":
            return (directory/filename).read_bytes()
        path = directory/filename
        raw = path.read_bytes() if path.exists() else gzip.decompress(
            (base/"data/processed/team_style_exports"/tc.RUN/(filename+".gz")).read_bytes())
        if hashlib.sha256(raw).hexdigest() != manifest["files"].get(filename):
            raise HTTPException(409, "情境比较校验不一致，暂停展示。")
        return raw
    except (OSError, ValueError, KeyError, EOFError) as exc:
        raise HTTPException(404, "情境比较产物不存在。") from exc


@router.get("/context")
def context_summary(request: Request):
    """Separate full-league match totals from team-only event comparisons."""
    return cached_json(request, json.loads(context_artifact(request, "summary.json")))


@router.get("/context/cases/{case_id}")
def feature_case(request: Request, case_id: str):
    """Resolve only frozen per-feature cases to unchanged native event records."""
    cases = json.loads(context_artifact(request, "cases.json"))
    if case_id not in cases:
        raise HTTPException(404, "未知特征片段。")
    item = cases[case_id]
    package = match_package(request, item["match"]["match_id"])
    events = [e for e in package["events"] if e["period"] == item["period"]
              and item["index"] <= e["index"] <= item["end_index"]]
    if len(events) != item["event_count"] or not set(item["focus_ids"]) <= {e["event_id"] for e in events}:
        raise HTTPException(409, "片段事件与冻结清单不符。")
    return cached_json(request, {"run_id": tc.RUN, "version": tc.VERSION, "source_commit": ts.SOURCE_COMMIT,
        "match": package["match"], "case": item, "events": events, "data_mode": "event_sequence",
        "is_interpolated": False, "limitation": item["limitation"]})


@router.get("/context/files/{filename}")
def context_download(request: Request, filename: str):
    """Export derived context tables, never raw uploads or personal opinions."""
    if filename not in CONTEXT_EXPORTS:
        raise HTTPException(404, "不支持的下载。")
    return Response(context_artifact(request, filename), media_type="text/csv" if filename.endswith(".csv") else "text/plain",
        headers={"Cache-Control": "no-cache", "Content-Disposition": f'attachment; filename="{filename}"'})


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
