"""Opt-in loopback-only access to four audited private PFF excerpts. No writes."""
from __future__ import annotations

from functools import lru_cache
import hashlib
import ipaddress
import json
import os

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse

from football_analytics import pff_network as pn
from football_analytics import receiving_space as rs
from football_analytics import pff_dynamics as pd
from football_analytics import pff_pass_audit as pa
from dataclasses import asdict

router = APIRouter(prefix="/api/football/research/pff-local", include_in_schema=False)


def enabled(request: Request) -> bool:
    """Require explicit enablement, a local host/client, and no remote origin or proxy."""
    try:
        local_client = ipaddress.ip_address(request.client.host).is_loopback
    except (ValueError, AttributeError):
        local_client = False
    origin = request.headers.get("origin")
    return (os.getenv("FOOTBALL_ANALYTICS_PFF_LOCAL") == "true" and
            not request.app.state.settings.serverless and not os.getenv("VERCEL") and
            request.url.hostname in ("localhost", "127.0.0.1", "::1") and local_client and
            not any(k in request.headers for k in ("forwarded", "x-forwarded-for", "x-forwarded-host")) and
            (not origin or origin.rstrip("/") == str(request.base_url).rstrip("/")))


def require_local(request: Request) -> None:
    """Fail closed before reading any private file."""
    if not enabled(request):
        raise HTTPException(404, "Local research module unavailable")


def load_case(request: Request, case_id: str) -> tuple[dict, str]:
    """Allow-list cases and verify frozen excerpt hashes; never expose source paths."""
    require_local(request)
    if case_id not in pn.CASE_IDS:
        raise HTTPException(404, "Unknown local case")
    root = request.app.state.settings.project_root / "outputs/pff_local_audit"
    try:
        manifest = json.loads((root/pn.RUN/"manifest.json").read_text())
        raw = (root/pn.SOURCE_RUN/"clips"/f"{case_id}.json").read_bytes()
        sha = hashlib.sha256(raw).hexdigest()
        if sha != manifest["clip_sha256"][case_id]:
            raise HTTPException(409, "Local excerpt integrity mismatch")
        return json.loads(raw), sha
    except (OSError, ValueError, KeyError) as exc:
        raise HTTPException(503, "Local audited excerpts are not ready") from exc


def response(value: dict) -> JSONResponse:
    """Never place private excerpts in a public browser/CDN cache."""
    return JSONResponse(value, headers={"Cache-Control": "private, no-store", "X-Robots-Tag": "noindex, nofollow",
                                       "Cross-Origin-Resource-Policy": "same-origin"})


def metadata(case: dict) -> dict:
    """Separate retrospective event labels from frame-local network calculations."""
    return {k: case[k] for k in ("case_id", "match_id", "event_id", "event_time", "period", "side",
                                 "actor_name", "receiver_name", "pass_outcome", "assessment", "metadata")}


@router.get("")
def catalog(request: Request) -> JSONResponse:
    """Return the same three quality candidates and retained jump counterexample."""
    cases = [metadata(load_case(request, key)[0]) for key in pn.CASE_IDS]
    return response({"run_id": pn.RUN, "source_run": pn.SOURCE_RUN, "cases": cases,
                     "read_only": True, "review_status": "pending", "public_upload": False})


@lru_cache(maxsize=8)
def calculated(raw: str, sha: str, config: pn.NetworkConfig) -> dict:
    """Bound the process-local cache and include exact content in its key."""
    case = json.loads(raw)
    return pn.build_replay(case, config) | {"case": metadata(case), "source_sha256": sha}


@router.get("/cases/{case_id}")
def replay(request: Request, case_id: str, radius: int = 15, layer: str = "raw",
           include_estimated: bool = False, centre: str = "carrier") -> JSONResponse:
    """Read one five-second excerpt, without prediction, sampling or review side effects."""
    case, sha = load_case(request, case_id)
    config = pn.NetworkConfig(radius_m=radius, layer=layer, include_estimated=include_estimated, centre_role=centre)
    try:
        config.validate()
        return response(calculated(json.dumps(case, sort_keys=True), sha, config))
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@lru_cache(maxsize=48)
def space_chunk(raw: str, sha: str, start: int, estimated: bool, cut: bool) -> dict:
    """Bound local native-frame chunks; source bytes and all options key the cache."""
    case = json.loads(raw)
    source = calculated(raw, sha, pn.NetworkConfig(include_estimated=estimated))
    frames = source["frames"][start:start+rs.CHUNK_SIZE]
    return {"version": rs.VERSION, "run_id": rs.RUN, "source_sha256": sha,
            "case_id": case["case_id"], "start": start, "total_frames": len(source["frames"]),
            "parameters": asdict(rs.SpaceConfig()), "include_cut": cut,
            "frames": [rs.space_frame(case, f, estimated, cut) for f in frames],
            "b_experiment_status": "unverified", "public_upload": False,
            "training": False, "review_status": "pending", "read_only": True}


@router.get("/cases/{case_id}/space")
def receiving_space(request: Request, case_id: str, start: int = 0,
                    include_estimated: bool = False, include_cut: bool = False) -> JSONResponse:
    """Read raw-coordinate space layers without public caching or opinion writes."""
    case, sha = load_case(request, case_id)
    if start < 0 or start >= len(case["frames"]) or start % rs.CHUNK_SIZE:
        raise HTTPException(422, "start must be an in-range multiple of 8")
    return response(space_chunk(json.dumps(case, sort_keys=True), sha, start, include_estimated, include_cut))


@lru_cache(maxsize=8)
def dynamic_readings(raw: str, sha: str, config: pn.NetworkConfig) -> dict:
    """Cache only local content-keyed diagnostics; keep both radii in one timeline."""
    return pd.build_diagnostics(json.loads(raw), config, calculated(raw, sha, config)) | {"source_sha256": sha}


@router.get("/cases/{case_id}/dynamics")
def dynamics(request: Request, case_id: str, layer: str = "raw",
             include_estimated: bool = False, centre: str = "carrier") -> JSONResponse:
    """Read past-only dynamic structure diagnostics under the existing local gate."""
    case, sha = load_case(request, case_id)
    config = pn.NetworkConfig(layer=layer, include_estimated=include_estimated, centre_role=centre)
    try:
        config.validate()
        return response(dynamic_readings(json.dumps(case, sort_keys=True), sha, config))
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@lru_cache(maxsize=8)
def pass_readings(raw: str, sha: str, config: pn.NetworkConfig) -> dict:
    """Retain content-keyed retrospective labels outside the causal frame features."""
    return pa.pass_comparison(json.loads(raw), config) | {"source_sha256": sha}


@router.get("/cases/{case_id}/pass-audit")
def pass_audit(request: Request, case_id: str, layer: str = "raw",
               include_estimated: bool = False) -> JSONResponse:
    """Compare a cached actual pass at one strict pre-event frame; never write reviews."""
    case, sha = load_case(request, case_id)
    config = pn.NetworkConfig(layer=layer, include_estimated=include_estimated)
    try:
        config.validate()
        return response(pass_readings(json.dumps(case, sort_keys=True), sha, config))
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
