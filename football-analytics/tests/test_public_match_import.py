"""Public StatsBomb import tests that avoid browser upload limits."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

from fastapi import BackgroundTasks

from backend.app.api.datasets import _catalog_inputs, create_dataset_analysis
from backend.app.services.analysis import AnalysisService
from football_analytics.providers import get_dataset
from football_analytics.providers.download import (
    STATSBOMB_COMMIT,
    STATSBOMB_MATCH_DATASETS,
    _download_plan,
    _validate_statsbomb_360_alignment,
)


BUNDESLIGA_DATASET_IDS = {
    f"statsbomb-bundesliga-2023-24-{match_id}"
    for match_id in (3895052, 3895074, 3895167, 3895232, 3895333)
}


def test_five_bundesliga_matches_are_allow_listed() -> None:
    """Expose five fixed matches with events, lineups, and 360 capability."""
    assert BUNDESLIGA_DATASET_IDS <= set(STATSBOMB_MATCH_DATASETS)
    for dataset_id in BUNDESLIGA_DATASET_IDS:
        descriptor = get_dataset(dataset_id)
        assert descriptor.sample_supported is True
        assert descriptor.capabilities.events is True
        assert descriptor.capabilities.lineups is True
        assert descriptor.capabilities.freeze_frames is True


def test_download_plan_uses_pinned_source_and_custom_writable_root(
    tmp_path: Path,
) -> None:
    """Keep remote imports fixed-version and writable in serverless storage."""
    dataset_id = "statsbomb-bundesliga-2023-24-3895232"
    items, _, _ = _download_plan(
        dataset_id,
        tmp_path / "project",
        download_root=tmp_path / "runtime-downloads",
    )
    assert len(items) == 4
    assert all(STATSBOMB_COMMIT in item.url for item in items)
    assert all(
        str(item.output).startswith(str(tmp_path / "runtime-downloads"))
        for item in items
    )
    inputs = _catalog_inputs(
        dataset_id,
        tmp_path / "project",
        download_root=tmp_path / "runtime-downloads",
    )
    assert inputs["match_id"] == 3895232
    assert str(inputs["events"]).startswith(str(tmp_path / "runtime-downloads"))


def test_statsbomb_alignment_validator_rejects_mixed_versions(
    tmp_path: Path,
) -> None:
    """Fail clearly instead of analyzing mismatched event and 360 files."""
    events = tmp_path / "events.json"
    frames = tmp_path / "three-sixty.json"
    events.write_text(json.dumps([{"id": "event-a"}]), encoding="utf-8")
    frames.write_text(
        json.dumps([{"event_uuid": "event-b", "freeze_frame": []}]),
        encoding="utf-8",
    )
    try:
        _validate_statsbomb_360_alignment(events, frames)
    except ValueError as exc:
        assert "version-mismatched" in str(exc)
    else:
        raise AssertionError("Mismatched events and 360 should be rejected")


def test_serverless_catalog_analysis_runs_without_multipart_upload(
    tmp_path: Path,
) -> None:
    """Run allow-listed cloud imports synchronously from an empty POST body."""

    class FakeStorage:
        def input_dir(self, analysis_id: str) -> Path:
            return tmp_path / "analyses" / analysis_id / "inputs"

    class FakeService:
        storage = FakeStorage()

        def __init__(self) -> None:
            self.run_args = None

        def new_analysis_id(self) -> str:
            return "analysis-public-import"

        def create_record(self, *args, **kwargs):
            return {"status": "queued"}

        def run_catalog_dataset(self, *args):
            self.run_args = args

        def get_status(self, analysis_id: str):
            return {
                "analysis_id": analysis_id,
                "status": "completed",
                "links": {"detail_page": f"/analyses/{analysis_id}"},
            }

    service = FakeService()
    settings = SimpleNamespace(
        serverless=True,
        cloud_writes_enabled=True,
        project_root=tmp_path,
        public_download_dir=tmp_path / "public-downloads",
    )
    request = SimpleNamespace(
        app=SimpleNamespace(
            state=SimpleNamespace(settings=settings, analysis_service=service)
        )
    )
    result = create_dataset_analysis(
        "statsbomb-bundesliga-2023-24-3895232",
        request,
        BackgroundTasks(),
    )

    assert result["status"] == "completed"
    assert service.run_args is not None
    assert service.run_args[0] == "analysis-public-import"
    assert str(service.run_args[2]).endswith(
        "public-downloads/analysis-public-import"
    )


def test_cloud_catalog_inputs_are_copied_to_restorable_layout(
    tmp_path: Path,
) -> None:
    """Flatten public downloads before R2 sync and later cold-start restore."""
    downloaded = tmp_path / "downloaded"
    downloaded.mkdir()
    source_paths = {}
    for key, filename in {
        "events": "source-events.json",
        "matches": "source-matches.json",
        "lineups": "source-lineups.json",
        "three_sixty": "source-three-sixty.json",
    }.items():
        path = downloaded / filename
        path.write_text("[]", encoding="utf-8")
        source_paths[key] = str(path)

    input_dir = tmp_path / "analyses" / "analysis-id" / "inputs"
    service = AnalysisService.__new__(AnalysisService)
    service.cloud = object()
    service.repository = SimpleNamespace(
        get=lambda _: SimpleNamespace(inputs_json=source_paths)
    )
    service.storage = SimpleNamespace(input_dir=lambda _: input_dir)

    service._materialize_cloud_catalog_inputs("analysis-id")

    assert (input_dir / "events.json").read_text(encoding="utf-8") == "[]"
    assert (input_dir / "matches.json").exists()
    assert (input_dir / "lineups.json").exists()
    assert (input_dir / "three-sixty.json").exists()


def test_upload_page_offers_quick_import_instead_of_large_files() -> None:
    """Make the no-upload path visible to users hitting the Vercel limit."""
    project_root = Path(__file__).resolve().parents[1]
    template = (project_root / "frontend/templates/upload.html").read_text(
        encoding="utf-8"
    )
    script = (project_root / "frontend/static/js/upload.js").read_text(
        encoding="utf-8"
    )
    assert "直接分析公开比赛" in template
    assert "quick-analyze-dataset" in template
    assert "/api/football/datasets/${button.dataset.datasetId}/analyses" in script
