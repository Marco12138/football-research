"""Private input and revision artifact storage."""

from __future__ import annotations

from pathlib import Path

from ..settings import Settings


class AnalysisStorage:
    """Resolve safe per-analysis paths without exposing upload directories."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def input_dir(self, analysis_id: str) -> Path:
        """Return and create an analysis input directory."""
        path = self.settings.analyses_dir / analysis_id / "inputs"
        path.mkdir(parents=True, exist_ok=True)
        return path

    def calibration_library_path(self) -> Path:
        """Return the machine-local calibration library path."""
        return self.settings.var_dir / "calibration_library.json"

    def role_imputer_path(self) -> Path:
        """Return the machine-local evidence-gated role imputer path."""
        return self.settings.var_dir / "role_imputer.json"

    def evaluation_latest_path(self) -> Path:
        """Return the latest model-evaluation JSON alias."""
        return self.settings.evaluation_dir / "latest.json"

    def evaluation_latest_report_path(self) -> Path:
        """Return the latest model-evaluation Markdown alias."""
        return self.settings.evaluation_dir / "latest.md"

    def evaluation_result_path(self, timestamp_slug: str) -> Path:
        """Return one timestamped evaluation JSON path."""
        if not timestamp_slug.replace("-", "").replace("T", "").isalnum():
            raise ValueError("Invalid evaluation timestamp slug.")
        return self.settings.evaluation_dir / f"evaluation-{timestamp_slug}.json"

    def evaluation_report_path(self, timestamp_slug: str) -> Path:
        """Return one timestamped evaluation Markdown path."""
        if not timestamp_slug.replace("-", "").replace("T", "").isalnum():
            raise ValueError("Invalid evaluation timestamp slug.")
        return self.settings.evaluation_dir / f"evaluation-{timestamp_slug}.md"

    def tuning_latest_path(self) -> Path:
        """Return the latest parameter-tuning JSON artifact."""
        return self.settings.evaluation_dir / "tuning-latest.json"

    def tuning_latest_report_path(self) -> Path:
        """Return the latest parameter-tuning Markdown artifact."""
        return self.settings.evaluation_dir / "tuning-latest.md"

    def defensive_interaction_dir(self) -> Path:
        """Return the versioned Phase-2 defensive-interaction artifacts."""
        return self.settings.project_root / "outputs" / "defensive_forces"

    def defensive_interaction_sequence_path(
        self,
        dataset_id: str | None = None,
        anchor_frame: int | None = None,
    ) -> Path:
        """Return one observed Metrica sequence, preserving the Game-3 alias."""
        if dataset_id is None:
            path = self.defensive_interaction_dir() / "key_sequence.json"
            compressed = path.with_suffix(".json.gz")
            return compressed if not path.exists() and compressed.exists() else path
        game_id = dataset_id.removeprefix("metrica-")
        if game_id not in {"sample-game-1", "sample-game-2", "sample-game-3"}:
            raise ValueError("Unsupported Metrica defensive-interaction dataset")
        name = "default.json" if anchor_frame is None else f"shot-{int(anchor_frame)}.json"
        path = self.defensive_interaction_dir() / "sequences" / game_id / name
        compressed = path.with_suffix(".json.gz")
        return compressed if not path.exists() and compressed.exists() else path

    def defensive_interaction_model_path(self, dataset_id: str) -> Path:
        """Return the held-out fold model for one Metrica sample game."""
        game_id = dataset_id.removeprefix("metrica-")
        if game_id not in {"sample-game-1", "sample-game-2", "sample-game-3"}:
            raise ValueError("Unsupported Metrica defensive-interaction dataset")
        return (
            self.defensive_interaction_dir()
            / "sequences"
            / game_id
            / "held_out_model.json"
        )

    def defensive_interaction_report_path(self) -> Path:
        """Return the machine-readable Phase-2 evaluation summary."""
        return self.defensive_interaction_dir() / "phase2.json"

    def defensive_interaction_ablation_path(self) -> Path:
        """Return the Phase-2 leave-one-term-out evaluation table."""
        return self.defensive_interaction_dir() / "ablation.csv"

    def defensive_interaction_cross_validation_path(self) -> Path:
        """Return leave-one-game-out metrics for all three Metrica games."""
        return self.defensive_interaction_dir() / "cross_validation.csv"

    def defensive_interaction_skillcorner_report_path(self) -> Path:
        """Return the independent SkillCorner replication report."""
        return (
            self.settings.project_root
            / "outputs"
            / "defensive_forces_skillcorner"
            / "phase2_skillcorner.json"
        )

    def defensive_interaction_skillcorner_causal_report_path(self) -> Path:
        """Return the strictly causal independent SkillCorner report."""
        return (
            self.settings.project_root
            / "outputs"
            / "defensive_forces_skillcorner_causal"
            / "phase2_skillcorner_causal.json"
        )

    def trajectory_baseline_dir(self) -> Path:
        """Return the source-isolated Metrica trajectory evaluation directory."""
        return self.settings.project_root / "outputs" / "trajectory_baseline"

    def trajectory_calibration_path(self) -> Path:
        """Return complete-match empirical uncertainty calibration evidence."""
        return self.trajectory_baseline_dir() / "uncertainty_calibration.json"

    def trajectory_summary_path(self) -> Path:
        """Return the compact trajectory baseline evaluation summary."""
        return self.trajectory_baseline_dir() / "summary.json"

    def causal_trajectory_calibration_path(self) -> Path:
        """Return empirical ranges fitted for the causal Phase-2 path."""
        return (
            self.settings.project_root
            / "outputs"
            / "trajectory_baseline_causal"
            / "uncertainty_calibration.json"
        )

    def causal_trajectory_summary_path(self) -> Path:
        """Return the causal Phase-2 calibration gate summary."""
        return (
            self.settings.project_root
            / "outputs"
            / "trajectory_baseline_causal"
            / "summary.json"
        )

    def trajectory_model_path(self, dataset_id: str, horizon_seconds: float) -> Path:
        """Return one held-out interaction suite for a Metrica game and horizon."""
        game_id = dataset_id.removeprefix("metrica-")
        if game_id not in {"sample-game-1", "sample-game-2", "sample-game-3"}:
            raise ValueError("Unsupported Metrica trajectory dataset")
        return (
            self.trajectory_baseline_dir()
            / "models"
            / f"{game_id}-{float(horizon_seconds):.1f}.json"
        )

    def event_tracking_alignment_dir(self) -> Path:
        """Return deterministic Metrica event-to-tracking audit artifacts."""
        return self.settings.project_root / "outputs" / "event_tracking_alignment"

    def event_tracking_alignment_path(self, dataset_id: str) -> Path:
        """Return the event-alignment audit for one supported Metrica game."""
        game_id = dataset_id.removeprefix("metrica-")
        if game_id not in {"sample-game-1", "sample-game-2", "sample-game-3"}:
            raise ValueError("Unsupported Metrica event-alignment dataset")
        return self.event_tracking_alignment_dir() / f"{game_id}.json"

    def event_tracking_alignment_summary_path(self) -> Path:
        """Return the cross-game event-alignment quality summary."""
        return self.event_tracking_alignment_dir() / "latest.json"

    def causal_phase2_dir(self) -> Path:
        """Return strictly causal Phase-2 evaluation artifacts."""
        return self.settings.project_root / "outputs" / "defensive_forces_causal"

    def causal_phase2_report_path(self) -> Path:
        """Return the strictly causal Phase-2 gate report."""
        return self.causal_phase2_dir() / "phase2_causal.json"

    def causal_phase2_model_path(
        self, dataset_id: str, horizon_seconds: float
    ) -> Path:
        """Return a held-out causal Phase-2 suite for one game and horizon."""
        game_id = dataset_id.removeprefix("metrica-")
        if game_id not in {"sample-game-1", "sample-game-2", "sample-game-3"}:
            raise ValueError("Unsupported causal Phase-2 dataset")
        return (
            self.causal_phase2_dir()
            / "models"
            / f"{game_id}-{float(horizon_seconds):.1f}.json"
        )

    def revision_dir(self, analysis_id: str, revision: int) -> Path:
        """Return and create an immutable revision directory."""
        path = (
            self.settings.analyses_dir
            / analysis_id
            / "revisions"
            / str(revision)
        )
        path.mkdir(parents=True, exist_ok=True)
        return path

    def result_path(self, analysis_id: str, revision: int) -> Path:
        """Return the structured result path."""
        return self._snapshot_or_runtime(analysis_id, revision, "result.json")

    def report_path(self, analysis_id: str, revision: int) -> Path:
        """Return the Markdown report path."""
        return self._snapshot_or_runtime(analysis_id, revision, "report.md")

    def animation_path(self, analysis_id: str, revision: int) -> Path:
        """Return the cached event-snapshot animation payload path."""
        return self._snapshot_or_runtime(analysis_id, revision, "animation.json")

    def dense_segment_path(
        self,
        analysis_id: str,
        revision: int,
        cache_key: str,
    ) -> Path:
        """Return one revision-scoped dense event-segment cache path."""
        if not cache_key.isalnum():
            raise ValueError("Invalid dense-segment cache key.")
        path = (
            self.revision_dir(analysis_id, revision)
            / "dense_segments"
            / f"{cache_key}.json"
        )
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    def keyframe_pitch_control_path(
        self,
        analysis_id: str,
        revision: int,
        cache_key: str,
    ) -> Path:
        """Return one revision-scoped key-frame pitch-control cache path."""
        if not cache_key.isalnum():
            raise ValueError("Invalid key-frame pitch-control cache key.")
        path = (
            self.revision_dir(analysis_id, revision)
            / "keyframe_pitch_control"
            / f"{cache_key}.json"
        )
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    def tracking_dir(self, analysis_id: str, revision: int) -> Path:
        """Return revision-scoped continuous-tracking storage."""
        path = self.revision_dir(analysis_id, revision) / "tracking"
        path.mkdir(parents=True, exist_ok=True)
        return path

    def tracking_source_path(self, analysis_id: str, revision: int) -> Path:
        """Return the single retained raw tracking CSV path."""
        return self.tracking_dir(analysis_id, revision) / "source.csv"

    def tracking_events_path(self, analysis_id: str, revision: int) -> Path:
        """Return revision-scoped normalized tracking-provider events."""
        return self.tracking_dir(analysis_id, revision) / "events.csv"

    def tracking_quality_path(self, analysis_id: str, revision: int) -> Path:
        """Return the tracking quality report path."""
        return self.tracking_dir(analysis_id, revision) / "quality.json"

    def animation_mode_dir(
        self,
        analysis_id: str,
        revision: int,
        mode: str,
    ) -> Path:
        """Return a safe mode-specific animation cache directory."""
        if mode not in {"event_snapshot", "continuous_tracking"}:
            raise ValueError("Unsupported animation data mode.")
        path = (
            self.revision_dir(analysis_id, revision)
            / "animation"
            / mode
        )
        path.mkdir(parents=True, exist_ok=True)
        return path

    def animation_manifest_path(
        self,
        analysis_id: str,
        revision: int,
        mode: str,
    ) -> Path:
        """Return a mode-specific animation manifest path."""
        if mode not in {"event_snapshot", "continuous_tracking"}:
            raise ValueError("Unsupported animation data mode.")
        return self._snapshot_or_runtime(
            analysis_id,
            revision,
            f"animation/{mode}/manifest.json",
        )

    def animation_chunk_path(
        self,
        analysis_id: str,
        revision: int,
        mode: str,
        chunk_id: str,
    ) -> Path:
        """Return a safe animation chunk path."""
        safe_id = Path(chunk_id).name
        if safe_id != chunk_id or not safe_id.replace("-", "").isalnum():
            raise ValueError("Invalid animation chunk ID.")
        if mode not in {"event_snapshot", "continuous_tracking"}:
            raise ValueError("Unsupported animation data mode.")
        return self._snapshot_or_runtime(
            analysis_id,
            revision,
            f"animation/{mode}/chunks/{safe_id}.json",
        )

    def animation_imputed_chunk_path(
        self,
        analysis_id: str,
        revision: int,
        chunk_id: str,
        cache_key: str,
    ) -> Path:
        """Return one revision-scoped imputed event-snapshot chunk cache path."""
        safe_id = Path(chunk_id).name
        if safe_id != chunk_id or not safe_id.replace("-", "").isalnum():
            raise ValueError("Invalid animation chunk ID.")
        if not cache_key.isalnum():
            raise ValueError("Invalid imputed-chunk cache key.")
        directory = (
            self.animation_mode_dir(analysis_id, revision, "event_snapshot")
            / "imputed_chunks"
        )
        directory.mkdir(parents=True, exist_ok=True)
        return directory / f"{safe_id}.{cache_key}.json"

    def figure_path(self, analysis_id: str, revision: int, filename: str) -> Path:
        """Resolve a chart filename while preventing path traversal."""
        safe_name = Path(filename).name
        if safe_name != filename or not safe_name.endswith(".png"):
            raise ValueError("Invalid figure filename.")
        return self._snapshot_or_runtime(
            analysis_id, revision, f"figures/{safe_name}"
        )

    def _snapshot_or_runtime(
        self,
        analysis_id: str,
        revision: int,
        relative_path: str,
    ) -> Path:
        """Read revision-one public artifacts from the packaged snapshot."""
        runtime = self.revision_dir(analysis_id, revision) / relative_path
        if runtime.exists() or revision != 1:
            return runtime
        snapshot = self.settings.snapshot_dir / analysis_id / relative_path
        return snapshot if snapshot.exists() else runtime
