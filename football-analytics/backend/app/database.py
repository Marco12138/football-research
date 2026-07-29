"""SQLAlchemy database model and session factory."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import DateTime, Float, Integer, JSON, String, Text, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker


class Base(DeclarativeBase):
    """Base class for MVP database tables."""


class AnalysisRecord(Base):
    """Persistent task metadata; large results remain on the filesystem."""

    __tablename__ = "football_analyses"

    analysis_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    source: Mapped[str] = mapped_column(String(80), nullable=False)
    latest_revision: Mapped[int] = mapped_column(Integer, default=0)
    inputs_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    match_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    capabilities_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    segment_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    model_params_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )


class ModelFeedbackRecord(Base):
    """Human review tied to one immutable analysis revision and frame interval."""

    __tablename__ = "football_model_feedback"

    feedback_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    analysis_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    revision: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    frame_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    start_time: Mapped[float | None] = mapped_column(Float, nullable=True)
    end_time: Mapped[float | None] = mapped_column(Float, nullable=True)
    model_params_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    rating: Mapped[str] = mapped_column(String(40), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
    )


def create_database(database_url: str):
    """Create SQLite-compatible engine and session factory."""
    connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
    engine = create_engine(database_url, connect_args=connect_args)
    Base.metadata.create_all(engine)
    return engine, sessionmaker(bind=engine, expire_on_commit=False)
