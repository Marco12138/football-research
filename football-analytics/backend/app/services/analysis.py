"""Analysis task orchestration and API payload assembly."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any
from uuid import uuid4

from football_analytics import (
    InteractionFieldConfig,
    SegmentFilter,
    TrackingConfig,
    VectorFieldConfig,
    run_analysis,
)
from football_analytics.filters import filter_events
from football_analytics.ingestion import load_statsbomb_bundle
from football_analytics.interaction_field import compute_interaction_animation
from football_analytics.tracking import derive_kinematics, load_tracking_csv
from football_analytics.tracking.animation import (
    build_tracking_chunk,
    event_snapshot_chunk,
    split_tracking_frames,
)

from ..repositories import AnalysisRepository
from ..settings import Settings
from .storage import AnalysisStorage


ANIMATION_SCHEMA_VERSION = 2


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

    def load_animation(
        self,
        analysis_id: str,
        revision: int | None = None,
    ) -> dict[str, Any]:
        """Load or lazily build the observed event-snapshot animation payload."""
        record = self._get_or_raise(analysis_id)
        selected_revision = revision or int(record.latest_revision)
        if selected_revision <= 0:
            raise RuntimeError("Analysis has no completed revision.")
        path = self.storage.animation_path(analysis_id, selected_revision)
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))

        result = self.load_result(analysis_id, selected_revision)
        inputs = record.inputs_json
        bundle = load_statsbomb_bundle(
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
        )
        segment_data = {
            key: value
            for key, value in result["segment"].items()
            if key in {"preset", "start_second", "end_second", "possession_id"}
        }
        selected_events = filter_events(
            bundle.events,
            SegmentFilter(**segment_data),
        )
        animation = compute_interaction_animation(
            selected_events,
            bundle.three_sixty,
            bundle.match,
            InteractionFieldConfig(**result["interaction_field"]["parameters"]),
        )
        animation.update(
            {
                "analysis_id": analysis_id,
                "revision": selected_revision,
                "segment": result["segment"],
            }
        )
        temporary = path.with_suffix(".json.tmp")
        temporary.write_text(
            json.dumps(animation, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8",
        )
        temporary.replace(path)
        return animation

    def ingest_tracking(
        self,
        analysis_id: str,
        tracking_config: TrackingConfig,
        revision: int | None = None,
        chunk_duration_seconds: float = 10.0,
        source_path: Path | None = None,
    ) -> dict[str, Any]:
        """Validate one tracking CSV and build revision-scoped animation chunks."""
        tracking_config.validate()
        if not 5 <= chunk_duration_seconds <= 15:
            raise ValueError("chunk_duration_seconds must stay between 5 and 15.")
        record = self._get_or_raise(analysis_id)
        selected_revision = revision or int(record.latest_revision)
        if selected_revision <= 0:
            raise RuntimeError("Analysis has no completed revision.")
        retained_source = self.storage.tracking_source_path(
            analysis_id,
            selected_revision,
        )
        candidate_source = source_path or retained_source
        sequence = derive_kinematics(
            load_tracking_csv(candidate_source, tracking_config),
            tracking_config,
        )
        if candidate_source != retained_source:
            candidate_source.replace(retained_source)
        result = self.load_result(analysis_id, selected_revision)
        match = result["match"]
        expected_teams = {
            str(match["home_team"]).strip(),
            str(match["away_team"]).strip(),
        }
        observed_teams = {
            str(team).strip()
            for team in sequence.quality.get("team_names", [])
            if team
        }
        team_mapping_matches_analysis = expected_teams.issubset(observed_teams)
        if not team_mapping_matches_analysis:
            sequence.quality["team_mapping_complete"] = False
            sequence.quality["capabilities"]["scalar_field"] = False
            sequence.quality.setdefault("warnings", []).append(
                "Tracking team_name values do not match both analysis teams; "
                "team scalar fields are disabled."
            )
            unsupported = sequence.quality.setdefault("unsupported", [])
            if not any(
                row.get("feature") == "team_fields" for row in unsupported
            ):
                unsupported.append(
                    {
                        "feature": "team_fields",
                        "reason": (
                            "Tracking team_name values must match the home and "
                            "away team names in the analysis metadata."
                        ),
                    }
                )
        scalar_config = replace(
            InteractionFieldConfig(
                **result["interaction_field"]["parameters"]
            ),
            grid_x=30,
            grid_y=20,
        )
        vector_config = VectorFieldConfig(
            pitch_length=scalar_config.pitch_length,
            pitch_width=scalar_config.pitch_width,
            grid_x=30,
            grid_y=20,
            influence_radius=scalar_config.influence_radius,
            decay_exponent=scalar_config.decay_exponent,
        )
        frame_groups = split_tracking_frames(
            sequence.frames,
            chunk_duration_seconds,
        )
        mode = "continuous_tracking"
        chunks: list[dict[str, Any]] = []
        vector_enabled = bool(
            sequence.quality["capabilities"]["vector_field"]
        )
        for index, frames in enumerate(frame_groups):
            chunk_id = f"tracking-{index:05d}"
            payload = build_tracking_chunk(
                frames,
                match["home_team"],
                match["away_team"],
                scalar_config,
                vector_config,
                vector_enabled,
            )
            payload.update(
                {
                    "schema_version": ANIMATION_SCHEMA_VERSION,
                    "analysis_id": analysis_id,
                    "revision": selected_revision,
                    "chunk_id": chunk_id,
                }
            )
            path = self.storage.animation_chunk_path(
                analysis_id,
                selected_revision,
                mode,
                chunk_id,
            )
            byte_count = _write_json_atomic(path, payload)
            chunks.append(
                {
                    "chunk_id": chunk_id,
                    "period": frames[0].period,
                    "start_time": round(frames[0].timestamp, 4),
                    "end_time": round(frames[-1].timestamp, 4),
                    "frame_count": len(frames),
                    "uncompressed_bytes": byte_count,
                    "url": (
                        f"/api/football/analyses/{analysis_id}/animation/"
                        f"chunks/{chunk_id}?revision={selected_revision}"
                    ),
                }
            )
        manifest = {
            "schema_version": ANIMATION_SCHEMA_VERSION,
            "analysis_id": analysis_id,
            "revision": selected_revision,
            "data_mode": mode,
            "total_frames": len(sequence.frames),
            "observed_frames": sequence.quality["observed_frame_count"],
            "interpolated_frames": sequence.quality[
                "interpolated_frame_count"
            ],
            "start_time": round(sequence.frames[0].timestamp, 4),
            "end_time": round(sequence.frames[-1].timestamp, 4),
            "estimated_fps": sequence.quality["estimated_fps"],
            "chunk_duration_seconds": chunk_duration_seconds,
            "chunks": chunks,
            "teams": {
                "home": match["home_team"],
                "away": match["away_team"],
            },
            "grid": {
                "x": scalar_config.grid_x,
                "y": scalar_config.grid_y,
                "pitch_length": scalar_config.pitch_length,
                "pitch_width": scalar_config.pitch_width,
            },
            "capabilities": {
                **sequence.quality["capabilities"],
                "team_fields": bool(
                    sequence.quality["team_mapping_complete"]
                    and team_mapping_matches_analysis
                ),
                "events": False,
            },
            "quality": sequence.quality,
            "model_parameters": {
                "scalar_field": scalar_config.to_dict(),
                "vector_field": vector_config.to_dict(),
                "kinematics": sequence.quality.get("kinematics", {}),
            },
            "performance": {
                "transport": "chunked_http_json",
                "http_compression": "gzip_when_accepted",
                "float_precision_decimals": 3,
                "binary_format": "not_required_for_mvp",
                "web_worker": "deferred_until_profiled",
            },
            "limitations": [
                "Continuous tracking is user supplied and quality checked.",
                "Interpolated frames are explicitly marked and limited to short gaps.",
                "Scalar and vector fields are experimental football models.",
                "The vector layer is not a physical fluid simulation.",
            ],
        }
        manifest_path = self.storage.animation_manifest_path(
            analysis_id,
            selected_revision,
            mode,
        )
        _write_json_atomic(manifest_path, manifest)
        _write_json_atomic(
            self.storage.tracking_quality_path(
                analysis_id,
                selected_revision,
            ),
            sequence.quality,
        )
        return manifest

    def load_tracking_quality(
        self,
        analysis_id: str,
        revision: int | None = None,
    ) -> dict[str, Any]:
        """Return revision-scoped tracking quality evidence."""
        record = self._get_or_raise(analysis_id)
        selected_revision = revision or int(record.latest_revision)
        path = self.storage.tracking_quality_path(
            analysis_id,
            selected_revision,
        )
        if selected_revision <= 0 or not path.exists():
            raise FileNotFoundError(
                "Continuous tracking quality is unavailable for this revision."
            )
        return json.loads(path.read_text(encoding="utf-8"))

    def load_animation_manifest(
        self,
        analysis_id: str,
        revision: int | None = None,
    ) -> dict[str, Any]:
        """Return continuous tracking when present, otherwise event snapshots."""
        record = self._get_or_raise(analysis_id)
        selected_revision = revision or int(record.latest_revision)
        if selected_revision <= 0:
            raise RuntimeError("Analysis has no completed revision.")
        tracking_manifest = self.storage.animation_manifest_path(
            analysis_id,
            selected_revision,
            "continuous_tracking",
        )
        if tracking_manifest.exists():
            return json.loads(tracking_manifest.read_text(encoding="utf-8"))
        event_manifest = self.storage.animation_manifest_path(
            analysis_id,
            selected_revision,
            "event_snapshot",
        )
        if not event_manifest.exists():
            self._build_event_snapshot_manifest(
                analysis_id,
                selected_revision,
            )
        event_payload = json.loads(event_manifest.read_text(encoding="utf-8"))
        if event_payload.get("schema_version") != ANIMATION_SCHEMA_VERSION:
            self._build_event_snapshot_manifest(
                analysis_id,
                selected_revision,
            )
            event_payload = json.loads(
                event_manifest.read_text(encoding="utf-8")
            )
        return event_payload

    def load_animation_chunk(
        self,
        analysis_id: str,
        chunk_id: str,
        revision: int | None = None,
    ) -> dict[str, Any]:
        """Load one allow-listed chunk from the active revision manifest."""
        manifest = self.load_animation_manifest(analysis_id, revision)
        descriptor = next(
            (
                chunk
                for chunk in manifest["chunks"]
                if chunk["chunk_id"] == chunk_id
            ),
            None,
        )
        if descriptor is None:
            raise FileNotFoundError(
                f"Animation chunk is unavailable: {chunk_id}"
            )
        path = self.storage.animation_chunk_path(
            analysis_id,
            int(manifest["revision"]),
            manifest["data_mode"],
            chunk_id,
        )
        if not path.exists():
            raise FileNotFoundError(
                f"Animation chunk file is unavailable: {chunk_id}"
            )
        return json.loads(path.read_text(encoding="utf-8"))

    def create_model_feedback(
        self,
        analysis_id: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        """Persist a human review while preserving the model evidence boundary."""
        self._get_or_raise(analysis_id)
        revision = int(payload["revision"])
        self.load_result(analysis_id, revision)
        record = self.repository.create_feedback(
            feedback_id=str(uuid4()),
            analysis_id=analysis_id,
            revision=revision,
            frame_id=payload.get("frame_id"),
            start_time=payload.get("start_time"),
            end_time=payload.get("end_time"),
            model_params=payload.get("model_parameters") or {},
            rating=payload["rating"],
            notes=payload.get("notes"),
        )
        return _feedback_payload(record)

    def list_model_feedback(
        self,
        analysis_id: str,
        revision: int | None = None,
    ) -> list[dict[str, Any]]:
        """Return human reviews without interpreting them as validation."""
        self._get_or_raise(analysis_id)
        return [
            _feedback_payload(record)
            for record in self.repository.list_feedback(
                analysis_id,
                revision,
            )
        ]

    def _build_event_snapshot_manifest(
        self,
        analysis_id: str,
        revision: int,
    ) -> None:
        """Chunk the legacy event animation without changing its public endpoint."""
        animation = self.load_animation(analysis_id, revision)
        frames = animation.get("frames", [])
        if not animation.get("available") or not frames:
            raise RuntimeError(
                animation.get(
                    "reason",
                    "Event-snapshot animation is unavailable.",
                )
            )
        chunks: list[dict[str, Any]] = []
        frame_limit = 20
        for index in range(0, len(frames), frame_limit):
            selected = frames[index : index + frame_limit]
            chunk_id = f"event-{index // frame_limit:05d}"
            payload = event_snapshot_chunk(selected)
            payload.update(
                {
                    "schema_version": ANIMATION_SCHEMA_VERSION,
                    "analysis_id": analysis_id,
                    "revision": revision,
                    "chunk_id": chunk_id,
                }
            )
            path = self.storage.animation_chunk_path(
                analysis_id,
                revision,
                "event_snapshot",
                chunk_id,
            )
            byte_count = _write_json_atomic(path, payload)
            chunks.append(
                {
                    "chunk_id": chunk_id,
                    "period": selected[0].get("period"),
                    "start_time": selected[0].get("elapsed_seconds"),
                    "end_time": selected[-1].get("elapsed_seconds"),
                    "frame_count": len(selected),
                    "uncompressed_bytes": byte_count,
                    "url": (
                        f"/api/football/analyses/{analysis_id}/animation/"
                        f"chunks/{chunk_id}?revision={revision}"
                    ),
                }
            )
        manifest = {
            "schema_version": ANIMATION_SCHEMA_VERSION,
            "analysis_id": analysis_id,
            "revision": revision,
            "data_mode": "event_snapshot",
            "total_frames": len(frames),
            "observed_frames": len(frames),
            "interpolated_frames": 0,
            "start_time": frames[0].get("elapsed_seconds"),
            "end_time": frames[-1].get("elapsed_seconds"),
            "estimated_fps": None,
            "chunk_duration_seconds": None,
            "chunks": chunks,
            "teams": animation["teams"],
            "grid": animation["grid"],
            "capabilities": {
                "positions": True,
                "ball": True,
                "scalar_field": True,
                "velocity": False,
                "orientation": False,
                "vector_field": False,
                "labels": bool(
                    any(
                        isinstance(frame.get("event_player"), str)
                        and bool(frame["event_player"].strip())
                        for frame in frames
                    )
                ),
                "trails": False,
                "team_fields": False,
                "events": True,
            },
            "quality": {
                "data_mode": "event_snapshot",
                "estimated_fps": None,
                "observed_frame_count": len(frames),
                "total_frame_count": len(frames),
                "interpolated_frame_ratio": 0.0,
                "warnings": [
                    "StatsBomb 360 contains event-time snapshots, not tracking."
                ],
            },
            "model_parameters": {
                "scalar_field": animation["parameters"],
            },
            "performance": {
                "transport": "chunked_http_json",
                "http_compression": "gzip_when_accepted",
                "float_precision_decimals": 4,
            },
            "limitations": animation["limitations"],
        }
        _write_json_atomic(
            self.storage.animation_manifest_path(
                analysis_id,
                revision,
                "event_snapshot",
            ),
            manifest,
        )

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
            "animation": f"/api/football/analyses/{analysis_id}/animation",
            "animation_manifest": (
                f"/api/football/analyses/{analysis_id}/animation/manifest"
            ),
            "tracking_quality": (
                f"/api/football/analyses/{analysis_id}/tracking/quality"
            ),
            "model_feedback": (
                f"/api/football/analyses/{analysis_id}/model-feedback"
            ),
            "detail_page": f"/analyses/{analysis_id}",
            "model_page": f"/analyses/{analysis_id}/model",
        }


def _write_json_atomic(path: Path, payload: dict[str, Any]) -> int:
    """Write compact JSON atomically and return its uncompressed byte size."""
    text = json.dumps(
        payload,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.parent.mkdir(parents=True, exist_ok=True)
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(path)
    return len(text.encode("utf-8"))


def _feedback_payload(record) -> dict[str, Any]:
    """Serialize one model feedback database record."""
    return {
        "feedback_id": record.feedback_id,
        "analysis_id": record.analysis_id,
        "revision": int(record.revision),
        "frame_id": record.frame_id,
        "start_time": record.start_time,
        "end_time": record.end_time,
        "model_parameters": record.model_params_json or {},
        "rating": record.rating,
        "notes": record.notes,
        "created_at": record.created_at.isoformat(),
        "interpretation_boundary": (
            "Human feedback supports model review; it is not proof of "
            "scientific validation."
        ),
    }
