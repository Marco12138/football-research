"""FastAPI entrypoint for the Football Interaction Analytics Platform."""

from __future__ import annotations

from fastapi import FastAPI, Request, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from football_analytics.providers import DATASET_CATALOG

from .api import datasets_router, evaluation_router, router as analyses_router
from .api.research_diagnostics import router as diagnostics_router
from .api.target_dynamics import router as target_dynamics_router
from .api.target_diagnostics import router as target_diagnostics_router
from .api.temporal_response import router as temporal_response_router
from .api.residual_diagnostics import router as residual_diagnostics_router
from .api.clock_audit import router as clock_audit_router
from .api.wide_pressure import router as wide_pressure_router
from .api.pressing_lab import router as pressing_lab_router
from .api.lane_evidence import router as lane_evidence_router
from .api.player_view import router as player_view_router
from .api.decision_game import router as decision_game_router
from .api.team_style import router as team_style_router
from .api.rare_action import router as rare_action_router
from .api.report_translations import router as report_translations_router
from .api.pff_local import router as pff_local_router, enabled as pff_local_enabled, require_local as require_pff_local
from .build_info import APP_VERSION, collect_build_info
from .database import create_database
from .cloud_seed import SEED_ANALYSES, bootstrap_cloud_seed
from .cloud_persistence import CloudPersistenceClient
from .i18n import bootstrap_payload, request_lang, translate
from .repositories import AnalysisRepository
from .services import AnalysisService
from .settings import Settings


settings = Settings.from_environment()
settings.ensure_directories()
_, session_factory = create_database(settings.database_url)
cloud_persistence = (
    CloudPersistenceClient(
        settings.cloud_gateway_url,
        settings.cloud_gateway_token,
    )
    if settings.serverless and settings.cloud_writes_enabled
    else None
)
repository = AnalysisRepository(session_factory, cloud=cloud_persistence)
bootstrap_cloud_seed(settings, repository)
analysis_service = AnalysisService(settings, repository, cloud=cloud_persistence)
build_info = collect_build_info(settings.project_root)

app = FastAPI(
    title="Football Interaction Analytics Platform",
    version=APP_VERSION,
    description=(
        "Event-data analysis, football visualizations, and an experimental "
        "scalar Interaction Field exposed through a stable analysis_id API."
    ),
)
app.state.settings = settings
app.state.analysis_service = analysis_service
app.state.build_info = build_info
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(GZipMiddleware, minimum_size=1000, compresslevel=5)
app.include_router(analyses_router)
app.include_router(datasets_router)
app.include_router(evaluation_router)
app.include_router(diagnostics_router)
app.include_router(target_dynamics_router)
app.include_router(target_diagnostics_router)
app.include_router(temporal_response_router)
app.include_router(residual_diagnostics_router)
app.include_router(clock_audit_router)
app.include_router(wide_pressure_router)
app.include_router(pressing_lab_router)
app.include_router(lane_evidence_router)
app.include_router(player_view_router)
app.include_router(decision_game_router)
app.include_router(team_style_router)
app.include_router(rare_action_router)
app.include_router(report_translations_router)
app.include_router(pff_local_router)

frontend_root = settings.project_root / "frontend"
templates = Jinja2Templates(directory=str(frontend_root / "templates"))
app.mount(
    "/static",
    StaticFiles(directory=str(frontend_root / "static")),
    name="static",
)


@app.get("/api/football/version")
def version_info():
    """Return machine-readable runtime code provenance."""
    return build_info


def render_page(request: Request, name: str, **context):
    """Render a page template with the shared bilingual UI context."""
    lang = request_lang(request)
    return templates.TemplateResponse(
        request=request,
        name=name,
        context={
            "lang": lang,
            "t": lambda key, **params: translate(lang, key, **params),
            "i18n_payload": bootstrap_payload(),
            "deployment": {
                "serverless": settings.serverless,
                "cloud_storage_backend": settings.cloud_storage_backend,
                "cloud_writes_enabled": settings.cloud_writes_enabled,
            },
            "build_info": build_info,
            "decision_game_available": True,
            "pff_local_available": pff_local_enabled(request),
            **context,
        },
    )


@app.get("/research/pff-local", response_class=HTMLResponse, include_in_schema=False)
def pff_local_page(request: Request):
    """Render the opt-in private excerpt workspace on loopback only."""
    require_pff_local(request)
    response = render_page(request, "pff_local.html")
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["X-Robots-Tag"] = "noindex, nofollow"
    response.headers["Cross-Origin-Resource-Policy"] = "same-origin"
    return response


@app.get("/", response_class=HTMLResponse)
def home_page(request: Request):
    """Render the analysis workspace home page."""
    return render_page(
        request,
        "home.html",
        sample_id="leverkusen-dortmund-3895158",
    )


@app.get("/upload", response_class=HTMLResponse)
def upload_page(request: Request):
    """Render the StatsBomb upload workflow."""
    return render_page(
        request,
        "upload.html",
        quick_statsbomb_matches=[
            item.to_dict(settings.project_root)
            for item in DATASET_CATALOG
            if item.dataset_id.startswith("statsbomb-bundesliga-2023-24-")
        ],
    )


