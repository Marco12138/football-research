"""Read-only paired prediction evidence; future labels require an explicit reveal."""
from __future__ import annotations
import gzip
import csv
import io
import hashlib
import json
import re
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
from football_analytics.event_geometry import RUN, CLASSES
from .target_dynamics import cached_json

router = APIRouter(prefix="/bridge", tags=["event geometry"])
EXPORTS = {"report.md", "protocol.md", "amendment.md", "manifest.json", "inventory.csv",
           "alignment.csv", "evaluation.csv", "calibration.csv", "case_manifest.csv",
           "eligibility.json", "sample_freeze.json", "failures.json"}


def artifact(request: Request, filename: str) -> bytes:
    """Read exact immutable bytes; a content change invalidates every cached response."""
    base = request.app.state.settings.project_root
    directory = base/"outputs/event_geometry"/RUN
    try:
        manifest = json.loads((directory/"manifest.json").read_text())
        if manifest["status"] != "completed" or manifest["run_id"] != RUN:
            raise HTTPException(503, "实验尚未完成。")
        if filename == "manifest.json":
            return (directory/filename).read_bytes()
        if filename not in manifest["files"]:
            raise HTTPException(404, "未知研究产物。")
        path = directory/filename
        raw = path.read_bytes() if path.exists() else gzip.decompress(
            (base/"data/processed/event_geometry_exports"/RUN/(filename+".gz")).read_bytes())
        if hashlib.sha256(raw).hexdigest() != manifest["files"][filename]:
            raise HTTPException(409, "研究产物哈希不一致，暂停展示。")
        return raw
    except (OSError, ValueError, KeyError, EOFError) as exc:
        raise HTTPException(404, "研究产物暂不可用。") from exc


def read_case(request: Request, case_id: str) -> dict:
    """Whitelist canonical event IDs; never accept a path supplied by the client."""
    if not re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", case_id):
        raise HTTPException(404, "未知片段。")
    return json.loads(artifact(request, "cases/"+case_id+".json"))


@router.get("")
def summary(request: Request):
    """Serve aggregate results without selected examples' future labels."""
    value = json.loads(artifact(request, "summary.json"))
    value["class_order"] = list(CLASSES)
    evaluations = list(csv.DictReader(io.StringIO(artifact(request, "evaluation.csv").decode("utf-8-sig"))))
    diagnostics = []
    for scheme in ("leave_match_out", "forward_time"):
        for arm in ("events", "events_geometry"):
            rows = [r for r in evaluations if r["scheme"] == scheme and r["arm"] == arm]
            matrix = [[sum(json.loads(r["confusion"])[i][j] for r in rows) for j in range(4)] for i in range(4)]
            diagnostics.append({"scheme": scheme, "arm": arm, "confusion": matrix,
                                "recall": [matrix[i][i]/sum(matrix[i]) if sum(matrix[i]) else None for i in range(4)],
                                "aggregation": "pooled_rows_descriptive_not_primary_match_weighted"})
    value["class_diagnostics"] = diagnostics
    value["cases"] = [{k:v for k,v in c.items() if k not in {"label", "difference"}} for c in value["cases"]]
    return cached_json(request, value)


@router.get("/cases/{case_id}")
def origin(request: Request, case_id: str):
    """Expose the origin snapshot and frozen out-of-fold probabilities only."""
    value = read_case(request, case_id)
    value.pop("reveal")
    value["class_order"] = list(CLASSES)
    return cached_json(request, value)


@router.get("/cases/{case_id}/reveal")
def reveal(request: Request, case_id: str):
    """Return explicitly requested retrospective evidence, with no opinion writes."""
    value = read_case(request, case_id)
    return cached_json(request, {"case_id": case_id, "run_id": RUN, **value["reveal"]})


@router.get("/files/{filename}")
def export(request: Request, filename: str):
    """Download derived tables and definitions, not raw files or personal records."""
    if filename not in EXPORTS:
        raise HTTPException(404, "不开放该文件。")
    return Response(artifact(request, filename), media_type="text/csv" if filename.endswith(".csv") else "text/plain",
                    headers={"Cache-Control": "no-cache", "Content-Disposition": f'attachment; filename="{filename}"'})
