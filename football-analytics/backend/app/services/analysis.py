"""Analysis task orchestration and API payload assembly."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from uuid import uuid4

from football_analytics import InteractionFieldConfig, SegmentFilter, run_analysis

from ..repositories import AnalysisRepository
from ..settings import Settings
from .storage import AnalysisStorage


class AnalysisService:
    """Coordinate task metadata, analytics revisions, and private artifacts."""

    def __init__(
        self,
        settings: Settings,
        repository: AnalysisRepository,
    ) -> None:
        self.settings = settings
        self.repository = repository
        self.storage = AnalysisStorage(settings)

    def new_analysis_id(self) -> str:
        """Return a stable UUID analysis identifier."""
        return str(uuid4())

    def create_record(
        self,
        analysis_id: str,
        source: str,
        inputs: dict[str, Any],
        segment: SegmentFilter,
        field_config: InteractionFieldConfig,
    ) -> dict[str, Any]:
        """Persist a queued analysis and return its status envelope."""
        record = self.repository.create(
            analysis_id=analysis_id,
            source=source,
            inputs=inputs,
            segment=segment.to_dict(),
            model_params=field_config.to_dict(),
        )
        return self.status_payload(record)

    def run_revision(
        self,
        analysis_id: str,
        segment_data: dict[str, Any] | None = None,
        model_data: dict[str, Any] | None = None,
    ) -> None:
        """Execute one revision and persist completed or failed status."""
        record = self._get_or_raise(analysis_id)
        self.repository.mark_running(analysis_id)
        segment = SegmentFilter(**(segment_data or record.segment_json))
        field_config = InteractionFieldConfig(
            **(model_data or record.model_params_json)
        )
        revision = int(record.latest_revision) + 1
        output_dir = self.storage.revision_dir(analysis_id, revision)
        inputs = record.inputs_json
        try:
            result = run_analysis(
                events_path=inputs["events"],
                matches_path=inputs.get("matches"),
                lineups_path=inputs.get("lineups"),
                three_sixty_path=inputs.get("three_sixty"),
                match_id=(
                    int(inputs["match_id"])
                    if inputs.get("match_id") is not None
                    else (
                        self.settings.sample_match_id
                        if record.source == "sample"
                        else None
                    )
                ),
                segment=segment,
                field_config=field_config,
                output_dir=output_dir,
            )
            result.update(
                {
                    "analysis_id": analysis_id,
                    "status": "completed",
                    "revision": revision,
                }
            )
            for chart in result["visualizations"]:
                chart["url"] = (
                    f"/api/football/analyses/{analysis_id}/figures/"
                    f"{chart['filename']}?revision={revision}"
                )
            result["links"] = self._links(analysis_id)
            self.storage.result_path(analysis_id, revision).write_text(
                json.dumps(result, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            self.repository.mark_completed(
                analysis_id,
                revision,
                match=result["match"],
                capabilities=result["capabilities"],
                segment=segment.to_dict(),
                model_params=field_config.to_dict(),
            )
        except Exception as exc:
            self.repository.mark_failed(analysis_id, str(exc))

    def queue_recalculation(
        self,
        analysis_id: str,
    ) -> dict[str, Any]:
        """Mark an existing analysis queued before a background revision."""
        self._get_or_raise(analysis_id)
        self.repository.mark_queued(analysis_id)
        return self.status_payload(self._get_or_raise(analysis_id))

    def get_status(self, analysis_id: str) -> dict[str, Any]:
        """Return one public task status payload."""
        return self.status_payload(self._get_or_raise(analysis_id))

    def list_statuses(self) -> list[dict[str, Any]]:
        """Return recent analyses for the history page."""
        return [self.status_payload(row) for row in self.repository.list_recent()]

    def load_result(
        self,
        analysis_id: str,
        revision: int | None = None,
    ) -> dict[str, Any]:
        """Load one completed structured result."""
        record = self._get_or_raise(analysis_id)
        selected_revision = revision or int(record.latest_revision)
        if selected_revision <= 0:
            raise RuntimeError("Analysis has no completed revision.")
        path = self.storage.result_path(analysis_id, selected_revision)
        if not path.exists():
            raise FileNotFoundError("Structured result file is unavailable.")
        return json.loads(path.read_text(encoding="utf-8"))

    def report_path(
        self,
        analysis_id: str,
        revision: int | None = None,
    ) -> Path:
        """Resolve one completed Markdown report."""
        record = self._get_or_raise(analysis_id)
        selected_revision = revision or int(record.latest_revision)
        path = self.storage.report_path(analysis_id, selected_revision)
        if selected_revision <= 0 or not path.exists():
            raise FileNotFoundError("Markdown report is unavailable.")
        return path

    def figure_path(
        self,
        analysis_id: str,
        filename: str,
        revision: int | None = None,
    ) -> Path:
        """Resolve an allow-listed chart from a completed result."""
        result = self.load_result(analysis_id, revision)
        allowed = {
            chart["filename"]
            for chart in result.get("visualizations", [])
            if chart.get("available", True)
        }
        if filename not in allowed:
            raise FileNotFoundError("Figure is unavailable for this analysis.")
        path = self.storage.figure_path(
            analysis_id,
            int(result["revision"]),
            filename,
        )
        if not path.exists():
            raise FileNotFoundError("Figure file is unavailable.")
        return path

    def status_payload(self, record) -> dict[str, Any]:
        """Build the stable status and navigation envelope."""
        return {
            "analysis_id": record.analysis_id,
            "status": record.status,
            "revision": int(record.latest_revision),
            "source": record.source,
            "match": record.match_json or {},
            "capabilities": record.capabilities_json or {},
            "segment": record.segment_json or {},
            "model_parameters": record.model_params_json or {},
            "error": record.error_message,
            "created_at": record.created_at.isoformat(),
            "updated_at": record.updated_at.isoformat(),
            "links": self._links(record.analysis_id),
        }

    def _get_or_raise(self, analysis_id: str):
        """Return a task or raise a repository-level unknown-ID error."""
        record = self.repository.get(analysis_id)
        if record is None:
            raise KeyError(f"Unknown analysis_id: {analysis_id}")
        return record

    @staticmethod
    def _links(analysis_id: str) -> dict[str, str]:
        """Return stable API and frontend links for external consumers."""
        return {
            "status": f"/api/football/analyses/{analysis_id}",
            "results": f"/api/football/analyses/{analysis_id}/results",
            "report": f"/api/football/analyses/{analysis_id}/report",
            "detail_page": f"/analyses/{analysis_id}",
            "model_page": f"/analyses/{analysis_id}/model",
        }
