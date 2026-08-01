"""Typed temporal football-position objects shared by analytics and APIs."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal


TrackingMode = Literal["event_snapshot", "continuous_tracking"]


@dataclass
class TrackingBall:
    """Ball position in one observed or interpolated frame."""

    x: float
    y: float
    is_interpolated: bool = False
    position_valid: bool = True

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible ball record."""
        return asdict(self)


@dataclass
class TrackingPlayer:
    """One player's position and optional motion attributes."""

    player_id: str
    player_name: str | None
    team_id: str | None
    team_name: str | None
    x: float
    y: float
    vx: float | None = None
    vy: float | None = None
    speed: float | None = None
    orientation: float | None = None
    identity_source: str | None = None
    kinematics_source: str | None = None
    is_provider_extrapolated: bool | None = None
    is_interpolated: bool = False
    abnormal_speed: bool = False
    position_valid: bool = True

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible player record."""
        return asdict(self)


@dataclass
class TrackingFrame:
    """One timestamped football frame in the unified temporal schema."""

    frame_id: str
    timestamp: float
    period: int
    frame_source: str
    is_observed: bool
    is_interpolated: bool
    ball: TrackingBall | None
    players: list[TrackingPlayer]
    event: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible frame payload."""
        return {
            "frame_id": self.frame_id,
            "timestamp": round(float(self.timestamp), 4),
            "period": self.period,
            "frame_source": self.frame_source,
            "is_observed": self.is_observed,
            "is_interpolated": self.is_interpolated,
            "ball": self.ball.to_dict() if self.ball else None,
            "players": [player.to_dict() for player in self.players],
            "event": self.event,
        }


@dataclass
class TrackingSequence:
    """A validated temporal sequence with explicit mode and quality evidence."""

    mode: TrackingMode
    frames: list[TrackingFrame]
    quality: dict[str, Any]
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self, include_frames: bool = True) -> dict[str, Any]:
        """Return a JSON-compatible sequence, optionally omitting large frames."""
        payload: dict[str, Any] = {
            "data_mode": self.mode,
            "quality": self.quality,
            "metadata": self.metadata,
        }
        if include_frames:
            payload["frames"] = [frame.to_dict() for frame in self.frames]
        return payload
