"""REST endpoints for football analysis creation, results, and recalculation."""

from __future__ import annotations

import json
import hashlib
from datetime import datetime, timezone
from pathlib import Path

from fastapi import (
    APIRouter,
    BackgroundTasks,
    File,
    Form,
    Query,
    Request,
    UploadFile,
)
from fastapi.responses import (
    FileResponse,
    JSONResponse,
    PlainTextResponse,
    Response,
)

from football_analytics import (
    InteractionFieldConfig,
    SegmentFilter,
    TrackingConfig,
)

from ..schemas import ModelFeedbackRequest, RecalculateRequest
from ..cloud_seed import sample_seed_analysis_id
from ..services.analysis import AnalysisService
from ..services.sample_data import SAMPLE_ID, prepare_sample_inputs


router = APIRouter(prefix="/api/football/analyses", tags=["football analyses"])


def _service(request: Request) -> AnalysisService:
    """Return the application-scoped analysis service."""
    return request.app.state.analysis_service


def _cacheable_json(
    request: Request,
    payload: dict,
    *,
    public: bool,
) -> Response:
    """Return deterministic JSON with conditional browser/CDN caching."""
    content = json.dumps(
        payload,
        ensure_ascii=False,
        separators=(",", ":"),
        default=str,
    ).encode("utf-8")
    etag = f'"{hashlib.sha256(content).hexdigest()}"'
    cache_control = (
        "public, max-age=300, s-maxage=3600, stale-while-revalidate=86400"
        if public
        else "private, max-age=300, stale-while-revalidate=3600"
    )
    headers = {"Cache-Control": cache_control, "ETag": etag}
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers=headers)
    return Response(
        content=content,
        media_type="application/json",
        headers=headers,
    )


def _is_public_analysis(service: AnalysisService, analysis_id: str) -> bool:
    """Return whether shared caching is allowed for a packaged public sample."""
    source = str(service.get_status(analysis_id).get("source") or "")
    return source == "sample" or source.startswith("catalog:")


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
    declared_provider: str = Form(default="statsbomb"),
    declared_data_type: str = Form(default="events"),
    source_url: str | None = Form(default=None),
    source_terms: str | None = Form(default=None),
    public_distribution_allowed: bool = Form(default=False),
):
    """Upload a match or create an analysis from the pinned public sample."""
    service = _service(request)
    if sample_id and request.app.state.settings.serverless:
        return service.get_status(sample_seed_analysis_id())
    if request.app.state.settings.serverless and not request.app.state.settings.cloud_writes_enabled:
        raise RuntimeError(
            "Public upload is disabled until Cloudflare durable storage is configured."
        )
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
        if declared_provider != "statsbomb" or declared_data_type != "events":
            raise ValueError(
                "The current upload analyzer accepts StatsBomb events only. "
                "Unknown or aggregate formats are not force-mapped; use the "
                "dataset catalog or prepare a documented field mapping first."
            )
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
        inputs["provenance"] = {
            "provider": "user_upload",
            "declared_provider": declared_provider,
            "declared_data_type": declared_data_type,
            "competition": None,
            "season": None,
            "source_url": source_url or "private user-supplied file",
            "downloaded_at": datetime.now(timezone.utc).isoformat(),
            "license_or_terms": source_terms or "User declaration not provided",
            "data_level": (
                "events_and_freeze_frames"
                if "three_sixty" in inputs
                else "events"
            ),
            "historical_proxy": False,
            "public_distribution_allowed": public_distribution_allowed,
            "known_limitations": [
                "The application does not independently verify upload rights.",
                "Uploaded files remain in private local analysis storage and are not committed to Git.",
            ],
        }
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
    if request.app.state.settings.serverless:
        service.run_revision(
            analysis_id,
            segment.to_dict(),
            field_config.to_dict(),
        )
        return service.get_status(analysis_id)
    background_tasks.add_task(
        service.run_revision, analysis_id, segment.to_dict(), field_config.to_dict()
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
    service = _service(request)
    return _cacheable_json(
        request,
        service.load_result(analysis_id, revision),
        public=_is_public_analysis(service, analysis_id),
    )


@router.get("/{analysis_id}/results/summary")
def get_results_summary(
    analysis_id: str,
    request: Request,
    revision: int | None = Query(default=None, ge=1),
):
    """Get first-screen analysis data without the full event collection."""
    service = _service(request)
    return _cacheable_json(
        request,
        service.load_result_summary(analysis_id, revision),
        public=_is_public_analysis(service, analysis_id),
    )


@router.get("/{analysis_id}/results/events")
def get_result_events(
    analysis_id: str,
    request: Request,
    revision: int | None = Query(default=None, ge=1),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=250, ge=1, le=500),
):
    """Get one page of normalized events when detailed inspection needs it."""
    service = _service(request)
    return _cacheable_json(
        request,
        service.load_result_events(
            analysis_id,
            revision,
            offset=offset,
            limit=limit,
        ),
        public=_is_public_analysis(service, analysis_id),
    )


