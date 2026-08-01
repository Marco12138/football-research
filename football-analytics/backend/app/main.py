"""FastAPI entrypoint for the Football Interaction Analytics Platform."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from football_analytics.providers import DATASET_CATALOG

from .api import datasets_router, evaluation_router, router as analyses_router
from .database import create_database
from .repositories import AnalysisRepository
from .services import AnalysisService
from .settings import Settings


settings = Settings.from_environment()
settings.ensure_directories()
_, session_factory = create_database(settings.database_url)
repository = AnalysisRepository(session_factory)
analysis_service = AnalysisService(settings, repository)

app = FastAPI(
    title="Football Interaction Analytics Platform",
    version="0.1.0",
    description=(
        "Event-data analysis, football visualizations, and an experimental "
        "scalar Interaction Field exposed through a stable analysis_id API."
    ),
)
app.state.settings = settings
app.state.analysis_service = analysis_service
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

frontend_root = settings.project_root / "frontend"
templates = Jinja2Templates(directory=str(frontend_root / "templates"))
app.mount(
    "/static",
    StaticFiles(directory=str(frontend_root / "static")),
    name="static",
)


@app.get("/", response_class=HTMLResponse)
def home_page(request: Request):
    """Render the analysis workspace home page."""
    return templates.TemplateResponse(
        request=request,
        name="home.html",
        context={"sample_id": "leverkusen-dortmund-3895158"},
    )


@app.get("/upload", response_class=HTMLResponse)
def upload_page(request: Request):
    """Render the StatsBomb upload workflow."""
    return templates.TemplateResponse(request=request, name="upload.html")


@app.get("/datasets", response_class=HTMLResponse)
def datasets_page(request: Request):
    """Render the capability-driven public dataset catalog."""
    catalog = [
        item.to_dict(settings.project_root)
        for item in DATASET_CATALOG
    ]
    return templates.TemplateResponse(
        request=request,
        name="datasets.html",
        context={
            "datasets": catalog,
            "capability_labels": {
                "results": "赛果",
                "aggregate_statistics": "汇总统计",
                "events": "事件",
                "lineups": "阵容",
                "freeze_frames": "360 定格位置",
                "continuous_tracking": "连续位置",
                "player_names": "球员姓名",
                "ball": "足球位置",
                "ball_tracking": "足球追踪",
                "velocity": "速度",
                "orientation": "朝向",
                "dynamic_events": "动态事件",
                "phases_of_play": "比赛阶段",
                "aggregate_results": "赛果汇总",
                "interaction_field": "场面控制力",
                "event_maps": "事件图",
                "continuous_animation": "连续动画",
            },
            "status_labels": {
                "available": "可用",
                "supported": "可直接使用",
                "supported_metadata": "仅元数据可用",
                "adapter_ready": "适配器已就绪",
                "reference_only": "仅供参考",
                "manual_download": "需手动下载",
                "unavailable": "不可用",
            },
            "limitation_labels": {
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
            },
        },
    )


@app.get("/world-cup-2026", response_class=HTMLResponse)
def world_cup_2026_page(request: Request):
    """Render the evidence-layered World Cup 2026 reference page."""
    return templates.TemplateResponse(
        request=request,
        name="world_cup_2026.html",
    )


@app.get("/analyses/{analysis_id}", response_class=HTMLResponse)
def analysis_page(request: Request, analysis_id: str):
    """Render an API-backed analysis detail shell."""
    return templates.TemplateResponse(
        request=request,
        name="analysis.html",
        context={"analysis_id": analysis_id},
    )


@app.get("/analyses/{analysis_id}/model", response_class=HTMLResponse)
def model_page(request: Request, analysis_id: str):
    """Render the Interaction Field experiment controls."""
    return templates.TemplateResponse(
        request=request,
        name="model.html",
        context={"analysis_id": analysis_id},
    )


@app.get("/analyses/{analysis_id}/brief", response_class=HTMLResponse)
def brief_page(request: Request, analysis_id: str):
    """Render the printable one-page coach review."""
    return templates.TemplateResponse(
        request=request,
        name="brief.html",
        context={"analysis_id": analysis_id},
    )


@app.get("/health")
def health() -> dict[str, str]:
    """Return a minimal liveness response."""
    return {"status": "ok"}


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
