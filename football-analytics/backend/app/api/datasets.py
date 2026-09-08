"""Dataset catalog, public download, and evidence-layer endpoints."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Query, Request
from football_analytics.providers.catalog_import import public_import_manifest, resolve_tracking_github_url

from football_analytics import InteractionFieldConfig, SegmentFilter
from football_analytics.providers import (
    DATASET_CATALOG,
    build_default_registry,
    get_dataset,
)
from football_analytics.providers.download import (
    SKILLCORNER_COMMIT,
    SKILLCORNER_MATCH_DATASETS,
    STATSBOMB_COMMIT,
    STATSBOMB_MATCH_DATASETS,
    download_open_dataset,
)
from ..cloud_seed import seed_analysis_id_for_dataset


router = APIRouter(prefix="/api/football", tags=["football datasets"])


@router.get("/datasets/resolve-github")
def resolve_github(url: str = Query(min_length=1, max_length=2048)):
    """Resolve a known official match link without fetching arbitrary URLs."""
    return resolve_tracking_github_url(url)


@router.get("/datasets/{dataset_id}/files")
def dataset_files(dataset_id: str):
    """Expose the pinned official file bundle for an import preview."""
    return public_import_manifest(dataset_id)


@router.get("/datasets")
def list_datasets(request: Request):
    """Return catalog capabilities and current local availability."""
    root = request.app.state.settings.project_root
    registry = build_default_registry()
    return {
        "datasets": [item.to_dict(root) for item in DATASET_CATALOG],
        "providers": registry.describe(),
        "capability_rule": (
            "Features are enabled from declared capabilities, never from "
            "provider names."
        ),
    }


@router.post("/datasets/{dataset_id}/download")
def download_dataset(dataset_id: str, request: Request):
    """Download one allow-listed public dataset after explicit user action."""
    descriptor = get_dataset(dataset_id)
    seed_id = seed_analysis_id_for_dataset(dataset_id)
    if request.app.state.settings.serverless and seed_id:
        return {
            "dataset_id": dataset_id,
            "downloaded": [],
            "reused": ["packaged public analysis snapshot"],
            "analysis_id": seed_id,
            "storage_mode": "packaged_snapshot",
        }
    if request.app.state.settings.serverless:
        raise RuntimeError(
            "Cloud dataset downloads require configured Cloudflare storage."
        )
    if descriptor.status == "reference_only":
        raise ValueError(
            "This reference has no verified open raw download and is not scraped."
        )
    return download_open_dataset(
        dataset_id,
        request.app.state.settings.project_root,
    )


@router.post("/datasets/{dataset_id}/analyses", status_code=202)
def create_dataset_analysis(
    dataset_id: str,
    request: Request,
    background_tasks: BackgroundTasks,
):
    """Create an analysis from one supported public catalog sample."""
    descriptor = get_dataset(dataset_id)
    seed_id = seed_analysis_id_for_dataset(dataset_id)
    if request.app.state.settings.serverless and seed_id:
        return request.app.state.analysis_service.get_status(seed_id)
    if (
        request.app.state.settings.serverless
        and not request.app.state.settings.cloud_writes_enabled
    ):
        raise RuntimeError(
            "This catalog analysis is not packaged; Cloudflare storage is required."
        )
    if not descriptor.sample_supported:
        raise ValueError(
            "This dataset currently supports metadata display only, not analysis."
        )
    service = request.app.state.analysis_service
    analysis_id = service.new_analysis_id()
    download_root = (
        request.app.state.settings.public_download_dir / analysis_id
        if request.app.state.settings.serverless
        else request.app.state.settings.public_download_dir
    )
    segment = SegmentFilter()
    field_config = InteractionFieldConfig()
    inputs = _catalog_inputs(
        dataset_id,
        request.app.state.settings.project_root,
        download_root=download_root,
    )
    status = service.create_record(
        analysis_id,
        f"catalog:{dataset_id}",
        inputs,
        segment,
        field_config,
    )
    if request.app.state.settings.serverless:
        service.run_catalog_dataset(analysis_id, dataset_id, download_root)
        return service.get_status(analysis_id)
    background_tasks.add_task(
        service.run_catalog_dataset,
        analysis_id,
        dataset_id,
        download_root,
    )
    return status


@router.get("/world-cup-2026")
def world_cup_2026(request: Request):
    """Return only the currently supportable 2026 evidence layers."""
    root = request.app.state.settings.project_root
    path = (
        root
        / "data"
        / "downloads"
        / "openfootball"
        / "world-cup-2026"
        / "worldcup.json"
    )
    registry = build_default_registry()
    openfootball = registry.get("openfootball")
    matches = openfootball.load_matches(path) if path.exists() else []
    fifa = get_dataset("fifa-world-cup-2026-official")
    metadata = get_dataset("openfootball-world-cup-2026")
    return {
        "title": "World Cup 2026 data evidence layers",
        "official_reference": fifa.to_dict(root),
        "open_metadata": metadata.to_dict(root),
        "matches": matches,
        "match_count": len(matches),
        "downloaded": path.exists(),
        "supported": {
            "schedule_and_results": True,
            "aggregate_statistics": False,
            "events": False,
            "freeze_frames": False,
            "continuous_tracking": False,
            "interaction_field": False,
        },
        "boundary": (
            "当前公开数据仅支持赛程、赛果和汇总统计参考，不支持传球网络、"
            "射门坐标、Interaction Field或球员tracking动画。"
        ),
        "statsbomb_boundary": (
            "当前StatsBomb开放仓库未提供2026世界杯逐事件或360数据。"
        ),
    }


def _catalog_inputs(
    dataset_id: str,
    project_root: Path,
    download_root: Path | None = None,
) -> dict[str, object]:
    """Build deterministic private inputs and provenance for a catalog sample."""
    descriptor = get_dataset(dataset_id)
    provenance = {
        "provider": {
            "statsbomb": "StatsBomb",
            "metrica": "Metrica Sports",
            "skillcorner": "SkillCorner",
        }.get(descriptor.provider_id, descriptor.provider_id),
        "competition": descriptor.competition,
        "season": descriptor.season,
        "source_url": descriptor.source_url,
        "downloaded_at": datetime.now(timezone.utc).isoformat(),
        "license_or_terms": descriptor.license_or_terms,
        "data_level": (
            "events_and_freeze_frames"
            if descriptor.capabilities.freeze_frames
            else "continuous_tracking"
        ),
        "historical_proxy": descriptor.historical_proxy,
        "public_distribution_allowed": descriptor.provider_id != "metrica",
        "known_limitations": list(descriptor.limitations),
        "source_version": (
            STATSBOMB_COMMIT
            if dataset_id in STATSBOMB_MATCH_DATASETS
            else SKILLCORNER_COMMIT
            if dataset_id in SKILLCORNER_MATCH_DATASETS
            else "e706dd506b360d69d9d123d5b8026e7294b13996"
            if dataset_id.startswith("metrica-sample-game-")
            else "provider repository master"
        ),
    }
    if dataset_id in STATSBOMB_MATCH_DATASETS:
        spec = STATSBOMB_MATCH_DATASETS[dataset_id]
        root = (
            (download_root or project_root / "data" / "downloads")
            / "statsbomb"
            / str(spec["slug"])
            / str(spec["match_id"])
        )
        return {
            "dataset_id": dataset_id,
            "dataset_root": str(root),
            "events": str(root / "events.json"),
            "matches": str(root / "matches.json"),
            "lineups": str(root / "lineups.json"),
            "three_sixty": str(root / "three-sixty.json"),
            "match_id": int(spec["match_id"]),
            "provenance": provenance,
        }
    if dataset_id in SKILLCORNER_MATCH_DATASETS:
        root = (
            (download_root or project_root / "data" / "downloads")
            / "skillcorner"
            / str(SKILLCORNER_MATCH_DATASETS[dataset_id])
        )
    elif dataset_id in {
        "metrica-sample-game-1",
        "metrica-sample-game-2",
        "metrica-sample-game-3",
    }:
        root = (
            (download_root or project_root / "data" / "downloads")
            / "metrica"
            / dataset_id.removeprefix("metrica-")
        )
    else:
        raise ValueError(f"Dataset has no analysis workflow: {dataset_id}")
    return {
        "dataset_id": dataset_id,
        "dataset_root": str(root),
        "provenance": provenance,
    }