@router.get("/{analysis_id}/event-value")
def get_event_value(
    analysis_id: str,
    request: Request,
    revision: int | None = Query(default=None, ge=1),
):
    """Return versioned event-only xT results and validation provenance."""
    service = _service(request)
    return _cacheable_json(
        request,
        service.load_event_value(analysis_id, revision),
        public=_is_public_analysis(service, analysis_id),
    )


@router.get("/{analysis_id}/defensive-interaction")
def get_defensive_interaction(
    analysis_id: str,
    request: Request,
    revision: int | None = Query(default=None, ge=1),
    anchor_frame: int | None = Query(default=None, ge=0),
):
    """Return the Phase-2 Metrica defensive-interaction key sequence."""
    service = _service(request)
    return _cacheable_json(
        request,
        service.load_defensive_interaction(
            analysis_id,
            revision=revision,
            anchor_frame=anchor_frame,
        ),
        public=_is_public_analysis(service, analysis_id),
    )


@router.get("/{analysis_id}/defensive-interaction/manifest")
def get_defensive_interaction_manifest(
    analysis_id: str,
    request: Request,
    revision: int | None = Query(default=None, ge=1),
    anchor_frame: int | None = Query(default=None, ge=0),
):
    """Return compact Phase-2 metadata and immutable frame chunk links."""
    service = _service(request)
    return _cacheable_json(
        request,
        service.load_defensive_interaction_manifest(
            analysis_id,
            revision=revision,
            anchor_frame=anchor_frame,
        ),
        public=_is_public_analysis(service, analysis_id),
    )


@router.get("/{analysis_id}/defensive-interaction/chunks/{chunk_id}")
def get_defensive_interaction_chunk(
    analysis_id: str,
    chunk_id: str,
    request: Request,
    revision: int | None = Query(default=None, ge=1),
    anchor_frame: int | None = Query(default=None, ge=0),
):
    """Return one Phase-2 frame chunk without temporal resampling."""
    service = _service(request)
    return _cacheable_json(
        request,
        service.load_defensive_interaction_chunk(
            analysis_id,
            chunk_id,
            revision=revision,
            anchor_frame=anchor_frame,
        ),
        public=_is_public_analysis(service, analysis_id),
    )


@router.get("/{analysis_id}/defensive-interaction/evaluation")
def get_defensive_interaction_evaluation(
    analysis_id: str,
    request: Request,
    revision: int | None = Query(default=None, ge=1),
    anchor_frame: int | None = Query(default=None, ge=0),
):
    """Return detailed held-out evidence separately from replay frames."""
    service = _service(request)
    return _cacheable_json(
        request,
        service.load_defensive_interaction_evaluation(
            analysis_id,
            revision=revision,
            anchor_frame=anchor_frame,
        ),
        public=_is_public_analysis(service, analysis_id),
    )


@router.get("/{analysis_id}/trajectory-comparison")
def get_trajectory_comparison(
    analysis_id: str,
    request: Request,
    revision: int | None = Query(default=None, ge=1),
    anchor_frame: int | None = Query(default=None, ge=0),
    entity_type: str = Query(default="player", pattern="^(player|ball)$"),
    entity_id: str | None = Query(default=None),
    horizon_seconds: float = Query(default=1.0),
):
    """Return native-time CV/CA/Phase-2 paths and empirical radial ranges."""
    return _service(request).load_trajectory_comparison(
        analysis_id,
        revision=revision,
        anchor_frame=anchor_frame,
        entity_type=entity_type,
        entity_id=entity_id,
        horizon_seconds=horizon_seconds,
    )


