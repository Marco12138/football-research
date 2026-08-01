"""Deterministic event-dense tracking-window selection."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class TrackingWindowSelection:
    """Describe one bounded contiguous provider-frame window."""

    start_frame: int
    max_frames: int
    end_frame: int
    proxy_key_moment_count: int
    target_key_moment_count: int
    available_start_frame: int
    available_end_frame: int
    selection_method: str = "densest_event_window"

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible provenance record."""
        return asdict(self)


def select_skillcorner_tracking_window(
    events: pd.DataFrame,
    *,
    target_key_moments: int = 20,
    preferred_frames: int = 12_000,
    maximum_frames: int = 18_000,
    expansion_frames: int = 3_000,
) -> TrackingWindowSelection:
    """Select the shortest dense SkillCorner window meeting a proxy target.

    Proxy moments use documented shots plus successful progressive or final-
    third-entry passes. The selector reads only the dynamic-event table; the
    JSONL tracking file remains streaming and is loaded only for the selected
    contiguous frame range.
    """
    if target_key_moments <= 0:
        raise ValueError("target_key_moments must be positive.")
    if preferred_frames <= 0 or maximum_frames < preferred_frames:
        raise ValueError("Tracking window frame bounds are invalid.")
    frame_values = pd.to_numeric(events.get("frame_start"), errors="coerce")
    finite_frames = frame_values[np.isfinite(frame_values)]
    if finite_frames.empty:
        raise ValueError("SkillCorner events contain no usable frame_start values.")
    available_start = int(finite_frames.min())
    available_end = int(
        max(
            finite_frames.max(),
            pd.to_numeric(events.get("frame_end"), errors="coerce").max(),
        )
    )
    candidate_frames = sorted(_skillcorner_proxy_frames(events))
    available_frames = available_end - available_start + 1
    window_frames = min(preferred_frames, available_frames)
    maximum = min(maximum_frames, available_frames)
    proxy_target = target_key_moments * 3
    best_start, best_count = _densest_window(
        candidate_frames,
        available_start,
        available_end,
        window_frames,
    )
    while best_count < proxy_target and window_frames < maximum:
        window_frames = min(window_frames + expansion_frames, maximum)
        best_start, best_count = _densest_window(
            candidate_frames,
            available_start,
            available_end,
            window_frames,
        )
    return TrackingWindowSelection(
        start_frame=best_start,
        max_frames=window_frames,
        end_frame=min(best_start + window_frames - 1, available_end),
        proxy_key_moment_count=best_count,
        target_key_moment_count=target_key_moments,
        available_start_frame=available_start,
        available_end_frame=available_end,
    )


def _skillcorner_proxy_frames(events: pd.DataFrame) -> set[int]:
    """Return documented shot and material-pass start frames."""
    output: set[int] = set()
    for _, row in events.iterrows():
        if str(row.get("event_type") or "").strip().lower() != "player_possession":
            continue
        end_type = str(row.get("end_type") or "").strip().lower()
        frame = _optional_int(row.get("frame_start"))
        if frame is None:
            continue
        if end_type == "shot":
            output.add(frame)
            continue
        if end_type != "pass" or not _completed_skillcorner_pass(row):
            continue
        start_x = _number(row.get("x_start"))
        end_x = _number(row.get("player_targeted_x_pass"))
        if start_x is None or end_x is None:
            continue
        left_to_right = (
            str(row.get("attacking_side") or "left_to_right").lower()
            == "left_to_right"
        )
        oriented_start = start_x if left_to_right else -start_x
        oriented_end = end_x if left_to_right else -end_x
        progressive = oriented_end - oriented_start >= 10.0
        final_third_entry = oriented_start < 17.5 <= oriented_end
        if progressive or final_third_entry:
            output.add(frame)
    return output


def _densest_window(
    candidate_frames: list[int],
    available_start: int,
    available_end: int,
    window_frames: int,
) -> tuple[int, int]:
    """Return the earliest highest-count bounded frame window."""
    latest_start = max(available_start, available_end - window_frames + 1)
    starts = {available_start, latest_start}
    starts.update(
        min(max(frame, available_start), latest_start)
        for frame in candidate_frames
    )
    best_start = available_start
    best_count = -1
    for start in sorted(starts):
        end = start + window_frames - 1
        count = sum(start <= frame <= end for frame in candidate_frames)
        if count > best_count:
            best_start, best_count = start, count
    return best_start, max(best_count, 0)


def _completed_skillcorner_pass(row: pd.Series) -> bool:
    """Apply the documented SkillCorner pass outcome semantics."""
    outcome = str(row.get("pass_outcome") or "").strip().lower()
    return outcome in {"", "successful", "nan", "none"}


def _number(value: Any) -> float | None:
    """Return one finite numeric value."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if np.isfinite(number) else None


def _optional_int(value: Any) -> int | None:
    """Return one integer-like frame identifier."""
    number = _number(value)
    return int(number) if number is not None else None
