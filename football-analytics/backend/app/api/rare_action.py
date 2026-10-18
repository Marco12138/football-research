"""Read-only diagnostics with immutable hashes and explicit future reveal."""
from __future__ import annotations
import hashlib
import json
import re
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
from football_analytics.rare_action import RUN
from .target_dynamics import cached_json

router = APIRouter(prefix="/api/football/research/rare-actions", tags=["rare action diagnostics"])
EXPORTS = {"protocol.md", "external_inventory.csv", "label_audit.csv", "decision_diagnostics.csv",
           "training_diagnostics.csv", "external_evaluation.csv", "external_alignment.csv", "case_manifest.csv", "manifest.json"}


def artifact(request: Request, name: str) -> bytes:
    """Serve only completed immutable artifacts, never private logs or training inputs."""
    root = request.app.state.settings.project_root/"outputs/rare_action"/RUN
    try:
        manifest = json.loads((root/"manifest.json").read_text())
        if manifest["status"] != "completed": raise HTTPException(503, "Research incomplete")
        raw = (root/name).read_bytes()
        if name != "manifest.json" and hashlib.sha256(raw).hexdigest() != manifest["files"].get(name):
            raise HTTPException(409, "Artifact hash mismatch")
        return raw
    except (OSError, ValueError, KeyError) as exc:
        raise HTTPException(404, "Research artifact unavailable") from exc


@router.get("")
def summary(request: Request):
    """Retain all diagnostic outcomes; hide outcome-selected case strata until reveal."""
    value = json.loads(artifact(request, "summary.json"))
    value["cases"] = [{k: v for k, v in c.items() if k != "group"} | {"group": "diagnostic", "status": "ready"} for c in value["cases"]]
    return cached_json(request, value)


def case(request: Request, case_id: str) -> dict:
    """Validate UUIDs before reading any file."""
    if not re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", case_id):
        raise HTTPException(404, "Unknown case")
    return json.loads(artifact(request, f"cases/{case_id}.json"))


@router.get("/cases/{case_id}")
def origin(request: Request, case_id: str):
    """Publish origin geometry, not future actions or diagnostic group identity."""
    value = case(request, case_id); value.pop("reveal")
    value["class_order"] = ["forward_pass", "other_pass", "shot_or_dribble", "no_recorded_target"]
    return cached_json(request, value)


@router.get("/cases/{case_id}/reveal")
def reveal(request: Request, case_id: str):
    """Reveal actual event evidence without recording a personal judgment."""
    return cached_json(request, case(request, case_id)["reveal"])


@router.get("/files/{name}")
def export(request: Request, name: str):
    """Export derived diagnostics only."""
    if name not in EXPORTS: raise HTTPException(404, "Export not public")
    return Response(artifact(request, name), media_type="text/csv" if name.endswith(".csv") else "text/plain",
                    headers={"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-cache"})
