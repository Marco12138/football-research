"""Analysis task orchestration and API payload assembly."""

from __future__ import annotations

import csv
import gzip
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import io
import json
import logging
from dataclasses import replace
from pathlib import Path
import shutil
from typing import Any
from uuid import uuid4

import pandas as pd

from football_analytics import (
    DenseSegmentConfig,
    InteractionFieldConfig,
    SegmentFilter,
    TrackingConfig,
    VectorFieldConfig,
    run_analysis,
)
from football_analytics.filters import filter_events
from football_analytics.event_value import analyze_event_value
from football_analytics.domain import MatchInfo
from football_analytics.ingestion import (
    load_statsbomb_bundle,
    standardize_tracking_events,
)
from football_analytics.interaction_field import (
    ANIMATION_IMPUTATION_SCHEMA_VERSION,
    DEFAULT_PARAMETER_CANDIDATES,
    build_dense_event_segment,
    build_evaluation_result,
    build_keyframe_pitch_control,
    build_library,
    calibrate_tracking_players,
    calibration_samples,
    classify_evaluation_split,
    compute_interaction_animation,
    evaluate_revision,
    impute_event_snapshot_chunk_frames,
    independent_gate,
    infer_position_groups_from_tracking,
    load_library,
    select_tuning_candidate,
    source_layer_key,
    update_library,
)
from football_analytics.interaction_field.calibration_library import write_library
from football_analytics.interaction_field.imputation import (
    build_statsbomb_actor_history,
)
from football_analytics.interaction_field.role_imputer import load_role_imputer
from football_analytics.metrics import calculate_basic_metrics
from football_analytics.tracking import derive_kinematics, load_tracking_csv
from football_analytics.tracking.models import TrackingSequence
from football_analytics.providers import (
    build_default_registry,
    get_dataset,
    select_skillcorner_tracking_window,
)
from football_analytics.providers.download import download_open_dataset
from football_analytics.tracking.animation import (
    build_tracking_chunk,
    event_snapshot_chunk,
    split_tracking_frames,
)

from ..repositories import AnalysisRepository
from ..cloud_persistence import CloudPersistenceClient
from ..settings import Settings
from .storage import AnalysisStorage


ANIMATION_SCHEMA_VERSION = 2
DENSE_SEGMENT_SCHEMA_VERSION = 2
KEYFRAME_PITCH_CONTROL_SCHEMA_VERSION = 3
SPLIT_RESPONSE_SCHEMA_VERSION = 1
DEFENSIVE_INTERACTION_CHUNK_SIZE = 4