@router.get("/{analysis_id}/marking-network")
def get_marking_network(
    analysis_id: str,
    request: Request,
    revision: int | None = Query(default=None, ge=1),
    anchor_frame: int | None = Query(default=None, ge=0),
):
    """Return threshold-based marking relations on the Phase-2 replay timeline."""
    return _service(request).load_marking_network(
        analysis_id,
        revision=revision,
        anchor_frame=anchor_frame,
    )


@router.get("/{analysis_id}/event-alignment")
def get_event_tracking_alignment(
    analysis_id: str,
    request: Request,
    revision: int | None = Query(default=None, ge=1),
    frame_id: int | None = Query(default=None, ge=0),
    event_id: str | None = Query(default=None),
):
    """Return auditable Metrica event-to-tracking synchronization evidence."""
    return _service(request).load_event_tracking_alignment(
        analysis_id,
        revision=revision,
        frame_id=frame_id,
        event_id=event_id,
    )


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


@router.get("/{analysis_id}/key-moments.csv")
def export_key_moments_csv(
    analysis_id: str,
    request: Request,
    revision: int | None = None,
):
    """Download scored research cards with current human-review status."""
    content = _service(request).key_moments_csv(analysis_id, revision)
    return Response(
        content=content.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": (
                'attachment; filename="key_moment_research_cards.csv"'
            )
        },
    )


@router.get("/{analysis_id}/animation")
def get_animation(
    analysis_id: str,
    request: Request,
    revision: int | None = None,
):
    """Return cached event-snapshot player positions and scalar fields."""
    return _service(request).load_animation(analysis_id, revision)


@router.get("/{analysis_id}/dense-segment")
def get_dense_segment(
    analysis_id: str,
    request: Request,
    event_id: str = Query(min_length=1, max_length=120),
    revision: int | None = Query(default=None, ge=1),
    before_seconds: float = Query(default=10.0, ge=0, le=30),
    after_seconds: float = Query(default=2.0, ge=0, le=30),
):
    """Return every observed freeze frame around one event anchor."""
    return _service(request).load_dense_segment(
        analysis_id,
        event_id,
        revision=revision,
        before_seconds=before_seconds,
        after_seconds=after_seconds,
    )


@router.get("/{analysis_id}/keyframes/{event_id}/pitch-control")
def get_keyframe_pitch_control(
    analysis_id: str,
    event_id: str,
    request: Request,
    revision: int | None = Query(default=None, ge=1),
    model_version: str = Query(default="v2", pattern="^(v1|v2)$"),
    impute_missing: bool = Query(default=False),
):
    """Return one full-resolution observed key-frame control calculation."""
    return _service(request).load_keyframe_pitch_control(
        analysis_id,
        event_id,
        revision=revision,
        model_version=model_version,
        impute_missing=impute_missing,
    )


@router.post("/{analysis_id}/tracking")
async def upload_tracking(
    analysis_id: str,
    request: Request,
    tracking_file: UploadFile = File(...),
    revision: int | None = Form(default=None),
    interpolate_short_gaps: bool = Form(default=False),
    max_interpolation_gap_seconds: float = Form(default=0.12),
    max_gap_seconds: float = Form(default=0.20),
    smoothing_window: int = Form(default=3),
    max_speed_mps: float = Form(default=12.0),
    chunk_duration_seconds: float = Form(default=10.0),
):
    """Upload, validate, and chunk a continuous tracking CSV."""
    service = _service(request)
    if request.app.state.settings.serverless and not request.app.state.settings.cloud_writes_enabled:
        raise RuntimeError(
            "Tracking upload is disabled until Cloudflare durable storage is configured."
        )
    record = service.repository.get(analysis_id)
    if record is None:
        raise KeyError(f"Unknown analysis_id: {analysis_id}")
    selected_revision = revision or int(record.latest_revision)
    if selected_revision <= 0:
        raise RuntimeError("Analysis has no completed revision.")
    destination = service.storage.tracking_source_path(
        analysis_id,
        selected_revision,
    )
    pending = destination.with_name("source.pending.csv")
    await _save_csv_upload(tracking_file, pending)
    try:
        manifest = service.ingest_tracking(
            analysis_id,
            TrackingConfig(
                interpolate_short_gaps=interpolate_short_gaps,
                max_interpolation_gap_seconds=max_interpolation_gap_seconds,
                max_gap_seconds=max_gap_seconds,
                smoothing_window=smoothing_window,
                max_speed_mps=max_speed_mps,
            ),
            revision=selected_revision,
            chunk_duration_seconds=chunk_duration_seconds,
            source_path=pending,
        )
    except Exception:
        pending.unlink(missing_ok=True)
        raise
    return {
        "analysis_id": analysis_id,
        "revision": selected_revision,
        "status": "completed",
        "data_mode": "continuous_tracking",
        "quality": manifest["quality"],
        "manifest_url": (
            f"/api/football/analyses/{analysis_id}/animation/manifest"
            f"?revision={selected_revision}"
        ),
    }


