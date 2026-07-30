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

from .api import datasets_router, router as analyses_router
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
        context={"datasets": catalog},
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