CAPABILITY_LABEL_KEYS = [
    "results", "aggregate_statistics", "events", "lineups", "freeze_frames",
    "continuous_tracking", "player_names", "ball", "ball_tracking",
    "velocity", "orientation", "dynamic_events", "phases_of_play",
    "aggregate_results", "interaction_field", "event_maps",
    "continuous_animation",
]

DATASET_STATUS_KEYS = [
    "available", "supported", "supported_metadata", "adapter_ready",
    "reference_only", "manual_download", "unavailable",
]

DATASET_LIMITATION_LABELS_ZH = {
    "StatsBomb 360 contains event-time freeze frames, not continuous tracking.":
        "StatsBomb 360 是事件时刻定格位置，不是连续追踪。",
    "This 2022 sample is a historical method demo and is not 2026 match evidence.":
        "该 2022 样例只用于历史方法演示，不是 2026 比赛证据。",
    "The open repository has no 360 files for this season.":
        "开放仓库未提供该赛季的 360 文件。",
    "360 records are event-time freeze frames, not continuous tracking.":
        "360 记录是事件时刻定格位置，不是连续追踪。",
    "No legal open event, 360, or continuous tracking download was verified.":
        "尚未核验到合法开放的事件、360 或连续位置下载。",
    "The application does not scrape or bulk-copy the restricted dynamic page.":
        "平台不会抓取或批量复制受限制的动态页面。",
    "Community-maintained schedule and results, not an official FIFA API.":
        "赛程与赛果由社区维护，不是 FIFA 官方接口。",
    "No events, shot coordinates, freeze frames, or tracking are present.":
        "不包含事件、射门坐标、定格位置或连续位置数据。",
    "Teams, players, competition, and season are anonymized.":
        "球队、球员、赛事和赛季均已匿名化。",
    "The repository asks users to act responsibly and acknowledge the source.":
        "数据仓库要求负责任使用并注明来源。",
    "Broadcast tracking includes extrapolated positions outside the detected view.":
        "转播画面位置数据包含视野外推算位置。",
    "SkillCorner reports about 97% player-identity accuracy.":
        "SkillCorner 报告球员身份识别准确率约为 97%。",
    "Raw speed and acceleration require smoothing and anomaly control.":
        "原始速度与加速度需要平滑和异常值控制。",
}


@app.get("/datasets", response_class=HTMLResponse)
def datasets_page(request: Request):
    """Render the capability-driven public dataset catalog."""
    catalog = [
        item.to_dict(settings.project_root)
        for item in DATASET_CATALOG
    ]
    lang = request_lang(request)
    return render_page(
        request,
        "datasets.html",
        datasets=catalog,
        capability_labels={
            name: translate(lang, f"capability.{name}")
            for name in CAPABILITY_LABEL_KEYS
        },
        status_labels={
            name: translate(lang, f"datasetStatus.{name}")
            for name in DATASET_STATUS_KEYS
        },
        limitation_labels=(
            DATASET_LIMITATION_LABELS_ZH if lang == "zh-CN" else {}
        ),
        packaged_dataset_ids={
            str(item["dataset_id"])
            for item in SEED_ANALYSES
            if item["dataset_id"]
        },
    )


@app.get("/world-cup-2026", response_class=HTMLResponse)
def world_cup_2026_page(request: Request):
    """Render the evidence-layered World Cup 2026 reference page."""
    return render_page(request, "world_cup_2026.html")


@app.get("/research/marking-network", response_class=HTMLResponse)
def marking_network_research_page(request: Request):
    """Render the source-isolated marking-network validation workspace."""
    return render_page(request, "marking_research.html")


@app.get("/research/strong-kinematic-null", response_class=HTMLResponse)
def strong_kinematic_null_research_page(request: Request):
    """Render the preregistered strong-null validation workspace."""
    return render_page(request, "strong_null_research.html")


@app.get("/research/wide-pressure", response_class=HTMLResponse)
def wide_pressure_research_page(request: Request):
    """Render published observations or local review without altering analysis views."""
    return render_page(request, "wide_pressure.html")


@app.get("/research/player-view", response_class=HTMLResponse)
def player_view_page(request: Request):
    """Render the bounded first-person observation workflow."""
    game_embed = request.query_params.get("game") == "1"
    return render_page(request, "player_view.html", game_embed=game_embed)


@app.get("/research/decision-game", response_class=HTMLResponse)
def decision_game_page(request: Request):
    """Play practice without accepting personal records on the public deployment."""
    return render_page(request, "decision_game.html")


@app.get("/research/team-style", response_class=HTMLResponse)
def team_style_page(request: Request):
    """Show the event-only season profile without changing existing analysis pages."""
    return render_page(request, "team_style.html")


@app.get("/research/rare-actions", response_class=HTMLResponse)
def rare_action_page(request: Request):
    """Render rare-class failures and locked external validation, without model changes."""
    return render_page(request, "rare_action.html")


@app.get("/research/pressing-lab", response_class=HTMLResponse)
def pressing_lab_page(request: Request):
    """Render published machine judgments or local reviews with distinct storage states."""
    return render_page(request, "pressing_lab.html")


