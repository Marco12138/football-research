"""Database access for analysis task metadata."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select

from ..database import AnalysisRecord, ModelFeedbackRecord


class AnalysisRepository:
    """Small repository that keeps session handling out of API routes."""

    def __init__(self, session_factory) -> None:
        self.session_factory = session_factory

    def create(
        self,
        analysis_id: str,
        source: str,
        inputs: dict[str, Any],
        segment: dict[str, Any],
        model_params: dict[str, Any],
    ) -> AnalysisRecord:
        """Create a queued analysis record."""
        with self.session_factory() as session:
            record = AnalysisRecord(
                analysis_id=analysis_id,
                status="queued",
                source=source,
                inputs_json=inputs,
                segment_json=segment,
                model_params_json=model_params,
            )
            session.add(record)
            session.commit()
            session.refresh(record)
            return record

    def get(self, analysis_id: str) -> AnalysisRecord | None:
        """Return one analysis record."""
        with self.session_factory() as session:
            return session.get(AnalysisRecord, analysis_id)

    def list_recent(self, limit: int = 50) -> list[AnalysisRecord]:
        """Return recent analyses for the history page."""
        with self.session_factory() as session:
            statement = (
                select(AnalysisRecord)
                .order_by(AnalysisRecord.created_at.desc())
                .limit(limit)
            )
            return list(session.scalars(statement))

    def mark_running(self, analysis_id: str) -> None:
        """Set task status to running and clear prior errors."""
        self._update(analysis_id, status="running", error_message=None)

    def mark_queued(self, analysis_id: str) -> None:
        """Set an existing analysis back to queued before recalculation."""
        self._update(analysis_id, status="queued", error_message=None)

    def mark_completed(
        self,
        analysis_id: str,
        revision: int,
        match: dict[str, Any],
        capabilities: dict[str, Any],
        segment: dict[str, Any],
        model_params: dict[str, Any],
    ) -> None:
        """Persist successful revision metadata."""
        self._update(
            analysis_id,
            status="completed",
            latest_revision=revision,
            match_json=match,
            capabilities_json=capabilities,
            segment_json=segment,
            model_params_json=model_params,
            error_message=None,
        )

    def mark_failed(self, analysis_id: str, message: str) -> None:
        """Persist a concise task error for status polling."""
        self._update(analysis_id, status="failed", error_message=message)

    def create_feedback(
        self,
        feedback_id: str,
        analysis_id: str,
        revision: int,
        frame_id: str | None,
        start_time: float | None,
        end_time: float | None,
        model_params: dict[str, Any],
        rating: str,
        notes: str | None,
    ) -> ModelFeedbackRecord:
        """Persist one human model review without changing analysis results."""
        with self.session_factory() as session:
            record = ModelFeedbackRecord(
                feedback_id=feedback_id,
                analysis_id=analysis_id,
                revision=revision,
                frame_id=frame_id,
                start_time=start_time,
                end_time=end_time,
                model_params_json=model_params,
                rating=rating,
                notes=notes,
            )
            session.add(record)
            session.commit()
            session.refresh(record)
            return record

    def list_feedback(
        self,
        analysis_id: str,
        revision: int | None = None,
        limit: int = 100,
    ) -> list[ModelFeedbackRecord]:
        """Return recent feedback for one analysis and optional revision."""
        with self.session_factory() as session:
            statement = select(ModelFeedbackRecord).where(
                ModelFeedbackRecord.analysis_id == analysis_id
            )
            if revision is not None:
                statement = statement.where(
                    ModelFeedbackRecord.revision == revision
                )
            statement = statement.order_by(
                ModelFeedbackRecord.created_at.desc()
            ).limit(limit)
            return list(session.scalars(statement))

    def _update(self, analysis_id: str, **values: Any) -> None:
        """Update one record or raise when an ID is unknown."""
        with self.session_factory() as session:
            record = session.get(AnalysisRecord, analysis_id)
            if record is None:
                raise KeyError(f"Unknown analysis_id: {analysis_id}")
            for key, value in values.items():
                setattr(record, key, value)
            record.updated_at = datetime.now(timezone.utc)
            session.commit()
