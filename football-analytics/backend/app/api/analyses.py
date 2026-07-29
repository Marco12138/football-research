"""REST endpoints for football analysis creation, results, and recalculation."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi import (
    APIRouter,
    BackgroundTasks,
    File,
    Form,
    Request,
    UploadFile,
)
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse

from football_analytics import InteractionFieldConfig, SegmentFilter

from ..schemas import RecalculateRequest
from ..services.analysis import AnalysisService
from ..services.sample_data import SAMPLE_ID, prepare_sample_inputs


router = APIRouter(prefix="/api/football/analyses", tags=["football analyses"])


def _service(request: Request) -> AnalysisService:
    """Return the application-scoped analysis service."""
    return request.app.state.analysis_service


@router.get("")
def list_analyses(request: Request):
    """List recent analysis tasks for history and external clients."""
    return {"analyses": _service(request).list_statuses()}


@router.post("", status_code=202)
async def create_analysis(
    request: Request,
    background_tasks: BackgroundTasks,
    events_file: UploadFile | None = File(default=None),
    matches_file: UploadFile | None = File(default=None),
    lineups_file: UploadFile | None = File(default=None),
    three_sixty_file: UploadFile | None = File(default=None),
    sample_id: str | None = Form(default=None),
    match_id: int | None = Form(default=None),
    preset: str = Form(default="full_match"),
    start_second: float | None = Form(default=None),
    end_second: float | None = Form(default=None),
    possession_id: int | None = Form(default=None),
):
    """Upload a match or create an analysis from the pinned public sample."""
    service = _service(request)
    analysis_id = service.new_analysis_id()
    input_dir = service.storage.input_dir(analysis_id)
    segment = SegmentFilter(
        preset=preset,
        start_second=start_second,
        end_second=end_second,
        possession_id=possession_id,
    )
    segment.validate()
    field_config = InteractionFieldConfig()

    if sample_id:
        if sample_id != SAMPLE_ID:
            raise ValueError(f"Unknown sample_id: {sample_id}")
        inputs = prepare_sample_inputs(request.app.state.settings, input_dir)
        source = "sample"
    else:
        if events_file is None:
            raise ValueError("events_file is required when sample_id is not supplied.")
        inputs = {
            "events": str(
                await _save_json_upload(events_file, input_dir / "events.json")
            )
        }
        optional_uploads = {
            "matches": (matches_file, input_dir / "matches.json"),
            "lineups": (lineups_file, input_dir / "lineups.json"),
            "three_sixty": (
                three_sixty_file,
                input_dir / "three-sixty.json",
            ),
        }
        for key, (upload, destination) in optional_uploads.items():
            if upload is not None:
                inputs[key] = str(await _save_json_upload(upload, destination))
        source = "upload"
    if match_id is not None:
        inputs["match_id"] = match_id

    status = service.create_record(
        analysis_id,
        source,
        inputs,
        segment,
        field_config,
    )
    if match_id is not None:
        status["requested_match_id"] = match_id
    background_tasks.add_task(
        service.run_revision,
        analysis_id,
        segment.to_dict(),
        field_config.to_dict(),
    )
    return status


@router.get("/{analysis_id}")
def get_analysis(analysis_id: str, request: Request):
    """Get task status and current metadata."""
    return _service(request).get_status(analysis_id)


@router.get("/{analysis_id}/results")
def get_results(
    analysis_id: str,
    request: Request,
    revision: int | None = None,
):
    """Get structured metrics, visualizations, and Interaction Field arrays."""
    return _service(request).load_result(analysis_id, revision)


@router.get("/{analysis_id}/report")
def get_report(
    analysis_id: str,
    request: Request,
    format: str = "markdown",
    revision: int | None = None,
):
    """Get the Markdown report or a structured report envelope."""
    service = _service(request)
    path = service.report_path(analysis_id, revision)
    text = path.read_text(encoding="utf-8")
    if format == "markdown":
        return PlainTextResponse(text, media_type="text/markdown; charset=utf-8")
    if format == "json":
        result = service.load_result(analysis_id, revision)
        return {
            "analysis_id": analysis_id,
            "revision": result["revision"],
            "summary": result["summary"],
            "limitations": result["limitations"],
            "markdown": text,
        }
    raise ValueError("format must be markdown or json.")


@router.get("/{analysis_id}/figures/{filename}")
def get_figure(
    analysis_id: str,
    filename: str,
    request: Request,
    revision: int | None = None,
):
    """Return an allow-listed PNG from one completed revision."""
    path = _service(request).figure_path(analysis_id, filename, revision)
    return FileResponse(path, media_type="image/png", filename=filename)


@router.post("/{analysis_id}/recalculate", status_code=202)
def recalculate(
    analysis_id: str,
    payload: RecalculateRequest,
    request: Request,
    background_tasks: BackgroundTasks,
):
    """Create a new immutable revision with merged filter/model parameters."""
    service = _service(request)
    record = service.repository.get(analysis_id)
    if record is None:
        raise KeyError(f"Unknown analysis_id: {analysis_id}")
    segment = dict(record.segment_json)
    model = dict(record.model_params_json)
    if payload.segment is not None:
        segment.update(payload.segment.model_dump(exclude_none=True))
    if payload.interaction_field is not None:
        model.update(payload.interaction_field.model_dump(exclude_none=True))
    SegmentFilter(**segment).validate()
    InteractionFieldConfig(**model).validate()
    status = service.queue_recalculation(analysis_id)
    background_tasks.add_task(service.run_revision, analysis_id, segment, model)
    return status


async def _save_json_upload(upload: UploadFile, destination: Path) -> Path:
    """Validate one uploaded JSON file and save it under a controlled name."""
    if upload.filename and not upload.filename.lower().endswith(".json"):
        raise ValueError(f"{upload.filename}: only JSON files are supported.")
    content = await upload.read()
    if len(content) > 50 * 1024 * 1024:
        raise ValueError(f"{upload.filename or destination.name}: file exceeds 50 MB.")
    try:
        json.loads(content.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"{upload.filename or destination.name}: invalid JSON.") from exc
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + ".tmp")
    temporary.write_bytes(content)
    temporary.replace(destination)
    return destination