@app.get("/research/passing-network", response_class=HTMLResponse)
def passing_network_page(request: Request):
    """Start the independent structural research direction with concepts, then evidence."""
    return render_page(request, "passing_network.html")


@app.get("/research/models", response_class=HTMLResponse)
def model_guide_page(request: Request, chapter: str = "strong-baseline"):
    """Read definitions and derivations before opening the corresponding historical result."""
    from .model_guide import get_model_guide
    try:
        guide = get_model_guide(request_lang(request), chapter)
    except KeyError as exc:
        raise HTTPException(404, "Unknown model chapter") from exc
    return render_page(request, "model_guide.html", guide=guide)


@app.get("/research/off-ball-runs", response_class=HTMLResponse)
def off_ball_report_page(request: Request):
    return render_page(request, "off_ball_report.html")


@app.get("/research/overview", response_class=HTMLResponse)
def research_overview_page(request: Request):
    """Read the public bilingual research map without loading observations or reviews."""
    from .research_overview import get_research_overview
    return render_page(request, "research_overview.html",
                       overview=get_research_overview(request_lang(request)))


@app.get("/analyses/{analysis_id}", response_class=HTMLResponse)
def analysis_page(request: Request, analysis_id: str):
    """Render an API-backed analysis detail shell."""
    return render_page(request, "analysis.html", analysis_id=analysis_id)


@app.get("/analyses/{analysis_id}/model", response_class=HTMLResponse)
def model_page(request: Request, analysis_id: str):
    """Render the Interaction Field experiment controls."""
    return render_page(request, "model.html", analysis_id=analysis_id)


@app.get("/analyses/{analysis_id}/brief", response_class=HTMLResponse)
def brief_page(request: Request, analysis_id: str):
    """Render the printable one-page coach review."""
    return render_page(request, "brief.html", analysis_id=analysis_id)


@app.get("/health")
def health() -> dict[str, object]:
    """Return a minimal liveness response."""
    return {
        "status": "ok",
        "runtime": "serverless" if settings.serverless else "local",
        "storage": settings.cloud_storage_backend,
        "durable_writes": settings.cloud_writes_enabled,
    }


@app.get("/api/football/release-status")
def release_status():
    """Expose aggregate publication checks, never local paths or record contents."""
    if not settings.serverless:
        raise HTTPException(404, "Release verification is serverless-only")
    from .release_audit import audit_release
    try:
        result = audit_release(settings.project_root)
    except (OSError, ValueError, KeyError):
        raise HTTPException(503, "Release inventory unavailable") from None
    return JSONResponse(result, status_code=200 if result["status"] == "passed" else 503,
                        headers={"Cache-Control": "no-store"})


@app.get("/api/football/deployment-capabilities")
def deployment_capabilities() -> dict[str, object]:
    """Expose honest runtime and persistence capabilities to clients."""
    return {
        "runtime": "serverless" if settings.serverless else "local",
        "read_only_snapshots": settings.serverless and not settings.cloud_writes_enabled,
        "cloud_storage_backend": settings.cloud_storage_backend,
        "durable_writes": settings.cloud_writes_enabled,
        "available_seed_analyses": [
            str(item["analysis_id"])
            for item in SEED_ANALYSES
        ],
        "limitations": (
            []
            if settings.cloud_writes_enabled
            else [
                "Upload, recalculation, tracking upload, and model feedback require configured durable cloud storage."
            ]
        ),
    }


@app.exception_handler(KeyError)
async def key_error_handler(_: Request, exc: KeyError):
    """Return a stable not-found envelope."""
    return _error_response(404, "analysis_not_found", str(exc).strip("'"), None)


@app.exception_handler(FileNotFoundError)
async def file_error_handler(_: Request, exc: FileNotFoundError):
    """Return a stable artifact-not-found envelope."""
    return _error_response(404, "artifact_not_found", str(exc), None)


@app.exception_handler(ValueError)
async def value_error_handler(_: Request, exc: ValueError):
    """Return a stable invalid-input envelope."""
    return _error_response(
        422,
        "invalid_request",
        str(exc),
        "Check the JSON format, match_id, time range, and model parameters.",
    )


@app.exception_handler(RuntimeError)
async def runtime_error_handler(_: Request, exc: RuntimeError):
    """Return a stable analysis-state error envelope."""
    return _error_response(409, "analysis_not_ready", str(exc), None)


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_: Request, exc: RequestValidationError):
    """Normalize FastAPI validation errors into the public error contract."""
    return JSONResponse(
        status_code=422,
        content={
            "error": {
                "code": "validation_error",
                "message": "Request validation failed.",
                "field": exc.errors()[0].get("loc") if exc.errors() else None,
                "hint": exc.errors()[0].get("msg") if exc.errors() else None,
            }
        },
    )


def _error_response(
    status_code: int,
    code: str,
    message: str,
    hint: str | None,
) -> JSONResponse:
    """Build the common external error response."""
    return JSONResponse(
        status_code=status_code,
        content={
            "error": {
                "code": code,
                "message": message,
                "field": None,
                "hint": hint,
            }
        },
    )
