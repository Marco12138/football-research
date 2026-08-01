"""Pydantic request schemas for analysis recalculation."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator


class SegmentRequest(BaseModel):
    """Optional segment overrides for a new analysis revision."""

    preset: str | None = None
    start_second: float | None = Field(default=None, ge=0)
    end_second: float | None = Field(default=None, ge=0)
    possession_id: int | None = None

    @model_validator(mode="after")
    def validate_interval(self):
        """Reject reversed explicit time ranges."""
        if (
            self.start_second is not None
            and self.end_second is not None
            and self.start_second > self.end_second
        ):
            raise ValueError("start_second cannot be greater than end_second")
        return self


class InteractionFieldRequest(BaseModel):
    """Optional Interaction Field parameter overrides."""

    grid_x: int | None = Field(default=None, ge=20, le=120)
    grid_y: int | None = Field(default=None, ge=12, le=80)
    influence_radius: float | None = Field(default=None, gt=0, le=30)
    speed_weight: float | None = Field(default=None, ge=0, le=3)
    direction_weight: float | None = Field(default=None, ge=0, le=3)
    decay_exponent: float | None = Field(default=None, gt=0, le=6)
    max_frames: int | None = Field(default=None, ge=1, le=1000)
    prior_strength: float | None = Field(default=None, ge=0, le=10000)
    speed_percentile: float | None = Field(default=None, ge=50, le=99)
    min_detected_samples: int | None = Field(default=None, ge=1, le=10000)


class RecalculateRequest(BaseModel):
    """Create a new revision from optional filter and model overrides."""

    segment: SegmentRequest | None = None
    interaction_field: InteractionFieldRequest | None = None


class ModelFeedbackRequest(BaseModel):
    """Human tactical review of one frame or selected playback interval."""

    revision: int = Field(ge=1)
    frame_id: str | None = Field(default=None, max_length=120)
    start_time: float | None = Field(default=None, ge=0)
    end_time: float | None = Field(default=None, ge=0)
    model_parameters: dict[str, Any] = Field(default_factory=dict)
    rating: Literal[
        "matches_tactical_intuition",
        "partially_matches",
        "does_not_match",
        "insufficient_data",
    ]
    notes: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def validate_target(self):
        """Require a frame or interval and reject reversed intervals."""
        if self.frame_id is None and self.start_time is None:
            raise ValueError("frame_id or start_time is required")
        if (
            self.start_time is not None
            and self.end_time is not None
            and self.start_time > self.end_time
        ):
            raise ValueError("start_time cannot exceed end_time")
        return self