@router.get("/{analysis_id}/tracking/quality")
def get_tracking_quality(
    analysis_id: str,
    request: Request,
    revision: int | None = None,
):
    """Return continuous-tracking quality and capability evidence."""
    return _service(request).load_tracking_quality(analysis_id, revision)


@router.get("/{analysis_id}/animation/manifest")
def get_animation_manifest(
    analysis_id: str,
    request: Request,
    revision: int | None = None,
):
    """Return the lightweight chunk and capability manifest."""
    return _service(request).load_animation_manifest(analysis_id, revision)


@router.get("/{analysis_id}/animation/chunks/{chunk_id}")
def get_animation_chunk(
    analysis_id: str,
    chunk_id: str,
    request: Request,
    revision: int | None = None,
    impute_missing: bool = Query(default=False),
):
    """Return one allow-listed animation chunk.

    ``impute_missing=true`` applies display-layer missing-player imputation
    to event-snapshot chunks only; the stored revision chunk is unchanged.
    """
    return _service(request).load_animation_chunk(
        analysis_id,
        chunk_id,
        revision,
        impute_missing=impute_missing,
    )


@router.post("/{analysis_id}/model-feedback", status_code=201)
def create_model_feedback(
    analysis_id: str,
    payload: ModelFeedbackRequest,
    request: Request,
):
    """Save one coach or researcher review of a selected frame or interval."""
    if request.app.state.settings.serverless and not request.app.state.settings.cloud_writes_enabled:
        raise RuntimeError(
            "Model feedback persistence requires configured Cloudflare storage."
        )
    return _service(request).create_model_feedback(
        analysis_id,
        payload.model_dump(),
    )


@router.get("/{analysis_id}/model-feedback")
def list_model_feedback(
    analysis_id: str,
    request: Request,
    revision: int | None = None,
):
    """List human model reviews without claiming scientific validation."""
    return {
        "analysis_id": analysis_id,
        "revision": revision,
        "feedback": _service(request).list_model_feedback(
            analysis_id,
            revision,
        ),
        "interpretation_boundary": (
            "Feedback is qualitative review evidence, not automatic model validation."
        ),
    }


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
    if request.app.state.settings.serverless and not request.app.state.settings.cloud_writes_enabled:
        raise RuntimeError(
            "Recalculation persistence requires configured Cloudflare storage."
        )
    record = service.repository.get(analysis_id)
    if record is None:
        raise KeyError(f"Unknown analysis_id: {analysis_id}")
    segment = {
        key: value
        for key, value in dict(record.segment_json).items()
        if key in SegmentFilter.__dataclass_fields__
    }
    model = dict(record.model_params_json)
    if payload.segment is not None:
        segment.update(payload.segment.model_dump(exclude_none=True))
    if payload.interaction_field is not None:
        model.update(payload.interaction_field.model_dump(exclude_none=True))
    SegmentFilter(**segment).validate()
    InteractionFieldConfig(**model).validate()
    status = service.queue_recalculation(analysis_id)
    if request.app.state.settings.serverless:
        service.restore_cloud_inputs(analysis_id)
        service.run_revision(analysis_id, segment, model)
        return service.get_status(analysis_id)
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


async def _save_csv_upload(upload: UploadFile, destination: Path) -> Path:
    """Save one UTF-8 tracking CSV under a controlled revision path."""
    if upload.filename and not upload.filename.lower().endswith(".csv"):
        raise ValueError(f"{upload.filename}: only CSV tracking files are supported.")
    content = await upload.read()
    if len(content) > 100 * 1024 * 1024:
        raise ValueError(
            f"{upload.filename or destination.name}: file exceeds 100 MB."
        )
    try:
        content.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError(
            f"{upload.filename or destination.name}: tracking CSV must be UTF-8."
        ) from exc
    temporary = destination.with_suffix(destination.suffix + ".tmp")
    temporary.parent.mkdir(parents=True, exist_ok=True)
    temporary.write_bytes(content)
    temporary.replace(destination)
    return destination
