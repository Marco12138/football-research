"""Bootstrap deterministic public analyses in stateless deployments."""

from __future__ import annotations

import json
from pathlib import Path

from football_analytics import InteractionFieldConfig, SegmentFilter

from .repositories import AnalysisRepository
from .settings import Settings


SEED_ANALYSES = (
    {
        "analysis_id": "dd103238-f891-4d91-9978-8bb5dd9b12eb",
        "source": "sample",
        "match_id": 3895158,
        "dataset_id": None,
    },
    {
        "analysis_id": "6754b5ca-bb8c-41c9-8363-f0f5cb553dce",
        "source": "catalog:statsbomb-euro-2024-3930166",
        "match_id": 3930166,
        "dataset_id": "statsbomb-euro-2024-3930166",
    },
    {
        "analysis_id": "4d91e44e-9e3e-411d-a9cb-238c1498fc1e",
        "source": "catalog:metrica-sample-game-1",
        "match_id": None,
        "dataset_id": "metrica-sample-game-1",
    },
    {
        "analysis_id": "e352ad30-2657-4b45-bce0-1a29d8ff49fb",
        "source": "catalog:metrica-sample-game-2",
        "match_id": None,
        "dataset_id": "metrica-sample-game-2",
    },
    {
        "analysis_id": "261d970b-f5f5-4c1d-9f59-e0bcc9365c58",
        "source": "catalog:metrica-sample-game-3",
        "match_id": None,
        "dataset_id": "metrica-sample-game-3",
    },
)


def bootstrap_cloud_seed(settings: Settings, repository: AnalysisRepository) -> None:
    """Populate a fresh serverless database from packaged verified snapshots."""
    if not settings.serverless:
        return
    for item in SEED_ANALYSES:
        analysis_id = str(item["analysis_id"])
        if repository.get(analysis_id) is not None:
            continue
        result_path = settings.snapshot_dir / analysis_id / "result.json"
        if not result_path.exists():
            continue
        result = json.loads(result_path.read_text(encoding="utf-8"))
        input_root = settings.cloud_seed_dir / "inputs" / analysis_id
        inputs = {"provenance": result.get("provenance", {})}
        if item["match_id"] is not None:
            inputs.update(
                {
                    "events": str(input_root / "events.json"),
                    "matches": str(input_root / "matches.json"),
                    "lineups": str(input_root / "lineups.json"),
                    "three_sixty": str(input_root / "three-sixty.json"),
                    "match_id": int(item["match_id"]),
                }
            )
        if item["dataset_id"]:
            inputs["dataset_id"] = str(item["dataset_id"])
            inputs["dataset_root"] = str(input_root)
        if item["match_id"] is None:
            inputs["read_only_seed"] = True
        segment_data = {
            key: value
            for key, value in (result.get("segment") or {}).items()
            if key in SegmentFilter.__dataclass_fields__
        }
        model_data = (
            result.get("interaction_field", {}).get("parameters")
            or InteractionFieldConfig().to_dict()
        )
        repository.create(
            analysis_id=analysis_id,
            source=str(item["source"]),
            inputs=inputs,
            segment=SegmentFilter(**segment_data).to_dict(),
            model_params=model_data,
        )
        repository.mark_completed(
            analysis_id,
            int(result.get("revision") or 1),
            match=result.get("match", {}),
            capabilities=result.get("capabilities", {}),
            segment=result.get("segment", {}),
            model_params=model_data,
        )


def seed_analysis_id_for_dataset(dataset_id: str) -> str | None:
    """Return the packaged analysis ID for one catalog dataset, if present."""
    for item in SEED_ANALYSES:
        if item["dataset_id"] == dataset_id:
            return str(item["analysis_id"])
    return None


def sample_seed_analysis_id() -> str:
    """Return the packaged default-sample analysis ID."""
    return str(SEED_ANALYSES[0]["analysis_id"])