class AnalysisService:
    """Coordinate task metadata, analytics revisions, and private artifacts."""

    def __init__(
        self,
        settings: Settings,
        repository: AnalysisRepository,
        cloud: CloudPersistenceClient | None = None,
    ) -> None:
        self.settings = settings
        self.repository = repository
        self.cloud = cloud
        self.storage = AnalysisStorage(settings)
        self.providers = build_default_registry()
        self._imputation_contexts: OrderedDict[
            tuple[str, int], dict[str, Any]
        ] = OrderedDict()
        self._response_payloads: OrderedDict[tuple[Any, ...], dict[str, Any]] = (
            OrderedDict()
        )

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
            if "events" not in inputs and inputs.get("dataset_id"):
                self._run_tracking_catalog_revision(
                    analysis_id,
                    str(inputs["dataset_id"]),
                    segment=segment,
                    field_config=field_config,
                    mark_running=False,
                )
                return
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
                provenance=inputs.get("provenance"),
                event_value_model_path=self.settings.event_value_model_path,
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
            self._sync_analysis_to_cloud(analysis_id, revision)
        except Exception as exc:
            if self.cloud is not None:
                self.cloud.sync_tree(
                    self.storage.input_dir(analysis_id),
                    f"analyses/{analysis_id}/inputs",
                )
            self.repository.mark_failed(analysis_id, str(exc))

    def run_catalog_dataset(
        self,
        analysis_id: str,
        dataset_id: str,
        download_root: str | Path | None = None,
    ) -> None:
        """Download and analyze one explicitly selected public catalog sample."""
        try:
            logging.getLogger("uvicorn.error").info("Catalog import %s: downloading %s", analysis_id, dataset_id)
            download_open_dataset(
                dataset_id,
                self.settings.project_root,
                download_root=download_root or self.settings.public_download_dir,
            )
            logging.getLogger("uvicorn.error").info("Catalog import %s: download complete; analyzing", analysis_id)
            if get_dataset(dataset_id).provider_id == "statsbomb":
                self._materialize_cloud_catalog_inputs(analysis_id)
                self.run_revision(analysis_id)
                return
            self._run_tracking_catalog_revision(analysis_id, dataset_id)
            logging.getLogger("uvicorn.error").info("Catalog import %s: completed", analysis_id)
        except Exception as exc:
            logging.getLogger("uvicorn.error").exception("Catalog import %s failed", analysis_id)
            self.repository.mark_failed(analysis_id, str(exc))

    def _materialize_cloud_catalog_inputs(self, analysis_id: str) -> None:
        """Copy downloaded catalog files into the R2-restorable input layout."""
        if self.cloud is None:
            return
        record = self.repository.get(analysis_id)
        if record is None:
            raise KeyError(f"Unknown analysis_id: {analysis_id}")
        input_dir = self.storage.input_dir(analysis_id)
        input_dir.mkdir(parents=True, exist_ok=True)
        controlled_names = {
            "events": "events.json",
            "matches": "matches.json",
            "lineups": "lineups.json",
            "three_sixty": "three-sixty.json",
        }
        for key, filename in controlled_names.items():
            source_value = (record.inputs_json or {}).get(key)
            if not isinstance(source_value, str):
                continue
            source = Path(source_value)
            if not source.exists():
                raise FileNotFoundError(f"Catalog input was not downloaded: {source}")
            destination = input_dir / filename
            if source.resolve() != destination.resolve():
                shutil.copy2(source, destination)

    def _run_tracking_catalog_revision(
        self,
        analysis_id: str,
        dataset_id: str,
        *,
        segment: SegmentFilter | None = None,
        field_config: InteractionFieldConfig | None = None,
        mark_running: bool = True,
    ) -> None:
        """Build one tracking catalog revision with synchronized event metrics."""
        record = self._get_or_raise(analysis_id)
        if mark_running:
            self.repository.mark_running(analysis_id)
        segment = segment or SegmentFilter(**record.segment_json)
        field_config = field_config or InteractionFieldConfig(
            **record.model_params_json
        )
        segment.validate()
        field_config.validate()
        descriptor = get_dataset(dataset_id)
        provider = self.providers.get(descriptor.provider_id)
        source = Path(record.inputs_json["dataset_root"])
        native_events = provider.load_events(source)
        window_selection = None
        if descriptor.provider_id == "skillcorner":
            window_selection = select_skillcorner_tracking_window(native_events)
            sequence = provider.load_tracking(
                source,
                max_frames=window_selection.max_frames,
                start_frame=window_selection.start_frame,
            )
        else:
            sequence = provider.load_tracking(source, max_frames=12_000)
        sequence = derive_kinematics(sequence, TrackingConfig(smoothing_window=3))

        if descriptor.provider_id == "metrica":
            match = {
                "match_id": dataset_id,
                "home_team": "Home",
                "away_team": "Away",
                "match_date": None,
                "kick_off": None,
                "home_score": None,
                "away_score": None,
                "competition": "Anonymous sample match",
                "season": "Not disclosed",
            }
            auxiliary = {"native_event_rows": int(len(native_events)), "dynamic_event_rows": None, "phase_rows": None}
            match_info = MatchInfo(**match)
        elif descriptor.provider_id == "skillcorner":
            native_match = provider.load_matches(source)[0]
            home_team = native_match["home_team"]
            away_team = native_match["away_team"]
            match = {
                "match_id": native_match.get("id"),
                "home_team": _provider_team_name(home_team),
                "away_team": _provider_team_name(away_team),
                "match_date": str(native_match.get("date_time") or "")[:10] or None,
                "kick_off": native_match.get("date_time"),
                "home_score": native_match.get("home_team_score"),
                "away_score": native_match.get("away_team_score"),
                "competition": (
                    native_match.get("competition_edition", {})
                    .get("competition", {})
                    .get("name")
                ),
                "season": (
                    native_match.get("competition_edition", {})
                    .get("season", {})
                    .get("name")
                ),
            }
            auxiliary = {
                "native_event_rows": None,
                "dynamic_event_rows": int(len(native_events)),
                "phase_rows": int(len(provider.load_phases(source))),
            }
            match_info = MatchInfo(**match)
        else:
            raise ValueError(
                f"Dataset is not configured as a tracking sample: {dataset_id}"
            )

        sequence = _filter_tracking_sequence(sequence, segment)
        if not sequence.frames:
            raise ValueError("The requested tracking interval contains no frames.")
        event_mapping = standardize_tracking_events(
            descriptor.provider_id,
            native_events,
            sequence,
            match_info,
            pitch_length_metres=(
                float(native_match.get("pitch_length") or 105)
                if descriptor.provider_id == "skillcorner"
                else 105.0
            ),
            pitch_width_metres=(
                float(native_match.get("pitch_width") or 68)
                if descriptor.provider_id == "skillcorner"
                else 68.0
            ),
        )
        events = event_mapping.events
        _attach_primary_standard_events(sequence, events)
        metrics = calculate_basic_metrics(events, match_info)
        metrics["definitions"]["completed_pass"] = (
            "Provider successful pass outcomes are mapped to the common empty-outcome success convention."
        )
        metrics["definitions"]["tracking_event_window"] = (
            "Only provider events whose synchronized start frame is present in this tracking clip are counted."
        )

        revision = int(record.latest_revision) + 1
        output_dir = self.storage.revision_dir(analysis_id, revision)
        provenance = record.inputs_json["provenance"]
        capabilities = {
            **descriptor.capabilities.to_dict(),
            "player_positions": True,
            "interaction_field": True,
            "speed": True,
            "orientation": True,
        }
        segment_payload = {
            "preset": (
                "tracking_clip" if segment.preset == "full_match" else segment.preset
            ),
            "start_second": sequence.frames[0].timestamp,
            "end_second": sequence.frames[-1].timestamp,
            "possession_id": segment.possession_id,
            "label": f"连续位置片段 · {len(sequence.frames)} 帧",
        }
        if window_selection is not None:
            segment_payload["window_selection"] = window_selection.to_dict()
        limitations = list(
            dict.fromkeys(
                list(descriptor.limitations)
                + event_mapping.limitations
                + [
                    (
                        f"This revision covers only the loaded tracking clip "
                        f"({sequence.frames[0].timestamp:.1f}-{sequence.frames[-1].timestamp:.1f}s), not the full match."
                    )
                ]
            )
        )
        if (
            descriptor.provider_id == "skillcorner"
            and len(metrics["key_moment_research_cards"]) < 20
        ):
            limitations.append(
                "The selected open-data window contains fewer than 20 scored research-card moments after exact normalization."
            )
        event_records = _json_records(events)
        result = {
            "analysis_id": analysis_id,
            "status": "completed",
            "revision": revision,
            "match": match,
            "segment": segment_payload,
            "data_source": descriptor.title,
            "provenance": provenance,
            "data_quality": {
                **event_mapping.quality(),
                "linked_360_rows": 0,
                "tracking": sequence.quality,
                **auxiliary,
                "issues": limitations,
            },
            "capabilities": capabilities,
            "players": _sequence_players(sequence),
            "events": event_records,
            "metrics": metrics,
            "visualizations": [],
            "interaction_field": {
                "available": False,
                "frame_by_frame_available": True,
                "reason": (
                    "The aggregate image is not precomputed for tracking-only "
                    "samples; scalar fields are calculated frame by frame."
                ),
                "frame_count_used": len(sequence.frames),
                "parameters": field_config.to_dict(),
                "data_support": {
                    "speed_observations": sequence.quality.get(
                        "kinematics", {}
                    ).get("velocity_observation_count", 0),
                    "direction_observations": sequence.quality.get(
                        "kinematics", {}
                    ).get("velocity_observation_count", 0),
                },
            },
            "summary": [
                (
                    f"已从{descriptor.title}载入{len(sequence.frames)}个连续位置帧；"
                    f"同步映射{len(events)}条片段事件，其中射门{metrics['shot_count']}次。"
                ),
                (
                    "Player names are shown only when the provider roster "
                    "supplies a verified identity mapping."
                ),
            ],
            "limitations": limitations,
            "links": self._links(analysis_id),
        }
        output_dir.mkdir(parents=True, exist_ok=True)
        report = _tracking_report(result)
        self.storage.report_path(analysis_id, revision).write_text(
            report,
            encoding="utf-8",
        )
        self.storage.result_path(analysis_id, revision).write_text(
            json.dumps(result, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        events.to_csv(
            self.storage.tracking_events_path(analysis_id, revision),
            index=False,
        )
        pending = self.storage.tracking_source_path(
            analysis_id,
            revision,
        ).with_name("provider.pending.csv")
        _sequence_to_csv(sequence, pending)
        self.ingest_tracking(
            analysis_id,
            TrackingConfig(smoothing_window=3),
            revision=revision,
            chunk_duration_seconds=10.0,
            source_path=pending,
        )
        self._update_calibration_library_revision(
            analysis_id,
            revision,
            dataset_id,
            source,
            sequence,
            provenance,
        )
        self.repository.mark_completed(
            analysis_id,
            revision,
            match=match,
            capabilities=capabilities,
            segment=result["segment"],
            model_params=field_config.to_dict(),
        )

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
        self._restore_cloud_revision_if_needed(
            analysis_id, selected_revision, required=path
        )
        if not path.exists():
            raise FileNotFoundError("Structured result file is unavailable.")
        cache_key = ("result", analysis_id, selected_revision)
        cached = self._response_payloads.get(cache_key)
        if cached is not None:
            self._response_payloads.move_to_end(cache_key)
            return cached
        payload = json.loads(path.read_text(encoding="utf-8"))
        self._remember_response(cache_key, payload)
        return payload

    def load_result_summary(
        self,
        analysis_id: str,
        revision: int | None = None,
    ) -> dict[str, Any]:
        """Return the analysis result without the large event collection."""
        result = self.load_result(analysis_id, revision)
        selected_revision = int(result["revision"])
        cache_key = ("result-summary", analysis_id, selected_revision)
        cached = self._response_payloads.get(cache_key)
        if cached is not None:
            self._response_payloads.move_to_end(cache_key)
            return cached
        events = result.get("events") or []
        payload = {key: value for key, value in result.items() if key != "events"}
        payload["event_collection"] = {
            "available": bool(events),
            "total_events": len(events),
            "default_page_size": 250,
            "endpoint": (
                f"/api/football/analyses/{analysis_id}/results/events"
                f"?revision={selected_revision}"
            ),
        }
        payload["response_mode"] = "summary"
        payload["split_response_schema_version"] = SPLIT_RESPONSE_SCHEMA_VERSION
        self._remember_response(cache_key, payload)
        return payload

    def load_result_events(
        self,
        analysis_id: str,
        revision: int | None = None,
        *,
        offset: int = 0,
        limit: int = 250,
    ) -> dict[str, Any]:
        """Return one deterministic page of normalized match events."""
        result = self.load_result(analysis_id, revision)
        events = result.get("events") or []
        start = max(0, int(offset))
        page_size = max(1, min(500, int(limit)))
        end = min(len(events), start + page_size)
        return {
            "analysis_id": analysis_id,
            "revision": int(result["revision"]),
            "offset": start,
            "limit": page_size,
            "returned": max(0, end - start),
            "total_events": len(events),
            "has_more": end < len(events),
            "events": events[start:end],
            "split_response_schema_version": SPLIT_RESPONSE_SCHEMA_VERSION,
        }

    def load_event_value(
        self,
        analysis_id: str,
        revision: int | None = None,
    ) -> dict[str, Any]:
        """Return embedded or lazily computed event-only xT evidence."""
        record = self._get_or_raise(analysis_id)
        selected_revision = revision or int(record.latest_revision)
        result = self.load_result(analysis_id, selected_revision)
        embedded = result.get("event_value")
        if embedded and embedded.get("available"):
            return {
                "analysis_id": analysis_id,
                "revision": selected_revision,
                "computed_on_demand": False,
                **embedded,
            }
        inputs = record.inputs_json
        if "events" not in inputs or not self.settings.event_value_model_path.exists():
            return {
                "analysis_id": analysis_id,
                "revision": selected_revision,
                "available": False,
                "computed_on_demand": False,
                "reason": (
                    "This analysis has no compatible StatsBomb events or the "
                    "versioned event-value artifact is unavailable."
                ),
                "limitations": [
                    "Event xT is currently validated only for standardized StatsBomb events."
                ],
            }
        bundle = load_statsbomb_bundle(
            events_path=inputs["events"],
            matches_path=inputs.get("matches"),
            lineups_path=inputs.get("lineups"),
            three_sixty_path=inputs.get("three_sixty"),
            match_id=(
                int(inputs["match_id"])
                if inputs.get("match_id") is not None
                else self.settings.sample_match_id if record.source == "sample" else None
            ),
        )
        segment_data = {
            key: value
            for key, value in result["segment"].items()
            if key in {"preset", "start_second", "end_second", "possession_id"}
        }
        selected_events = filter_events(
            bundle.events, SegmentFilter(**segment_data)
        )
        payload, _ = analyze_event_value(
            selected_events,
            self.settings.event_value_model_path,
            match_id=bundle.match.match_id,
        )
        return {
            "analysis_id": analysis_id,
            "revision": selected_revision,
            "computed_on_demand": True,
            **payload,
        }

    def load_defensive_interaction(
        self,
        analysis_id: str,
        revision: int | None = None,
        anchor_frame: int | None = None,
    ) -> dict[str, Any]:
        """Return and cache the complete legacy Phase-2 response."""
        record = self._get_or_raise(analysis_id)
        selected_revision = revision or int(record.latest_revision)
        cache_key = (
            "defensive-interaction",
            analysis_id,
            selected_revision,
            anchor_frame,
        )
        cached = self._response_payloads.get(cache_key)
        if cached is not None:
            self._response_payloads.move_to_end(cache_key)
            return cached
        payload = self._build_defensive_interaction_payload(
            analysis_id,
            revision=selected_revision,
            anchor_frame=anchor_frame,
        )
        self._remember_response(cache_key, payload)
        return payload

    def _build_defensive_interaction_payload(
        self,
        analysis_id: str,
        revision: int | None = None,
        anchor_frame: int | None = None,
    ) -> dict[str, Any]:
        """Return the evidence-gated Metrica Phase-2 sequence and metrics."""
        record = self._get_or_raise(analysis_id)
        selected_revision = revision or int(record.latest_revision)
        if selected_revision <= 0:
            raise RuntimeError("Analysis has no completed revision.")
        self.load_result(analysis_id, selected_revision)
        dataset_id = str(record.inputs_json.get("dataset_id") or "")
        supported = {
            "metrica-sample-game-1",
            "metrica-sample-game-2",
            "metrica-sample-game-3",
        }
        if dataset_id not in supported:
            raise ValueError(
                "Defensive Interaction Phase 2 is available only for the three "
                "Metrica samples; other providers are not pooled."
            )
        sequence_path = self.storage.defensive_interaction_sequence_path(
            dataset_id, anchor_frame
        )
        report_path = self.storage.defensive_interaction_report_path()
        legacy_sequence = self.storage.defensive_interaction_sequence_path()
        if (
            not sequence_path.exists()
            and dataset_id == "metrica-sample-game-3"
            and anchor_frame is None
            and legacy_sequence.exists()
        ):
            sequence_path = legacy_sequence
        if not sequence_path.exists():
            _build_metrica_defensive_sequence(
                self.storage,
                dataset_id,
                anchor_frame,
            )
        if not sequence_path.exists() or not report_path.exists():
            raise FileNotFoundError(
                "Defensive Interaction Phase-2 artifacts are unavailable."
            )
        sequence = _read_replay_json(sequence_path)
        raw_root = (
            self.settings.project_root
            / "data"
            / "downloads"
            / "metrica"
            / dataset_id.removeprefix("metrica-")
        )
        if "marking_network" not in sequence and raw_root.exists():
            sequence_path = _build_metrica_defensive_sequence(
                self.storage,
                dataset_id,
                anchor_frame,
            )
            sequence = _read_replay_json(sequence_path)
        report = json.loads(report_path.read_text(encoding="utf-8"))
        if sequence.get("dataset_id") != dataset_id:
            raise ValueError(
                "Defensive Interaction artifact dataset does not match analysis."
            )
        ablation = _defensive_ablation_rows(
            self.storage.defensive_interaction_ablation_path(),
            dataset_id.removeprefix("metrica-"),
        )
        held_out_metrics = _defensive_cv_rows(
            self.storage.defensive_interaction_cross_validation_path(),
            dataset_id.removeprefix("metrica-"),
        )
        causal_skillcorner = (
            self.storage.defensive_interaction_skillcorner_causal_report_path()
        )
        skillcorner_replication = _skillcorner_replication_summary(
            causal_skillcorner
            if causal_skillcorner.exists()
            else self.storage.defensive_interaction_skillcorner_report_path()
        )
        metrica_causal = _metrica_causal_summary(
            self.storage.causal_phase2_report_path()
        )
        sequence_frames = _enrich_defensive_sequence_frames(
            sequence.get("frames", [])
        )
        return {
            **sequence,
            "frames": sequence_frames,
            "analysis_id": analysis_id,
            "revision": selected_revision,
            "available": True,
            "status": "completed",
            "model": {
                **(report.get("model") or {}),
                "selected_distance_scales_metres": report.get(
                    "selected_distance_scales_metres", {}
                ),
            },
            "evaluation": {
                "gate": report.get("gate", {}),
                "independent_test_metrics": report.get(
                    "independent_test_metrics", []
                ),
                "selected_match_held_out_metrics": held_out_metrics,
                "cross_validation_one_second_mean_rmse": report.get(
                    "cross_validation_one_second_mean_rmse", {}
                ),
                "ablation": ablation,
                "metrica_causal": metrica_causal,
                "skillcorner_replication": skillcorner_replication,
            },
            "links": {
                "self": (
                    f"/api/football/analyses/{analysis_id}/"
                    "defensive-interaction"
                    + (f"?anchor_frame={anchor_frame}" if anchor_frame is not None else "")
                ),
                "detail_page": f"/analyses/{analysis_id}",
            },
        }

    def load_defensive_interaction_manifest(
        self,
        analysis_id: str,
        revision: int | None = None,
        anchor_frame: int | None = None,
    ) -> dict[str, Any]:
        """Return compact Phase-2 metadata and deterministic frame chunk links."""
        payload = self.load_defensive_interaction(
            analysis_id,
            revision=revision,
            anchor_frame=anchor_frame,
        )
        frames = payload.get("frames") or []
        chunks = []
        for index, start in enumerate(range(0, len(frames), DEFENSIVE_INTERACTION_CHUNK_SIZE)):
            end = min(len(frames), start + DEFENSIVE_INTERACTION_CHUNK_SIZE)
            first = frames[start]
            last = frames[end - 1]
            chunk_id = f"phase2-{index:04d}"
            chunks.append(
                {
                    "chunk_id": chunk_id,
                    "start_index": start,
                    "end_index": end - 1,
                    "frame_count": end - start,
                    "start_timestamp": first.get("timestamp"),
                    "end_timestamp": last.get("timestamp"),
                    "url": (
                        f"/api/football/analyses/{analysis_id}/"
                        f"defensive-interaction/chunks/{chunk_id}"
                        f"?revision={payload['revision']}"
                        + (
                            f"&anchor_frame={anchor_frame}"
                            if anchor_frame is not None
                            else ""
                        )
                    ),
                }
            )
        players: dict[str, dict[str, Any]] = {}
        for frame in frames:
            for player in frame.get("players") or []:
                player_id = str(player.get("id") or "")
                if player_id and player_id not in players:
                    players[player_id] = {
                        "id": player_id,
                        "name": player.get("name") or player_id,
                        "team": player.get("team"),
                    }
            for force in frame.get("forces") or []:
                player_id = str(force.get("player_id") or "")
                if player_id:
                    players.setdefault(
                        player_id,
                        {"id": player_id, "name": player_id, "team": None},
                    )["position_group"] = force.get("position_group")
        manifest = {key: value for key, value in payload.items() if key != "frames"}
        manifest["evaluation"] = {
            key: value
            for key, value in (payload.get("evaluation") or {}).items()
            if key != "independent_test_metrics"
        }
        manifest.update(
            {
                "frame_count": len(frames),
                "total_frames": len(frames),
                "chunk_size": DEFENSIVE_INTERACTION_CHUNK_SIZE,
                "chunks": chunks,
                "player_options": list(players.values()),
                "response_mode": "manifest",
                "split_response_schema_version": SPLIT_RESPONSE_SCHEMA_VERSION,
            }
        )
        manifest.setdefault("links", {})["legacy_full_response"] = (
            f"/api/football/analyses/{analysis_id}/defensive-interaction"
        )
        manifest["links"]["evaluation_detail"] = (
            f"/api/football/analyses/{analysis_id}/"
            f"defensive-interaction/evaluation?revision={payload['revision']}"
            + (
                f"&anchor_frame={anchor_frame}"
                if anchor_frame is not None
                else ""
            )
        )
        return manifest

    def load_defensive_interaction_evaluation(
        self,
        analysis_id: str,
        revision: int | None = None,
        anchor_frame: int | None = None,
    ) -> dict[str, Any]:
        """Return detailed Phase-2 evaluation evidence outside the frame manifest."""
        payload = self.load_defensive_interaction(
            analysis_id,
            revision=revision,
            anchor_frame=anchor_frame,
        )
        return {
            "analysis_id": analysis_id,
            "revision": int(payload["revision"]),
            "evaluation": payload.get("evaluation") or {},
            "split_response_schema_version": SPLIT_RESPONSE_SCHEMA_VERSION,
        }

    def load_defensive_interaction_chunk(
        self,
        analysis_id: str,
        chunk_id: str,
        revision: int | None = None,
        anchor_frame: int | None = None,
    ) -> dict[str, Any]:
        """Return one frame chunk without resampling or changing frame values."""
        if not chunk_id.startswith("phase2-") or not chunk_id[7:].isdigit():
            raise ValueError("Invalid defensive-interaction chunk ID.")
        payload = self.load_defensive_interaction(
            analysis_id,
            revision=revision,
            anchor_frame=anchor_frame,
        )
        chunk_index = int(chunk_id[7:])
        start = chunk_index * DEFENSIVE_INTERACTION_CHUNK_SIZE
        frames = payload.get("frames") or []
        if start >= len(frames):
            raise FileNotFoundError("Defensive-interaction chunk is unavailable.")
        end = min(len(frames), start + DEFENSIVE_INTERACTION_CHUNK_SIZE)
        return {
            "analysis_id": analysis_id,
            "revision": int(payload["revision"]),
            "chunk_id": chunk_id,
            "start_index": start,
            "end_index": end - 1,
            "frame_count": end - start,
            "total_frames": len(frames),
            "frames": frames[start:end],
            "split_response_schema_version": SPLIT_RESPONSE_SCHEMA_VERSION,
        }

    def _remember_response(
        self,
        key: tuple[Any, ...],
        payload: dict[str, Any],
    ) -> None:
        """Retain a small in-process LRU of immutable analysis responses."""
        self._response_payloads[key] = payload
        self._response_payloads.move_to_end(key)
        while len(self._response_payloads) > 12:
            self._response_payloads.popitem(last=False)

    def load_marking_network(
        self,
        analysis_id: str,
        revision: int | None = None,
        anchor_frame: int | None = None,
    ) -> dict[str, Any]:
        """Return the additive marking-network view for one Metrica sequence."""
        sequence = self.load_defensive_interaction(
            analysis_id,
            revision=revision,
            anchor_frame=anchor_frame,
        )
        marking = sequence.get("marking_network")
        if not marking:
            return {
                "analysis_id": analysis_id,
                "revision": sequence["revision"],
                "available": False,
                "status": "data_insufficient",
                "frames": [],
                "limitations": [
                    "The cached sequence predates marking-network generation and native tracking is unavailable for rebuilding."
                ],
            }
        frames = [
            {
                "frame_id": frame.get("frame_id"),
                "timestamp": frame.get("timestamp"),
                "possession_team": frame.get("possession_team"),
                "defending_team": frame.get("defending_team"),
                "marking_network": frame.get("marking_network"),
            }
            for frame in sequence.get("frames", [])
        ]
        return {
            "analysis_id": analysis_id,
            "revision": sequence["revision"],
            "available": True,
            "status": "completed",
            "dataset_id": sequence.get("dataset_id"),
            "anchor_event": sequence.get("anchor_event"),
            "selected_defender_id": sequence.get("selected_defender_id"),
            "frame_count": len(frames),
            "frames": frames,
            "marking_network": marking,
            "limitations": [
                item
                for item in sequence.get("limitations", [])
                if "Marking-network" in item or "Low-speed" in item
            ],
            "links": {
                "self": f"/api/football/analyses/{analysis_id}/marking-network",
                "defensive_interaction": f"/api/football/analyses/{analysis_id}/defensive-interaction",
            },
        }

    def load_trajectory_comparison(
        self,
        analysis_id: str,
        revision: int | None = None,
        *,
        anchor_frame: int | None = None,
        entity_type: str = "player",
        entity_id: str | None = None,
        horizon_seconds: float = 1.0,
    ) -> dict[str, Any]:
        """Return one native-time CV/CA/interaction trajectory comparison."""
        from football_analytics.config import TrajectoryBaselineConfig
        from football_analytics.defensive_forces import (
            derive_causal_velocities,
            infer_position_groups,
            load_game_arrays,
        )
        from football_analytics.defensive_forces_phase2 import (
            infer_possession_event_first,
            load_metrica_events,
        )
        from football_analytics.trajectory_baseline import build_comparison_payload

        record = self._get_or_raise(analysis_id)
        selected_revision = revision or int(record.latest_revision)
        if selected_revision <= 0:
            raise RuntimeError("Analysis has no completed revision.")
        dataset_id = str(record.inputs_json.get("dataset_id") or "")
        supported = {
            "metrica-sample-game-1",
            "metrica-sample-game-2",
            "metrica-sample-game-3",
        }
        if dataset_id not in supported:
            raise ValueError(
                "Trajectory comparison is available only for the three Metrica samples."
            )
        config = TrajectoryBaselineConfig()
        config.validate()
        if float(horizon_seconds) not in config.horizons_seconds:
            raise ValueError("Unsupported trajectory horizon")
        game_id = dataset_id.removeprefix("metrica-")
        raw_root = self.settings.project_root / "data" / "downloads" / "metrica" / game_id
        if not raw_root.exists():
            raise FileNotFoundError("Native Metrica tracking is unavailable locally.")
        game = load_game_arrays(raw_root)
        native_events = load_metrica_events(raw_root)
        groups = infer_position_groups(game)
        possession = infer_possession_event_first(game, native_events)
        sequence_path = self.storage.defensive_interaction_sequence_path(
            dataset_id, anchor_frame
        )
        if not sequence_path.exists():
            _build_metrica_defensive_sequence(self.storage, dataset_id, anchor_frame)
        sequence = _read_replay_json(sequence_path)
        selected_anchor = int(
            anchor_frame
            if anchor_frame is not None
            else sequence.get("anchor_event", {}).get("frame_id")
        )
        matches = [
            index for index, frame in enumerate(game.frame)
            if int(frame) == selected_anchor
        ]
        if not matches:
            raise ValueError("Selected anchor frame is not present in native tracking.")
        start_index = matches[0]
        if entity_type == "player":
            selected_entity = entity_id or sequence.get("selected_defender_id")
            if selected_entity not in game.player_ids:
                raise ValueError("Selected player is unavailable in this match.")
            entity_index = game.player_ids.index(selected_entity)
        elif entity_type == "ball":
            selected_entity = "ball"
            entity_index = None
        else:
            raise ValueError("entity_type must be 'player' or 'ball'")
        report = json.loads(
            self.storage.defensive_interaction_report_path().read_text(encoding="utf-8")
        )
        suites: dict[float, Any] = {}
        causal_suites: dict[float, Any] = {}
        causal_velocity = None
        if entity_type == "player" and horizon_seconds <= 1.0:
            for checkpoint in config.horizons_seconds:
                if checkpoint > horizon_seconds or checkpoint > 1.0:
                    continue
                model_path = self.storage.trajectory_model_path(dataset_id, checkpoint)
                if model_path.exists():
                    suites[float(checkpoint)] = json.loads(
                        model_path.read_text(encoding="utf-8")
                    )
                causal_model_path = self.storage.causal_phase2_model_path(
                    dataset_id, checkpoint
                )
                if causal_model_path.exists():
                    causal_suites[float(checkpoint)] = json.loads(
                        causal_model_path.read_text(encoding="utf-8")
                    )
            if causal_suites:
                causal_velocity = derive_causal_velocities(
                    game.xy,
                    game.timestamp,
                    periods=game.period,
                    history_seconds=0.2,
                    max_speed=12.0,
                )
        calibration_path = self.storage.trajectory_calibration_path()
        calibration = (
            json.loads(calibration_path.read_text(encoding="utf-8"))
            if calibration_path.exists()
            else {}
        )
        ranges = _trajectory_ranges(
            calibration,
            game_id,
            entity_type,
            float(horizon_seconds),
        )
        causal_calibration_path = self.storage.causal_trajectory_calibration_path()
        if entity_type == "player" and causal_calibration_path.exists():
            causal_calibration = json.loads(
                causal_calibration_path.read_text(encoding="utf-8")
            )
            ranges.update(_trajectory_ranges(
                causal_calibration,
                game_id,
                entity_type,
                float(horizon_seconds),
            ))
        payload = build_comparison_payload(
            game,
            start_index=start_index,
            entity_type=entity_type,
            entity_index=entity_index,
            horizon_seconds=float(horizon_seconds),
            config=config,
            interaction_context={
                "groups": groups,
                "possession": possession,
                "scales": report.get("selected_distance_scales_metres"),
                "suites": suites,
                "causal_suites": causal_suites,
                "causal_velocity": causal_velocity,
            },
            empirical_ranges=ranges,
        )
        summary_path = self.storage.trajectory_summary_path()
        causal_report_path = self.storage.causal_phase2_report_path()
        causal_calibration_summary_path = (
            self.storage.causal_trajectory_summary_path()
        )
        payload.update({
            "analysis_id": analysis_id,
            "revision": selected_revision,
            "dataset_id": dataset_id,
            "anchor_frame": selected_anchor,
            "entity_options": [
                {"id": player_id, "team": team, "position_group": groups.get(player_id)}
                for player_id, team in zip(game.player_ids, game.teams)
            ],
            "evaluation_summary": (
                json.loads(summary_path.read_text(encoding="utf-8"))
                if summary_path.exists() else None
            ),
            "causal_phase2_evaluation": (
                json.loads(causal_report_path.read_text(encoding="utf-8"))
                if causal_report_path.exists() else None
            ),
            "causal_uncertainty_summary": (
                json.loads(causal_calibration_summary_path.read_text(encoding="utf-8"))
                if causal_calibration_summary_path.exists() else None
            ),
            "provenance": {
                "source": "Metrica Sports Sample Data",
                "split": "leave_one_complete_match_out",
                "raw_predictions_clipped_for_metrics": False,
                "phase2_causal_velocity": "strictly_causal_trailing_ols_0.2s",
            },
        })
        return payload

    def load_event_tracking_alignment(
        self,
        analysis_id: str,
        revision: int | None = None,
        *,
        frame_id: int | None = None,
        event_id: str | None = None,
    ) -> dict[str, Any]:
        """Return source-preserving event-to-tracking alignment evidence."""
        record = self._get_or_raise(analysis_id)
        selected_revision = revision or int(record.latest_revision)
        if selected_revision <= 0:
            raise RuntimeError("Analysis has no completed revision.")
        dataset_id = str(record.inputs_json.get("dataset_id") or "")
        path = self.storage.event_tracking_alignment_path(dataset_id)
        if not path.exists():
            raise FileNotFoundError(
                "Event-to-tracking alignment audit has not been generated locally."
            )
        artifact = json.loads(path.read_text(encoding="utf-8"))
        rows = list(artifact.get("rows") or [])
        selected: list[dict[str, Any]] = []
        if event_id:
            selected = [row for row in rows if str(row.get("event_id")) == event_id]
            if not selected:
                raise ValueError("Requested event_id is unavailable in the alignment audit.")
        elif frame_id is not None:
            applicable = [
                row for row in rows
                if row.get("documented_frame") is not None
            ]
            if applicable:
                distance = min(
                    abs(int(row["documented_frame"]) - int(frame_id))
                    for row in applicable
                )
                selected = [
                    row for row in applicable
                    if abs(int(row["documented_frame"]) - int(frame_id)) == distance
                ]
        cross_game_path = self.storage.event_tracking_alignment_summary_path()
        cross_game = (
            json.loads(cross_game_path.read_text(encoding="utf-8"))
            if cross_game_path.exists()
            else None
        )
        return {
            "schema_version": 1,
            "analysis_id": analysis_id,
            "revision": selected_revision,
            "dataset_id": dataset_id,
            "data_mode": artifact.get("data_mode", "continuous_tracking"),
            "summary": artifact.get("summary") or {},
            "selected_events": selected,
            "parameters": artifact.get("parameters") or {},
            "limitations": artifact.get("limitations") or [],
            "cross_game_summary": cross_game,
            "provenance": {
                "source": "Metrica Sports Sample Data",
                "documented_event_frame_preserved": True,
                "refined_frame_is_audit_only": True,
            },
        }

    def report_path(
        self,
        analysis_id: str,
        revision: int | None = None,
    ) -> Path:
        """Resolve one completed Markdown report."""
        record = self._get_or_raise(analysis_id)
        selected_revision = revision or int(record.latest_revision)
        path = self.storage.report_path(analysis_id, selected_revision)
        self._restore_cloud_revision_if_needed(
            analysis_id, selected_revision, required=path
        )
        if selected_revision <= 0 or not path.exists():
            raise FileNotFoundError("Markdown report is unavailable.")
        return path

    def key_moments_csv(
        self,
        analysis_id: str,
        revision: int | None = None,
    ) -> str:
        """Build a UTF-8 CSV export of scored key-moment research cards."""
        result = self.load_result(analysis_id, revision)
        selected_revision = int(result["revision"])
        feedback = self.list_model_feedback(
            analysis_id,
            selected_revision,
        )
        feedback_by_frame: dict[str, list[dict[str, Any]]] = {}
        for row in feedback:
            frame_id = row.get("frame_id")
            if frame_id:
                feedback_by_frame.setdefault(str(frame_id), []).append(row)

        fieldnames = [
            "analysis_id",
            "revision",
            "match_id",
            "home_team",
            "away_team",
            "event_id",
            "timestamp",
            "clock",
            "elapsed_seconds",
            "team",
            "player",
            "event_type",
            "importance_score",
            "score_breakdown",
            "reason_codes",
            "reason_labels",
            "context_before_seconds",
            "context_after_seconds",
            "possession_id",
            "summary",
            "review_status",
            "review_count",
        ]
        output = io.StringIO()
        writer = csv.DictWriter(output, fieldnames=fieldnames)
        writer.writeheader()
        match = result["match"]
        cards = result.get("metrics", {}).get(
            "key_moment_research_cards",
            [],
        )
        for card in cards:
            reviews = feedback_by_frame.get(str(card["event_id"]), [])
            writer.writerow(
                {
                    "analysis_id": analysis_id,
                    "revision": selected_revision,
                    "match_id": match.get("match_id"),
                    "home_team": match.get("home_team"),
                    "away_team": match.get("away_team"),
                    "event_id": card.get("event_id"),
                    "timestamp": card.get("timestamp"),
                    "clock": card.get("clock"),
                    "elapsed_seconds": card.get("elapsed_seconds"),
                    "team": card.get("team"),
                    "player": card.get("player"),
                    "event_type": card.get("event_type"),
                    "importance_score": card.get("importance_score"),
                    "score_breakdown": json.dumps(
                        card.get("score_breakdown", {}),
                        ensure_ascii=False,
                        sort_keys=True,
                    ),
                    "reason_codes": "|".join(
                        card.get("reason_codes", [])
                    ),
                    "reason_labels": "|".join(
                        card.get("reason_labels", [])
                    ),
                    "context_before_seconds": card.get(
                        "context_before_seconds"
                    ),
                    "context_after_seconds": card.get(
                        "context_after_seconds"
                    ),
                    "possession_id": card.get("possession_id"),
                    "summary": card.get("summary"),
                    "review_status": (
                        reviews[0]["rating"]
                        if reviews
                        else "not_reviewed"
                    ),
                    "review_count": len(reviews),
                }
            )
        return "\ufeff" + output.getvalue()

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
        self._sync_revision_to_cloud(analysis_id, selected_revision)
        return animation

    def load_dense_segment(
        self,
        analysis_id: str,
        event_id: str,
        revision: int | None = None,
        before_seconds: float = 10.0,
        after_seconds: float = 2.0,
    ) -> dict[str, Any]:
        """Build or load all observed event snapshots around one anchor."""
        record = self._get_or_raise(analysis_id)
        selected_revision = revision or int(record.latest_revision)
        result = self.load_result(analysis_id, selected_revision)
        inputs = record.inputs_json
        if "events" not in inputs:
            return {
                "schema_version": DENSE_SEGMENT_SCHEMA_VERSION,
                "analysis_id": analysis_id,
                "revision": selected_revision,
                "available": False,
                "status": "insufficient_data",
                "reason": (
                    "This analysis has no StatsBomb event input; dense "
                    "event-snapshot playback is unavailable."
                ),
                "anchor_event_id": event_id,
                "data_mode": "dense_event_snapshot",
                "frame_count": 0,
                "distinct_timestamp_count": 0,
                "maximum_gap_seconds": None,
                "frames": [],
                "event_chain": [],
                "coverage": {
                    "continuous_tracking": bool(
                        result.get("capabilities", {}).get(
                            "continuous_tracking"
                        )
                    ),
                    "interpolated_frame_count": 0,
                    "anonymous_trajectories_created": False,
                },
                "limitations": [
                    "Dense event playback requires provider event records."
                ],
            }

        segment_config = DenseSegmentConfig()
        segment_config.validate()
        field_parameters = (
            result.get("interaction_field", {}).get("parameters")
            or record.model_params_json
            or InteractionFieldConfig().to_dict()
        )
        field_config = InteractionFieldConfig(**field_parameters)
        cache_material = json.dumps(
            {
                "schema_version": DENSE_SEGMENT_SCHEMA_VERSION,
                "event_id": event_id,
                "before_seconds": round(before_seconds, 6),
                "after_seconds": round(after_seconds, 6),
                "field_parameters": field_config.to_dict(),
                "segment_parameters": segment_config.to_dict(),
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        cache_key = hashlib.sha256(
            cache_material.encode("utf-8")
        ).hexdigest()[:24]
        path = self.storage.dense_segment_path(
            analysis_id,
            selected_revision,
            cache_key,
        )
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))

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
        dense = build_dense_event_segment(
            bundle.events,
            bundle.raw_events,
            bundle.three_sixty,
            bundle.match,
            field_config,
            event_id,
            before_seconds=before_seconds,
            after_seconds=after_seconds,
            segment_config=segment_config,
        )
        dense.update(
            {
                "schema_version": DENSE_SEGMENT_SCHEMA_VERSION,
                "analysis_id": analysis_id,
                "revision": selected_revision,
            }
        )
        _write_json_atomic(path, dense)
        self._sync_revision_to_cloud(analysis_id, selected_revision)
        return dense

    def load_keyframe_pitch_control(
        self,
        analysis_id: str,
        event_id: str,
        revision: int | None = None,
        model_version: str = "v2",
        impute_missing: bool = False,
    ) -> dict[str, Any]:
        """Build one observed key frame with v1 or arrival-time v2 layers."""
        record = self._get_or_raise(analysis_id)
        selected_revision = revision or int(record.latest_revision)
        if selected_revision <= 0:
            raise RuntimeError("Analysis has no completed revision.")
        if model_version not in {"v1", "v2"}:
            raise ValueError("model_version must be 'v1' or 'v2'.")
        result = self.load_result(analysis_id, selected_revision)
        inputs = record.inputs_json
        field_parameters = dict(
            result.get("interaction_field", {}).get("parameters")
            or record.model_params_json
            or InteractionFieldConfig().to_dict()
        )
        field_parameters["model_version"] = model_version
        field_config = InteractionFieldConfig(**field_parameters)
        field_config.validate()
        tracking_path = self.storage.tracking_source_path(
            analysis_id, selected_revision
        )
        tracking_fingerprint = None
        if tracking_path.exists():
            stat = tracking_path.stat()
            tracking_fingerprint = f"{stat.st_size}:{stat.st_mtime_ns}"
        tracking_events_path = self.storage.tracking_events_path(
            analysis_id, selected_revision
        )
        tracking_events_fingerprint = None
        if tracking_events_path.exists():
            stat = tracking_events_path.stat()
            tracking_events_fingerprint = f"{stat.st_size}:{stat.st_mtime_ns}"
        library_path = self.storage.calibration_library_path()
        calibration_library, calibration_library_limitations = load_library(
            library_path
        )
        library_fingerprint = None
        if library_path.exists():
            stat = library_path.stat()
            library_fingerprint = f"{stat.st_size}:{stat.st_mtime_ns}"
        role_imputer = None
        role_imputer_limitations: list[str] = []
        role_imputer_fingerprint = None
        if impute_missing:
            role_path = self.storage.role_imputer_path()
            role_imputer, role_imputer_limitations = load_role_imputer(role_path)
            if role_path.exists():
                stat = role_path.stat()
                role_imputer_fingerprint = f"{stat.st_size}:{stat.st_mtime_ns}"
        cache_material = json.dumps(
            {
                "schema_version": KEYFRAME_PITCH_CONTROL_SCHEMA_VERSION,
                "event_id": event_id,
                "model": field_config.to_dict(),
                "impute_missing": bool(impute_missing),
                "tracking_fingerprint": tracking_fingerprint,
                "tracking_events_fingerprint": tracking_events_fingerprint,
                "calibration_library_fingerprint": library_fingerprint,
                "role_imputer_fingerprint": role_imputer_fingerprint,
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        cache_key = hashlib.sha256(cache_material.encode("utf-8")).hexdigest()[:24]
        path = self.storage.keyframe_pitch_control_path(
            analysis_id, selected_revision, cache_key
        )
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))

        tracking = None
        if tracking_path.exists():
            tracking = derive_kinematics(
                load_tracking_csv(tracking_path), TrackingConfig()
            )
        if "events" in inputs:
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
            events = bundle.events
            three_sixty = bundle.three_sixty
            lineups = bundle.lineups
            match_info = bundle.match
        elif tracking_events_path.exists() and tracking is not None:
            events = pd.read_csv(tracking_events_path)
            three_sixty = {}
            match_info = MatchInfo(**result["match"])
            lineups = _tracking_provider_lineups(
                str(inputs.get("dataset_id") or ""),
                Path(inputs.get("dataset_root") or "."),
                self.providers,
            )
        else:
            return {
                "schema_version": KEYFRAME_PITCH_CONTROL_SCHEMA_VERSION,
                "analysis_id": analysis_id,
                "revision": selected_revision,
                "available": False,
                "status": "insufficient_data",
                "event_id": event_id,
                "model_version": model_version,
                "frames": [],
                "players": [],
                "visible_player_count": 0,
                "total_expected": 22,
                "limitations": [
                    "Key-frame pitch control requires synchronized provider events and tracking positions."
                ],
            }
        dataset_id = str(inputs.get("dataset_id") or "")
        library_source = source_layer_key(
            (result.get("provenance") or {}).get("provider"), dataset_id
        )
        position_group_overrides = _position_group_overrides(
            dataset_id,
            _position_names_by_player(lineups),
            tracking,
        )
        payload = build_keyframe_pitch_control(
            events,
            three_sixty,
            lineups,
            match_info,
            event_id,
            field_config,
            impute_missing=impute_missing,
            tracking=tracking,
            calibration_library=calibration_library,
            calibration_library_limitations=calibration_library_limitations,
            library_source=library_source,
            position_group_overrides=position_group_overrides,
            role_imputer=role_imputer,
            role_imputer_limitations=role_imputer_limitations,
        )
        payload.update(
            {
                "schema_version": KEYFRAME_PITCH_CONTROL_SCHEMA_VERSION,
                "analysis_id": analysis_id,
                "revision": selected_revision,
            }
        )
        _write_json_atomic(path, payload)
        self._sync_revision_to_cloud(analysis_id, selected_revision)
        return payload

    def rebuild_calibration_library(
        self,
        *,
        write: bool = True,
    ) -> dict[str, Any]:
        """Rebuild detected-only priors from completed tracking revisions."""
        source_revisions: list[dict[str, Any]] = []
        limitations: list[str] = []
        for record in self.repository.list_recent(limit=10000):
            if not (
                record.source.startswith("catalog:skillcorner-")
                or record.source.startswith("catalog:metrica-")
            ):
                continue
            dataset_id = str(record.inputs_json.get("dataset_id") or "")
            source = Path(record.inputs_json.get("dataset_root") or ".")
            for revision in range(1, int(record.latest_revision) + 1):
                result_path = self.storage.result_path(
                    record.analysis_id, revision
                )
                tracking_path = self.storage.tracking_source_path(
                    record.analysis_id, revision
                )
                if not result_path.exists() or not tracking_path.exists():
                    continue
                try:
                    result = json.loads(result_path.read_text(encoding="utf-8"))
                    if result.get("status") != "completed":
                        continue
                    sequence = derive_kinematics(
                        load_tracking_csv(tracking_path),
                        TrackingConfig(smoothing_window=3),
                    )
                    if (
                        dataset_id.startswith("skillcorner-match-")
                        and not _has_provider_detection_evidence(sequence)
                    ):
                        limitations.append(
                            f"Skipped {record.analysis_id}:{revision}: stored SkillCorner revision predates provider detection provenance."
                        )
                        continue
                    source_revisions.append(
                        self._calibration_revision_payload(
                            record.analysis_id,
                            revision,
                            dataset_id,
                            source,
                            sequence,
                            result.get("provenance") or {},
                        )
                    )
                except (OSError, ValueError, json.JSONDecodeError) as exc:
                    limitations.append(
                        f"Skipped {record.analysis_id}:{revision}: {exc}"
                    )
        payload = build_library(source_revisions, limitations=limitations)
        if write:
            write_library(self.storage.calibration_library_path(), payload)
        return payload

    def _update_calibration_library_revision(
        self,
        analysis_id: str,
        revision: int,
        dataset_id: str,
        source: Path,
        sequence: TrackingSequence,
        provenance: dict[str, Any],
    ) -> dict[str, Any]:
        """Increment the library once for one immutable tracking revision."""
        source_revision = self._calibration_revision_payload(
            analysis_id,
            revision,
            dataset_id,
            source,
            sequence,
            provenance,
        )
        return update_library(
            self.storage.calibration_library_path(), source_revision
        )

    def _calibration_revision_payload(
        self,
        analysis_id: str,
        revision: int,
        dataset_id: str,
        source: Path,
        sequence: TrackingSequence,
        provenance: dict[str, Any],
    ) -> dict[str, Any]:
        """Extract provenance-labelled player samples for one revision."""
        lineups = _tracking_provider_lineups(
            dataset_id, source, self.providers
        )
        positions = _position_names_by_player(lineups)
        overrides = _position_group_overrides(dataset_id, positions, sequence)
        calibrations = calibrate_tracking_players(
            sequence,
            InteractionFieldConfig(model_version="v2"),
            positions,
            overrides,
        )
        samples = calibration_samples(
            analysis_id, revision, calibrations
        )
        return {
            "analysis_id": analysis_id,
            "revision": int(revision),
            "dataset_id": dataset_id,
            "provider": provenance.get("provider"),
            "source_layer": source_layer_key(
                provenance.get("provider"), dataset_id
            ),
            "position_group_provenance": (
                "tracking_inferred" if overrides else "provider_roster"
            ),
            "source_url": provenance.get("source_url"),
            "license_or_terms": provenance.get("license_or_terms"),
            "sample_count": len(samples),
            "samples": samples,
        }

    def run_pitch_control_evaluation(
        self,
        calibration_library_override: dict[str, Any] | None = None,
        *,
        persist: bool = True,
    ) -> dict[str, Any]:
        """Evaluate revisions, optionally against an in-memory candidate library."""
        if calibration_library_override is None:
            calibration_library, library_warnings = load_library(
                self.storage.calibration_library_path()
            )
        else:
            calibration_library = calibration_library_override
            library_warnings = []
        analyses: list[dict[str, Any]] = []
        skipped: list[dict[str, Any]] = []
        for record in self.repository.list_recent(limit=10000):
            for revision in range(1, int(record.latest_revision) + 1):
                result_path = self.storage.result_path(
                    record.analysis_id, revision
                )
                if not result_path.exists():
                    continue
                try:
                    result = json.loads(result_path.read_text(encoding="utf-8"))
                    if result.get("status") != "completed":
                        continue
                    cards = result.get("metrics", {}).get(
                        "key_moment_research_cards", []
                    )
                    if not cards:
                        continue
                    evaluation = self._evaluate_revision(
                        record,
                        revision,
                        result,
                        cards,
                        calibration_library,
                        library_warnings,
                    )
                    if evaluation["selected_key_moment_count"]:
                        analyses.append(evaluation)
                except (
                    OSError,
                    ValueError,
                    KeyError,
                    json.JSONDecodeError,
                ) as exc:
                    skipped.append(
                        {
                            "analysis_id": record.analysis_id,
                            "revision": revision,
                            "reason": str(exc),
                        }
                    )
        payload = build_evaluation_result(analyses)
        payload["skipped_revisions"] = skipped
        payload["limitations"] = list(
            dict.fromkeys(payload["limitations"] + library_warnings)
        )
        if not persist:
            payload["artifacts"] = {}
            return payload
        return self.persist_pitch_control_evaluation(payload)

    def persist_pitch_control_evaluation(
        self,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        """Persist one already-computed evaluation without recalculating fields."""
        timestamp_slug = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        json_path = self.storage.evaluation_result_path(timestamp_slug)
        report_path = self.storage.evaluation_report_path(timestamp_slug)
        payload["artifacts"] = {
            "json": _artifact_reference(json_path, self.settings.project_root),
            "markdown": _artifact_reference(
                report_path, self.settings.project_root
            ),
            "latest_json": _artifact_reference(
                self.storage.evaluation_latest_path(),
                self.settings.project_root,
            ),
            "latest_markdown": _artifact_reference(
                self.storage.evaluation_latest_report_path(),
                self.settings.project_root,
            ),
        }
        _write_json_atomic(json_path, payload)
        _write_json_atomic(self.storage.evaluation_latest_path(), payload)
        markdown = _evaluation_markdown(payload)
        report_path.write_text(markdown, encoding="utf-8")
        self.storage.evaluation_latest_report_path().write_text(
            markdown, encoding="utf-8"
        )
        return payload

    def run_pitch_control_tuning(self) -> dict[str, Any]:
        """Tune only on newly registered data and apply an independent gate."""
        latest_path = self.storage.evaluation_latest_path()
        if not latest_path.exists():
            raise FileNotFoundError(
                "Run the baseline pitch-control evaluation before tuning."
            )
        baseline = json.loads(latest_path.read_text(encoding="utf-8"))
        baseline_sets = baseline.get("summary", {}).get("sets", {})
        baseline_tuning = baseline_sets.get("tuning") or {}
        baseline_independent = baseline_sets.get("independent_evaluation") or {}
        if not baseline_tuning.get("unique_event_count"):
            raise ValueError("The tuning split has no eligible unique events.")
        if not baseline_independent.get("unique_event_count"):
            raise ValueError(
                "The independent evaluation split has no eligible unique events."
            )

        calibration_library, library_warnings = load_library(
            self.storage.calibration_library_path()
        )
        tuning_revisions = self._latest_evaluation_revisions("tuning")
        independent_revisions = self._latest_evaluation_revisions(
            "independent_evaluation"
        )
        candidates: list[dict[str, Any]] = []
        for candidate in DEFAULT_PARAMETER_CANDIDATES:
            if candidate["candidate_id"] == "default":
                tuning_summary = baseline_tuning
            else:
                tuning_summary = self._evaluate_partition(
                    tuning_revisions,
                    calibration_library,
                    library_warnings,
                    candidate["overrides"],
                    "tuning",
                )
            candidates.append(
                {
                    "candidate_id": candidate["candidate_id"],
                    "overrides": candidate["overrides"],
                    "tuning": tuning_summary,
                }
            )

        best = select_tuning_candidate(candidates)
        if best["candidate_id"] == "default":
            candidate_independent = baseline_independent
        else:
            candidate_independent = self._evaluate_partition(
                independent_revisions,
                calibration_library,
                library_warnings,
                best["overrides"],
                "independent_evaluation",
            )
        gate = independent_gate(
            baseline_independent,
            candidate_independent,
        )
        selected = (
            best
            if gate["accepted"]
            else next(
                row for row in candidates if row["candidate_id"] == "default"
            )
        )
        selected_parameters = InteractionFieldConfig(
            **{
                **InteractionFieldConfig(model_version="v2").to_dict(),
                **selected["overrides"],
                "model_version": "v2",
            }
        ).to_dict()
        payload = {
            "schema_version": 1,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "status": "completed",
            "tuning_dataset_rule": (
                "Only newly registered dataset IDs; fixed original StatsBomb "
                "matches and legacy tracking samples are excluded."
            ),
            "candidate_count": len(candidates),
            "candidates": candidates,
            "best_tuning_candidate": best["candidate_id"],
            "best_candidate_independent_evaluation": candidate_independent,
            "independent_gate": gate,
            "selected_candidate": selected["candidate_id"],
            "selected_parameters": selected_parameters,
            "baseline_independent_evaluation": baseline_independent,
            "limitations": list(
                dict.fromkeys(
                    [
                        "Parameter search is a small deterministic sensitivity grid, not automated scientific optimization.",
                        "Hit rates are descriptive model comparisons and do not prove scientific validity.",
                        "The fixed independent set contains Argentina vs France and Bayer Leverkusen vs Borussia Dortmund.",
                    ]
                    + library_warnings
                )
            ),
        }
        _write_json_atomic(self.storage.tuning_latest_path(), payload)
        self.storage.tuning_latest_report_path().write_text(
            _tuning_markdown(payload), encoding="utf-8"
        )
        return payload

    def _latest_evaluation_revisions(
        self,
        split: str,
    ) -> list[tuple[Any, int, dict[str, Any], list[dict[str, Any]]]]:
        """Select the latest completed evidence revision for each match."""
        selected: dict[
            str,
            tuple[tuple[str, int, str], Any, int, dict[str, Any], list[dict[str, Any]]],
        ] = {}
        for record in self.repository.list_recent(limit=10000):
            dataset_id = str(record.inputs_json.get("dataset_id") or "") or None
            for revision in range(1, int(record.latest_revision) + 1):
                path = self.storage.result_path(record.analysis_id, revision)
                if not path.exists():
                    continue
                try:
                    result = json.loads(path.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    continue
                if result.get("status") != "completed":
                    continue
                cards = result.get("metrics", {}).get(
                    "key_moment_research_cards", []
                )
                if not cards:
                    continue
                match_id = (result.get("match") or {}).get("match_id")
                if classify_evaluation_split(match_id, dataset_id) != split:
                    continue
                match_key = str(match_id) if match_id is not None else f"dataset:{dataset_id}"
                rank = (
                    str(record.updated_at),
                    int(revision),
                    str(record.analysis_id),
                )
                incumbent = selected.get(match_key)
                if incumbent is None or rank > incumbent[0]:
                    selected[match_key] = (
                        rank,
                        record,
                        revision,
                        result,
                        cards,
                    )
        return [
            (record, revision, result, cards)
            for _, record, revision, result, cards in (
                selected[key] for key in sorted(selected)
            )
        ]

    def _evaluate_partition(
        self,
        revisions: list[tuple[Any, int, dict[str, Any], list[dict[str, Any]]]],
        calibration_library: dict[str, Any] | None,
        library_warnings: list[str],
        parameter_overrides: dict[str, Any],
        split: str,
    ) -> dict[str, Any]:
        """Evaluate one immutable split under one candidate configuration."""
        analyses = [
            self._evaluate_revision(
                record,
                revision,
                result,
                cards,
                calibration_library,
                library_warnings,
                parameter_overrides=parameter_overrides,
            )
            for record, revision, result, cards in revisions
        ]
        return build_evaluation_result(analyses)["summary"]["sets"][split]

    def load_latest_evaluation(self) -> dict[str, Any]:
        """Return the latest compact evaluation summary."""
        path = self.storage.evaluation_latest_path()
        if not path.exists():
            raise FileNotFoundError("No pitch-control evaluation is available.")
        payload = json.loads(path.read_text(encoding="utf-8"))
        return {
            "schema_version": payload.get("schema_version"),
            "generated_at": payload.get("generated_at"),
            "status": payload.get("status"),
            "summary": payload.get("summary"),
            "limitations": payload.get("limitations", []),
            "artifacts": payload.get("artifacts", {}),
        }

    def load_marking_validation(self) -> dict[str, Any]:
        """Return the latest source-isolated marking-proxy validation report."""
        path = self.settings.project_root / "outputs" / "marking_network" / "report.json"
        if not path.exists():
            raise FileNotFoundError("No marking-network validation report is available.")
        payload = json.loads(path.read_text(encoding="utf-8"))
        return {
            "schema_version": payload.get("schema_version"),
            "parameters": payload.get("parameters", {}),
            "validation_parameters": payload.get("validation_parameters", {}),
            "source_summary": payload.get("source_summary", {}),
            "visibility_normalization": payload.get("visibility_normalization", {}),
            "threshold_stability": payload.get("threshold_stability", {}),
            "construct_validity": payload.get("construct_validity", {}),
            "construct_validity_candidates": payload.get("construct_validity_candidates", []),
            "target_switch_alignment": payload.get("target_switch_alignment", []),
            "cross_layer_preregistration": payload.get("cross_layer_preregistration", {}),
            "limitations": payload.get("limitations", []),
            "artifacts": {
                "report": "outputs/marking_network/report.md",
                "candidates": "outputs/marking_network/construct_validity_candidates.csv",
                "reviews": "outputs/marking_network/construct_validity_reviews.csv",
                "switch_alignment": "outputs/marking_network/target_switch_event_alignment.csv",
            },
        }

    def load_strong_kinematic_null(self) -> dict[str, Any]:
        """Return the pre-aggregated strong-null evidence for public display."""
        path = (
            self.settings.project_root
            / "outputs"
            / "strong_kinematic_null"
            / "public_summary.json"
        )
        if not path.exists():
            raise FileNotFoundError(
                "No strong-kinematic-null public summary is available."
            )
        correction_path = self.settings.project_root / "outputs/publication_corrections/comparison_labels_v1.json"
        correction_bytes = correction_path.read_bytes() if correction_path.exists() else b""
        content = path.read_bytes()
        cache_key = ("strong_kinematic_null", hashlib.sha256(content + correction_bytes).hexdigest())
        cached = self._response_payloads.get(cache_key)
        if cached is not None:
            self._response_payloads.move_to_end(cache_key)
            return cached
        payload = json.loads(content)
        if correction_bytes:
            payload["publication_correction"] = json.loads(correction_bytes)
            payload["data_revision"] = cache_key[1]
        self._response_payloads[cache_key] = payload
        while len(self._response_payloads) > 32:
            self._response_payloads.popitem(last=False)
        return payload

    def _evaluate_revision(
        self,
        record,
        revision: int,
        result: dict[str, Any],
        cards: list[dict[str, Any]],
        calibration_library: dict[str, Any] | None,
        library_warnings: list[str],
        parameter_overrides: dict[str, Any] | None = None,
        impute_missing: bool = False,
        role_imputer: dict[str, Any] | None = None,
        role_imputer_limitations: list[str] | None = None,
    ) -> dict[str, Any]:
        """Load one provider context and run the pure evaluation rules."""
        inputs = record.inputs_json
        match_info = MatchInfo(**result["match"])
        tracking = None
        tracking_mode = False
        if "events" in inputs:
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
            events = bundle.events
            three_sixty = bundle.three_sixty
            lineups = bundle.lineups
            match_info = bundle.match
        else:
            events_path = self.storage.tracking_events_path(
                record.analysis_id, revision
            )
            tracking_path = self.storage.tracking_source_path(
                record.analysis_id, revision
            )
            if not events_path.exists() or not tracking_path.exists():
                raise FileNotFoundError(
                    "Synchronized tracking events or positions are unavailable."
                )
            events = pd.read_csv(events_path)
            tracking = derive_kinematics(
                load_tracking_csv(tracking_path),
                TrackingConfig(smoothing_window=3),
            )
            three_sixty = {}
            lineups = _tracking_provider_lineups(
                str(inputs.get("dataset_id") or ""),
                Path(inputs.get("dataset_root") or "."),
                self.providers,
            )
            tracking_mode = True

        parameters = dict(
            result.get("interaction_field", {}).get("parameters")
            or record.model_params_json
            or InteractionFieldConfig().to_dict()
        )
        parameters.update(parameter_overrides or {})
        dataset_id = str(inputs.get("dataset_id") or "")
        library_source = source_layer_key(
            (result.get("provenance") or {}).get("provider"), dataset_id
        )
        revision_calibrations = None
        position_group_overrides = None
        if tracking is not None:
            position_by_player = _position_names_by_player(lineups)
            position_group_overrides = _position_group_overrides(
                dataset_id, position_by_player, tracking
            )
            revision_calibrations = calibrate_tracking_players(
                tracking,
                InteractionFieldConfig(
                    **{**parameters, "model_version": "v2"}
                ),
                position_by_player,
                position_group_overrides,
            )

        def payload_builder(event_id: str, model_version: str) -> dict[str, Any]:
            config = InteractionFieldConfig(
                **{**parameters, "model_version": model_version}
            )
            return build_keyframe_pitch_control(
                events,
                three_sixty,
                lineups,
                match_info,
                event_id,
                config,
                tracking=tracking,
                tracking_calibrations=revision_calibrations,
                calibration_library=calibration_library,
                calibration_library_limitations=library_warnings,
                library_source=library_source,
                position_group_overrides=position_group_overrides,
                impute_missing=impute_missing,
                role_imputer=role_imputer,
                role_imputer_limitations=role_imputer_limitations,
            )

        return evaluate_revision(
            analysis_id=record.analysis_id,
            revision=revision,
            source=record.source,
            provider=(result.get("provenance") or {}).get("provider"),
            match=match_info,
            events=events,
            key_moments=cards,
            tracking_mode=tracking_mode,
            payload_builder=payload_builder,
            dataset_id=str(inputs.get("dataset_id") or "") or None,
            analysis_updated_at=str(record.updated_at),
        )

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
        dataset_id = str(record.inputs_json.get("dataset_id") or "")
        lineups = _tracking_provider_lineups(
            dataset_id,
            Path(record.inputs_json.get("dataset_root") or "."),
            self.providers,
        )
        tracking_calibrations = calibrate_tracking_players(
            sequence,
            scalar_config,
            _position_names_by_player(lineups),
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
        pending_uploads = []
        with ThreadPoolExecutor(max_workers=4) as uploader:
            for index, frames in enumerate(frame_groups):
                if len(pending_uploads) >= 4:
                    pending_uploads.pop(0).result()
                chunk_id = f"tracking-{index:05d}"
                payload = build_tracking_chunk(
                    frames,
                    match["home_team"],
                    match["away_team"],
                    scalar_config,
                    vector_config,
                    vector_enabled,
                    tracking_calibrations,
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
                if self.settings.serverless and self.cloud is not None:
                    # Persist each chunk before releasing its temporary copy. A
                    # whole tracking revision can exceed the serverless disk quota.
                    pending_uploads.append(uploader.submit(
                        _offload_saved_chunk, self.cloud, path,
                        f"analyses/{analysis_id}/revisions/{selected_revision}/"
                        + path.relative_to(self.storage.revision_dir(analysis_id, selected_revision)).as_posix(),
                    ))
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
            for pending_upload in pending_uploads:
                pending_upload.result()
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
                "events": any(frame.event is not None for frame in sequence.frames),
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
        self._sync_revision_to_cloud(analysis_id, selected_revision)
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
        self._restore_cloud_revision_if_needed(
            analysis_id, selected_revision, required=path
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
        self._restore_cloud_revision_if_needed(
            analysis_id, selected_revision, required=tracking_manifest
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
        impute_missing: bool = False,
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
        self._restore_cloud_revision_if_needed(
            analysis_id,
            int(manifest["revision"]),
            required=path,
        )
        if not path.exists():
            raise FileNotFoundError(
                f"Animation chunk file is unavailable: {chunk_id}"
            )
        payload = json.loads(path.read_text(encoding="utf-8"))
        if not impute_missing or manifest["data_mode"] != "event_snapshot":
            return payload
        return self._imputed_event_snapshot_chunk(
            analysis_id,
            manifest,
            chunk_id,
            payload,
        )

    def _imputed_event_snapshot_chunk(
        self,
        analysis_id: str,
        manifest: dict[str, Any],
        chunk_id: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        """Return a cached display-layer copy of one chunk with 22 players.

        The stored revision chunk is never modified; the imputed copy lives
        under a fingerprinted cache key so repeated chunk requests cost the
        same as the observed-only path.
        """
        revision = int(manifest["revision"])
        role_path = self.storage.role_imputer_path()
        library_path = self.storage.calibration_library_path()
        role_fingerprint = _file_fingerprint(role_path)
        library_fingerprint = _file_fingerprint(library_path)
        field_config = self._animation_field_config(analysis_id, revision, manifest)
        cache_material = json.dumps(
            {
                "schema_version": ANIMATION_IMPUTATION_SCHEMA_VERSION,
                "chunk_id": chunk_id,
                "revision": revision,
                "model": field_config.to_dict(),
                "role_imputer_fingerprint": role_fingerprint,
                "calibration_library_fingerprint": library_fingerprint,
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        cache_key = hashlib.sha256(cache_material.encode("utf-8")).hexdigest()[:24]
        cache_path = self.storage.animation_imputed_chunk_path(
            analysis_id,
            revision,
            chunk_id,
            cache_key,
        )
        if cache_path.exists():
            return json.loads(cache_path.read_text(encoding="utf-8"))

        context = self._animation_imputation_context(
            analysis_id,
            revision,
            role_fingerprint,
            library_fingerprint,
        )
        result = impute_event_snapshot_chunk_frames(
            payload.get("frames", []),
            context["events"],
            context["three_sixty"],
            context["lineups"],
            context["match"],
            field_config,
            role_imputer=context["role_imputer"],
            role_imputer_limitations=context["role_imputer_limitations"],
            calibration_library=context["calibration_library"],
            calibration_library_limitations=context[
                "calibration_library_limitations"
            ],
            actor_history=context["actor_history"],
        )
        output = {
            **payload,
            "frames": result["frames"],
            "impute_missing": True,
            "imputation": result["imputation"],
            "limitations": [
                *(payload.get("limitations") or []),
                *result["limitations"],
            ],
        }
        _write_json_atomic(cache_path, output)
        self._sync_revision_to_cloud(analysis_id, revision)
        return output

    def _animation_field_config(
        self,
        analysis_id: str,
        revision: int,
        manifest: dict[str, Any],
    ) -> InteractionFieldConfig:
        """Rebuild the stored animation scalar config on the animation grid."""
        record = self._get_or_raise(analysis_id)
        result = self.load_result(analysis_id, revision)
        field_parameters = dict(
            result.get("interaction_field", {}).get("parameters")
            or record.model_params_json
            or InteractionFieldConfig().to_dict()
        )
        field_config = InteractionFieldConfig(**field_parameters)
        grid = manifest.get("grid") or {}
        field_config = replace(
            field_config,
            grid_x=int(grid.get("x") or min(field_config.grid_x, 60)),
            grid_y=int(grid.get("y") or min(field_config.grid_y, 40)),
        )
        field_config.validate()
        return field_config

    def _animation_imputation_context(
        self,
        analysis_id: str,
        revision: int,
        role_fingerprint: str | None,
        library_fingerprint: str | None,
    ) -> dict[str, Any]:
        """Load the immutable per-revision imputation context once in memory."""
        key = (analysis_id, revision)
        cached = self._imputation_contexts.get(key)
        if (
            cached is not None
            and cached["role_imputer_fingerprint"] == role_fingerprint
            and cached["calibration_library_fingerprint"] == library_fingerprint
        ):
            self._imputation_contexts.move_to_end(key)
            return cached

        record = self._get_or_raise(analysis_id)
        inputs = record.inputs_json
        if "events" not in inputs:
            raise FileNotFoundError(
                "Missing-player imputation requires StatsBomb event inputs."
            )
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
        result = self.load_result(analysis_id, revision)
        field_parameters = dict(
            result.get("interaction_field", {}).get("parameters")
            or record.model_params_json
            or InteractionFieldConfig().to_dict()
        )
        orientation_config = InteractionFieldConfig(**field_parameters)
        actor_history = build_statsbomb_actor_history(
            bundle.events,
            bundle.three_sixty,
            bundle.match,
            orientation_config,
        )
        role_imputer, role_imputer_limitations = load_role_imputer(
            self.storage.role_imputer_path()
        )
        calibration_library, calibration_library_limitations = load_library(
            self.storage.calibration_library_path()
        )
        context = {
            "events": bundle.events,
            "three_sixty": bundle.three_sixty,
            "lineups": bundle.lineups,
            "match": bundle.match,
            "actor_history": actor_history,
            "role_imputer": role_imputer,
            "role_imputer_limitations": role_imputer_limitations,
            "calibration_library": calibration_library,
            "calibration_library_limitations": calibration_library_limitations,
            "role_imputer_fingerprint": role_fingerprint,
            "calibration_library_fingerprint": library_fingerprint,
        }
        self._imputation_contexts[key] = context
        while len(self._imputation_contexts) > 2:
            self._imputation_contexts.popitem(last=False)
        return context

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
        self._sync_revision_to_cloud(analysis_id, revision)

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
        self._restore_cloud_revision_if_needed(
            analysis_id, int(result["revision"]), required=path
        )
        if not path.exists():
            raise FileNotFoundError("Figure file is unavailable.")
        return path

    def _sync_analysis_to_cloud(self, analysis_id: str, revision: int) -> None:
        """Upload controlled inputs and one completed revision to R2."""
        if self.cloud is None:
            return
        analysis_root = self.settings.analyses_dir / analysis_id
        self.cloud.sync_tree(
            analysis_root / "inputs",
            f"analyses/{analysis_id}/inputs",
        )
        self._sync_revision_to_cloud(analysis_id, revision)

    def _sync_revision_to_cloud(self, analysis_id: str, revision: int) -> None:
        """Upload all files currently present in one immutable revision."""
        if self.cloud is None:
            return
        self.cloud.sync_tree(
            self.storage.revision_dir(analysis_id, revision),
            f"analyses/{analysis_id}/revisions/{revision}",
        )

    def _restore_cloud_revision_if_needed(
        self,
        analysis_id: str,
        revision: int,
        *,
        required: Path,
    ) -> None:
        """Restore a revision from R2 after a stateless cold start."""
        if required.exists() or self.cloud is None:
            return
        revision_root = self.storage.revision_dir(analysis_id, revision)
        try:
            relative = required.relative_to(revision_root).as_posix()
        except ValueError:
            relative = ""
        if relative and self.cloud.get_file(
            f"analyses/{analysis_id}/revisions/{revision}/{relative}",
            required,
        ):
            return
        self.cloud.restore_prefix(
            f"analyses/{analysis_id}/revisions/{revision}", revision_root
        )

    def restore_cloud_inputs(self, analysis_id: str) -> int:
        """Restore private inputs required for a recalculation."""
        if self.cloud is None:
            return 0
        return self.cloud.restore_prefix(
            f"analyses/{analysis_id}/inputs",
            self.storage.input_dir(analysis_id),
        )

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
        if self.cloud is not None:
            inputs = dict(record.inputs_json or {})
            input_dir = self.storage.input_dir(analysis_id)
            controlled_names = {
                "events": "events.json",
                "matches": "matches.json",
                "lineups": "lineups.json",
                "three_sixty": "three-sixty.json",
            }
            for key, filename in controlled_names.items():
                if key in inputs:
                    inputs[key] = str(input_dir / filename)
            record.inputs_json = inputs
            input_paths = [
                Path(value)
                for key, value in inputs.items()
                if key in {"events", "matches", "lineups", "three_sixty"}
                and isinstance(value, str)
            ]
            if input_paths and any(not path.exists() for path in input_paths):
                self.restore_cloud_inputs(analysis_id)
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
            "dense_segment": (
                f"/api/football/analyses/{analysis_id}/dense-segment"
            ),
            "keyframe_pitch_control": (
                f"/api/football/analyses/{analysis_id}/keyframes/"
                "{event_id}/pitch-control"
            ),
            "defensive_interaction": (
                f"/api/football/analyses/{analysis_id}/"
                "defensive-interaction"
            ),
            "marking_network": (
                f"/api/football/analyses/{analysis_id}/marking-network"
            ),
            "event_value": (
                f"/api/football/analyses/{analysis_id}/event-value"
            ),
            "tracking_quality": (
                f"/api/football/analyses/{analysis_id}/tracking/quality"
            ),
            "model_feedback": (
                f"/api/football/analyses/{analysis_id}/model-feedback"
            ),
            "key_moments_csv": (
                f"/api/football/analyses/{analysis_id}/key-moments.csv"
            ),
            "detail_page": f"/analyses/{analysis_id}",
            "model_page": f"/analyses/{analysis_id}/model",
            "brief_page": f"/analyses/{analysis_id}/brief",
        }


def _file_fingerprint(path: Path) -> str | None:
    """Return a cheap size/mtime fingerprint for one optional local artifact."""
    if not path.exists():
        return None
    stat = path.stat()
    return f"{stat.st_size}:{stat.st_mtime_ns}"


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


def _offload_saved_chunk(cloud: Any, path: Path, key: str) -> None:
    """Release a temporary chunk only after durable storage acknowledges it."""
    cloud.put_file(key, path)
    path.unlink()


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


def _empty_team_metrics(team: str) -> dict[str, Any]:
    """Return explicit unavailable event metrics for tracking-only data."""
    return {
        "team": team,
        "passes": 0,
        "completed_passes": 0,
        "pass_completion_rate": None,
        "shots": 0,
        "goals": 0,
        "xg": None,
        "progressive_passes": None,
        "final_third_entries": None,
        "turnovers_leading_to_shot": None,
        "touch_proxy_events": 0,
    }


def _sequence_players(sequence) -> list[dict[str, Any]]:
    """Return unique provider-backed player identities from a sequence."""
    players: dict[tuple[str | None, str], dict[str, Any]] = {}
    for frame in sequence.frames:
        for player in frame.players:
            key = (player.team_name, player.player_id)
            players[key] = {
                "team": player.team_name,
                "player_id": player.player_id,
                "player_name": player.player_name,
                "source": player.identity_source,
            }
    return list(players.values())


def _filter_tracking_sequence(
    sequence: TrackingSequence,
    segment: SegmentFilter,
) -> TrackingSequence:
    """Apply an inclusive period-local time filter without inventing frames."""
    frames = list(sequence.frames)
    if segment.preset == "first_half":
        frames = [frame for frame in frames if frame.period == 1]
    elif segment.preset == "second_half":
        frames = [frame for frame in frames if frame.period == 2]
    if segment.start_second is not None:
        frames = [
            frame for frame in frames if frame.timestamp >= segment.start_second
        ]
    if segment.end_second is not None:
        frames = [frame for frame in frames if frame.timestamp <= segment.end_second]
    quality = dict(sequence.quality)
    quality["observed_frame_count"] = sum(frame.is_observed for frame in frames)
    quality["interpolated_frame_count"] = sum(
        frame.is_interpolated for frame in frames
    )
    quality["selected_frame_count"] = len(frames)
    return TrackingSequence(
        mode=sequence.mode,
        frames=frames,
        quality=quality,
        metadata=dict(sequence.metadata),
    )


def _attach_primary_standard_events(
    sequence: TrackingSequence,
    events: pd.DataFrame,
) -> None:
    """Attach one deterministic display event while retaining all event records."""
    priorities = {
        "Shot": 0,
        "Pass": 1,
        "Player Possession": 2,
        "Pressure": 3,
        "Off-ball Run": 4,
        "Passing Option": 5,
    }
    by_frame: dict[tuple[int, str], list[dict[str, Any]]] = {}
    for row in _json_records(events):
        key = (int(row["period"]), str(row.get("provider_frame_id")))
        by_frame.setdefault(key, []).append(row)
    for frame in sequence.frames:
        rows = by_frame.get((int(frame.period), str(frame.frame_id)), [])
        if not rows:
            continue
        rows.sort(
            key=lambda row: (
                priorities.get(str(row.get("event_type")), 99),
                int(row.get("index") or 0),
                str(row.get("event_id") or ""),
            )
        )
        primary = rows[0]
        frame.event = {
            "event_id": primary.get("event_id"),
            "event_ids": [row.get("event_id") for row in rows],
            "event_type": primary.get("event_type"),
            "subtype": primary.get("provider_event_subtype"),
            "team": primary.get("team"),
            "player": primary.get("player"),
            "phase": primary.get("play_pattern"),
            "event_count": len(rows),
        }


def _tracking_provider_lineups(
    dataset_id: str,
    source: Path,
    registry,
) -> list[dict[str, Any]]:
    """Build lineup-like rows only from verified provider roster metadata."""
    if dataset_id.startswith("metrica-"):
        provider = registry.get("metrica")
        roster = provider.load_roster(source)
        grouped: dict[str, list[dict[str, Any]]] = {}
        for player_id, info in sorted(roster.items()):
            grouped.setdefault(str(info["team_name"]), []).append(
                {
                    "player_id": player_id,
                    "player_name": None,
                    "jersey_number": info.get("jersey_number"),
                    "positions": (
                        [{"position": info["position_name"]}]
                        if info.get("position_name")
                        else []
                    ),
                }
            )
        return [
            {"team_name": team_name, "lineup": players}
            for team_name, players in sorted(grouped.items())
        ]
    if not dataset_id.startswith("skillcorner-match-"):
        return []
    match = registry.get("skillcorner").load_matches(source)[0]
    team_names = {
        str(match["home_team"]["id"]): _provider_team_name(match["home_team"]),
        str(match["away_team"]["id"]): _provider_team_name(match["away_team"]),
    }
    grouped: dict[str, list[dict[str, Any]]] = {
        name: [] for name in team_names.values()
    }
    for player in match.get("players", []):
        team_name = team_names.get(str(player.get("team_id")))
        if not team_name or player.get("id") is None:
            continue
        role = player.get("player_role") or {}
        grouped[team_name].append(
            {
                "player_id": player["id"],
                "player_name": player.get("short_name"),
                "jersey_number": player.get("number"),
                "positions": (
                    [{"position": role.get("name")}] if role.get("name") else []
                ),
            }
        )
    return [
        {"team_name": team_name, "lineup": players}
        for team_name, players in grouped.items()
    ]


def _provider_team_name(team: dict[str, Any]) -> str:
    """Return one provider-backed team name without inventing a label."""
    value = team.get("name") or team.get("short_name")
    if not value:
        raise ValueError("Provider match metadata has no team name.")
    return str(value)


def _position_names_by_player(
    lineups: list[dict[str, Any]],
) -> dict[str, str]:
    """Map stable provider player IDs to their first documented position."""
    output: dict[str, str] = {}
    for team in lineups:
        for player in team.get("lineup", []):
            player_id = player.get("player_id")
            positions = player.get("positions") or []
            if player_id is None or not positions:
                continue
            position = positions[0].get("position")
            if position:
                output[str(player_id)] = str(position)
    return output


def _position_group_overrides(
    dataset_id: str,
    position_by_player: dict[str, str],
    tracking: TrackingSequence | None,
) -> dict[str, str] | None:
    """Infer tracking-geometry groups for anonymous-roster Metrica samples.

    Metrica Sample Games 1 and 2 publish no roster positions; broad groups
    are inferred from detected tracking geometry and labelled
    ``tracking_inferred``. Provider roster positions always win when they
    exist (Sample Game 3 EPTS metadata, SkillCorner rosters).
    """
    if not dataset_id.startswith("metrica-") or tracking is None:
        return None
    inferred = infer_position_groups_from_tracking(tracking)
    overrides = {
        player_id: group
        for player_id, group in inferred.items()
        if player_id not in position_by_player
    }
    return overrides or None


def _json_records(dataframe: pd.DataFrame) -> list[dict[str, Any]]:
    """Return records with pandas and NumPy missing values converted to None."""
    if dataframe.empty:
        return []
    clean = dataframe.astype(object).where(pd.notna(dataframe), None)
    return clean.to_dict(orient="records")


def _sequence_to_csv(sequence, output: Path) -> None:
    """Persist a provider sequence in the existing private long-table format."""
    rows: list[dict[str, Any]] = []
    for frame in sequence.frames:
        event_columns = {
            "event_id": (frame.event or {}).get("event_id"),
            "event_type": (frame.event or {}).get("event_type"),
            "event_team": (frame.event or {}).get("team"),
            "event_player": (frame.event or {}).get("player"),
            "event_subtype": (frame.event or {}).get("subtype"),
            "phase_type": (frame.event or {}).get("phase"),
        }
        for player in frame.players:
            rows.append(
                {
                    "frame_id": frame.frame_id,
                    "timestamp": frame.timestamp,
                    "period": frame.period,
                    "entity_type": "player",
                    "player_id": player.player_id,
                    "player_name": player.player_name,
                    "team_id": player.team_id,
                    "team_name": player.team_name,
                    "x": player.x,
                    "y": player.y,
                    "vx": player.vx,
                    "vy": player.vy,
                    "speed": player.speed,
                    "orientation": player.orientation,
                    "is_provider_extrapolated": (
                        player.is_provider_extrapolated
                    ),
                    **event_columns,
                }
            )
        if frame.ball:
            rows.append(
                {
                    "frame_id": frame.frame_id,
                    "timestamp": frame.timestamp,
                    "period": frame.period,
                    "entity_type": "ball",
                    "player_id": None,
                    "player_name": None,
                    "team_id": None,
                    "team_name": None,
                    "x": frame.ball.x,
                    "y": frame.ball.y,
                    **event_columns,
                }
            )
    output.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(output, index=False)


def _has_provider_detection_evidence(sequence: TrackingSequence) -> bool:
    """Return whether any player carries an explicit provider detection flag."""
    return any(
        player.is_provider_extrapolated is not None
        for frame in sequence.frames
        for player in frame.players
    )


def _tracking_report(result: dict[str, Any]) -> str:
    """Build a concise Markdown report for a tracking-only catalog sample."""
    provenance = result["provenance"]
    lines = [
        "# Football Interaction Analytics Report",
        "",
        "## Dataset",
        "",
        f"- Match: {result['match']['home_team']} vs {result['match']['away_team']}",
        f"- Source: {result['data_source']}",
        f"- Provider: {provenance['provider']}",
        f"- Source URL: {provenance['source_url']}",
        f"- License / terms: {provenance['license_or_terms']}",
        f"- Data level: {provenance['data_level']}",
        "",
        "## Result",
        "",
    ]
    lines.extend(f"- {item}" for item in result["summary"])
    lines.extend(["", "## Limitations", ""])
    lines.extend(f"- {item}" for item in result["limitations"])
    lines.extend(
        [
            "",
            "The Interaction Field is an experimental scalar football model, "
            "not a physical fluid field or a validated player-rating standard.",
        ]
    )
    return "\n".join(lines)


def _defensive_ablation_rows(
    path: Path,
    test_game: str = "sample-game-3",
) -> list[dict[str, Any]]:
    """Read one held-out game's one-second Phase-2 ablation rows."""
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    selected = [
        row
        for row in rows
        if row.get("test_game") == test_game
        and row.get("scope") == "overall"
        and row.get("scope_value") == "all"
        and float(row.get("horizon_seconds") or 0.0) == 1.0
    ]
    return [
        {
            "ablation": row.get("ablation"),
            "removed_terms": [
                item
                for item in str(row.get("removed_terms") or "").split("+")
                if item
            ],
            "state_gating": str(row.get("state_gating")).lower() == "true",
            "position_rmse": float(row["position_rmse"]),
            "position_mae": float(row["position_mae"]),
            "sample_count": int(row["sample_count"]),
            "improvement_vs_constant_velocity": float(
                row["improvement_vs_constant_velocity"]
            ),
        }
        for row in selected
    ]


def _defensive_cv_rows(path: Path, test_game: str) -> list[dict[str, Any]]:
    """Read overall one-second metrics for one held-out Metrica game."""
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    selected = [
        row
        for row in rows
        if row.get("test_game") == test_game
        and row.get("scope") == "overall"
        and row.get("scope_value") == "all"
        and float(row.get("horizon_seconds") or 0.0) == 1.0
    ]
    return [
        {
            "model": row.get("model"),
            "position_rmse": float(row["position_rmse"]),
            "position_mae": float(row["position_mae"]),
            "sample_count": int(row["sample_count"]),
            "improvement_vs_constant_velocity": float(
                row["improvement_vs_constant_velocity"]
            ),
        }
        for row in selected
    ]


def _skillcorner_replication_summary(path: Path) -> dict[str, Any]:
    """Return a compact, source-isolated SkillCorner evidence summary."""
    if not path.exists():
        return {
            "available": False,
            "status": "not_run",
            "reason": "SkillCorner independent replication has not been run.",
        }
    payload = json.loads(path.read_text(encoding="utf-8"))
    cross = payload.get("cross_source_replication") or {}
    time_protocol = payload.get("time_protocol") or {}
    return {
        "available": True,
        "source_layer": payload.get("source_layer"),
        "causal": time_protocol.get("future_frames_used_for_velocity") == 0,
        "velocity_source": time_protocol.get("velocity_source"),
        "match_count": len(payload.get("match_ids") or []),
        "gate": payload.get("gate") or {},
        "one_second_mean_rmse": payload.get(
            "cross_validation_one_second_mean_rmse", {}
        ),
        "detected_target_mean_rmse": payload.get(
            "detected_target_one_second_mean_rmse", {}
        ),
        "coefficient_pairs": cross.get("coefficient_pairs"),
        "coefficient_sign_agreement_rate": cross.get(
            "coefficient_sign_agreement_rate"
        ),
        "ablation_rank_spearman": cross.get("ablation_rank_spearman"),
        "source_pooled": False,
    }


def _metrica_causal_summary(path: Path) -> dict[str, Any]:
    """Return the additive strict-causal Metrica evidence summary."""
    if not path.exists():
        return {"available": False, "status": "not_run"}
    payload = json.loads(path.read_text(encoding="utf-8"))
    return {
        "available": True,
        "velocity_source": payload.get("velocity_source"),
        "future_frames_used_for_velocity": payload.get(
            "future_frames_used_for_velocity"
        ),
        "one_second_mean_rmse": payload.get(
            "player_one_second_mean_rmse", {}
        ),
        "relative_improvement": payload.get(
            "phase2_improvement_vs_causal_cv"
        ),
        "gate": payload.get("strict_robustness_gate") or payload.get("gate") or {},
        "source_pooled": False,
    }


def _trajectory_ranges(
    calibration: dict[str, Any],
    test_game: str,
    entity_type: str,
    horizon_seconds: float,
) -> dict[str, Any]:
    """Select held-out empirical radii without relabelling failed coverage."""
    selected: dict[str, dict[str, Any]] = {}
    fold = next(
        (
            item for item in calibration.get("folds", [])
            if item.get("test_game") == test_game
        ),
        None,
    )
    if fold is None:
        return selected
    for row in fold.get("ranges", []):
        if row.get("entity_type") != entity_type:
            continue
        if abs(float(row.get("horizon_seconds") or 0.0) - horizon_seconds) > 1e-9:
            continue
        model = str(row.get("model"))
        level = f"p{int(round(float(row.get('nominal_coverage') or 0) * 100))}"
        selected.setdefault(model, {})[level] = {
            "radius": row.get("empirical_radius"),
            "actual_coverage": row.get("actual_coverage"),
            "status": row.get("calibration_status"),
            "train_sample_count": row.get(
                "train_sample_count", row.get("calibration_sample_count")
            ),
            "test_sample_count": row.get("test_sample_count"),
        }
    return selected


def _enrich_defensive_sequence_frames(
    frames: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Resolve indexed opponent evidence without inferring identities."""
    enriched: list[dict[str, Any]] = []
    for source_frame in frames:
        frame = dict(source_frame)
        defending_team = frame.get("defending_team")
        opponents = [
            player
            for player in frame.get("players", [])
            if player.get("team") != defending_team
        ]
        force_rows = []
        for source_row in frame.get("forces", []):
            row = dict(source_row)
            row["top_opponents"] = [
                {
                    "index": index,
                    "player_id": opponents[index].get("id"),
                    "player_name": opponents[index].get("name"),
                    "team": opponents[index].get("team"),
                    "observed": bool(opponents[index].get("observed", True)),
                }
                for index in row.get("top_opponent_indices", [])
                if isinstance(index, int) and 0 <= index < len(opponents)
            ]
            force_rows.append(row)
        frame["forces"] = force_rows
        enriched.append(frame)
    return enriched


def _evaluation_markdown(payload: dict[str, Any]) -> str:
    """Render a cautious, reproducible v1/v2 comparison report."""
    summary = payload["summary"]
    lines = [
        "# Pitch Control v1/v2 评测结果",
        "",
        f"- 生成时间：`{payload['generated_at']}`",
        f"- 状态：`{payload['status']}`",
        f"- 纳入 analysis revision：`{summary['analysis_revision_count']}`",
        f"- 数据来源：`{', '.join(summary['providers']) or '数据不足'}`",
        f"- 去重后独立事件：`{summary['unique_event_count']}`",
        f"- 独立比赛：`{summary['unique_match_count']}`",
        f"- 排除重复事件观测：`{summary['duplicate_rows_excluded']}`",
        "",
        "## 汇总",
        "",
        "| 模型 | 命中 | 样本数 | 命中率 | Wilson 95% 区间 |",
        "|---|---:|---:|---:|---:|",
    ]
    for version in ("v1", "v2"):
        row = summary["models"][version]
        interval = row["wilson_95"]
        lines.append(
            f"| {version} | {row['hits']} | {row['sample_count']} | "
            f"{_rate_text(row['hit_rate'])} | "
            f"{_interval_text(interval['low'], interval['high'])} |"
        )
    lines.extend(
        [
            "",
            "v2 与 v1 的命中率差为 "
            f"`{_difference_text(summary['comparison']['v2_minus_v1'])}`。"
            "该结果是同一证据口径下的描述性模型比较，不是模型科学有效性证明。",
            "",
            "## 数据集分层",
            "",
            "| 分层 | 比赛 | 独立事件 | v1 | v2 | 差值 |",
            "|---|---:|---:|---:|---:|---:|",
        ]
    )
    split_labels = {
        "tuning": "调参集",
        "independent_evaluation": "独立评测集",
        "diagnostic": "历史诊断集",
    }
    for split, label in split_labels.items():
        row = summary["sets"][split]
        lines.append(
            f"| {label} | {row['unique_match_count']} | "
            f"{row['unique_event_count']} | "
            f"{_rate_text(row['models']['v1']['hit_rate'])} | "
            f"{_rate_text(row['models']['v2']['hit_rate'])} | "
            f"{_difference_text(row['comparison']['v2_minus_v1'])} |"
        )
    lines.extend(
        [
            "",
            "## 下一个触球者证据分层",
            "",
            "| 证据层 | 独立事件 | v1 命中/样本 | v1 命中率 | v1 Wilson 95% | v2 命中/样本 | v2 命中率 | v2 Wilson 95% |",
            "|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    tier_labels = {
        "observed": "实测触球者",
        "extrapolated": "外推触球者",
        "unknown": "观测状态未知",
    }
    for tier, label in tier_labels.items():
        row = summary["touch_player_observation"][tier]
        v1 = row["models"]["v1"]
        v2 = row["models"]["v2"]
        lines.append(
            f"| {label} | {row['unique_event_count']} | "
            f"{v1['hits']}/{v1['sample_count']} | {_rate_text(v1['hit_rate'])} | "
            f"{_interval_text(v1['wilson_95']['low'], v1['wilson_95']['high'])} | "
            f"{v2['hits']}/{v2['sample_count']} | {_rate_text(v2['hit_rate'])} | "
            f"{_interval_text(v2['wilson_95']['low'], v2['wilson_95']['high'])} |"
        )
    observed_only = summary["overall_excluding_extrapolated_touch"]
    lines.extend(
        [
            "",
            "排除外推与未知触球者后，仅实测触球者的总命中率为："
            f"v1 `{_rate_text(observed_only['models']['v1']['hit_rate'])}`，"
            f"v2 `{_rate_text(observed_only['models']['v2']['hit_rate'])}`。"
            "该分层仅用于描述证据质量差异。",
        ]
    )
    lines.extend(
        [
            "",
            "## 分析明细",
            "",
            "| Analysis | Revision | 来源 | 关键时刻 | 可评价 | v1 | v2 |",
            "|---|---:|---|---:|---:|---:|---:|",
        ]
    )
    for analysis in payload["analyses"]:
        lines.append(
            f"| `{analysis['analysis_id']}` | {analysis['revision']} | "
            f"{analysis.get('provider') or analysis['source']} | "
            f"{analysis['selected_key_moment_count']} | "
            f"{analysis['eligible_moment_count']} | "
            f"{_rate_text(analysis['models']['v1']['hit_rate'])} | "
            f"{_rate_text(analysis['models']['v2']['hit_rate'])} |"
        )
    lines.extend(["", "## 局限", ""])
    lines.extend(f"- {item}" for item in payload["limitations"])
    if payload.get("skipped_revisions"):
        lines.extend(["", "## 跳过的 Revision", ""])
        lines.extend(
            f"- `{item['analysis_id']}:{item['revision']}`：{item['reason']}"
            for item in payload["skipped_revisions"]
        )
    return "\n".join(lines) + "\n"


def _tuning_markdown(payload: dict[str, Any]) -> str:
    """Render tuning candidates and the independent-set acceptance gate."""
    lines = [
        "# Pitch Control v2 参数敏感性与独立评测门槛",
        "",
        f"- 生成时间：`{payload['generated_at']}`",
        f"- 候选数：`{payload['candidate_count']}`",
        f"- 调参集最优：`{payload['best_tuning_candidate']}`",
        f"- 最终采用：`{payload['selected_candidate']}`",
        f"- 独立评测门槛：`{payload['independent_gate']['reason']}`",
        "",
        "## 调参集",
        "",
        "| 候选 | 参数覆盖 | 独立事件 | v1 | v2 | 差值 |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for candidate in payload["candidates"]:
        summary = candidate["tuning"]
        lines.append(
            f"| `{candidate['candidate_id']}` | "
            f"`{json.dumps(candidate['overrides'], sort_keys=True)}` | "
            f"{summary['unique_event_count']} | "
            f"{_rate_text(summary['models']['v1']['hit_rate'])} | "
            f"{_rate_text(summary['models']['v2']['hit_rate'])} | "
            f"{_difference_text(summary['comparison']['v2_minus_v1'])} |"
        )
    gate = payload["independent_gate"]
    lines.extend(
        [
            "",
            "## 独立评测门槛",
            "",
            f"- 原参数 v2：`{_rate_text(gate['baseline_v2'])}`",
            f"- 候选参数 v2：`{_rate_text(gate['candidate_v2'])}`",
            f"- 同口径 v1：`{_rate_text(gate['candidate_v1'])}`",
            "",
            "若候选参数使固定独立评测集 v2 命中率下降，系统保留原参数。"
            "这些命中率仅是描述性模型比较，不构成科学有效性证明。",
            "",
            "## 局限",
            "",
        ]
    )
    lines.extend(f"- {item}" for item in payload["limitations"])
    return "\n".join(lines) + "\n"


def _rate_text(value: float | None) -> str:
    """Format a nullable hit rate for Markdown."""
    return "数据不足" if value is None else f"{value:.1%}"


def _interval_text(low: float | None, high: float | None) -> str:
    """Format a nullable confidence interval."""
    if low is None or high is None:
        return "数据不足"
    return f"{low:.1%}–{high:.1%}"


def _difference_text(value: float | None) -> str:
    """Format a nullable percentage-point difference."""
    return "数据不足" if value is None else f"{value * 100:+.1f} 个百分点"


def _read_replay_json(path: Path) -> dict:
    """Decode losslessly packaged public replays without changing their observations."""
    if path.suffix == ".gz":
        with gzip.open(path, "rt", encoding="utf-8") as handle:
            return json.load(handle)
    return json.loads(path.read_text(encoding="utf-8"))


def _build_metrica_defensive_sequence(
    storage: AnalysisStorage,
    dataset_id: str,
    anchor_frame: int | None,
) -> Path:
    """Build and cache one requested Metrica shot sequence from raw tracking."""
    from types import SimpleNamespace

    from football_analytics.defensive_forces import (
        infer_position_groups,
        load_game_arrays,
    )
    from football_analytics.defensive_forces_phase2 import (
        infer_possession_event_first,
        load_metrica_events,
    )
    from football_analytics.defensive_sequence import build_key_sequence

    game_id = dataset_id.removeprefix("metrica-")
    root = storage.settings.project_root / "data" / "downloads" / "metrica" / game_id
    model_path = storage.defensive_interaction_model_path(dataset_id)
    report_path = storage.defensive_interaction_report_path()
    if not root.exists() or not model_path.exists() or not report_path.exists():
        raise FileNotFoundError(
            "Requested Metrica shot replay is not packaged and local raw tracking "
            "or the held-out model is unavailable."
        )
    game = load_game_arrays(root)
    events = load_metrica_events(root)
    groups = infer_position_groups(game)
    possession = infer_possession_event_first(game, events)
    model = json.loads(model_path.read_text(encoding="utf-8"))
    report = json.loads(report_path.read_text(encoding="utf-8"))
    horizon = SimpleNamespace(horizon_frames=10, duration_seconds=0.4)
    payload = build_key_sequence(
        game,
        events,
        groups,
        possession,
        model,
        horizon,
        anchor_frame=anchor_frame,
        dataset_id=dataset_id,
        force_scales=report.get("selected_distance_scales_metres"),
    )
    path = storage.defensive_interaction_sequence_path(dataset_id, anchor_frame)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return path


def _artifact_reference(path: Path, project_root: Path) -> str:
    """Return a portable project-relative artifact reference when possible."""
    try:
        return str(path.relative_to(project_root))
    except ValueError:
        return str(path)
