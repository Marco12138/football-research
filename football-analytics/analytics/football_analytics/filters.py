"""Match segment filtering helpers."""

from __future__ import annotations

import pandas as pd

from .config import SegmentFilter


def filter_events(
    events: pd.DataFrame,
    segment: SegmentFilter,
) -> pd.DataFrame:
    """Filter events by half, inclusive elapsed-time range, and possession."""
    segment.validate()
    output = events.copy()
    if segment.preset == "first_half":
        output = output.loc[output["period"].eq(1)]
    elif segment.preset == "second_half":
        output = output.loc[output["period"].eq(2)]

    if segment.start_second is not None:
        output = output.loc[output["elapsed_seconds"].ge(segment.start_second)]
    if segment.end_second is not None:
        output = output.loc[output["elapsed_seconds"].le(segment.end_second)]
    if segment.possession_id is not None:
        output = output.loc[output["possession_id"].eq(segment.possession_id)]
    return output.sort_values("index", kind="stable").reset_index(drop=True)


def segment_label(segment: SegmentFilter) -> str:
    """Return a concise display label for an analysis segment."""
    labels = {
        "full_match": "Full match",
        "first_half": "First half",
        "second_half": "Second half",
        "custom": "Custom interval",
    }
    label = labels[segment.preset]
    details: list[str] = []
    if segment.start_second is not None or segment.end_second is not None:
        start = 0.0 if segment.start_second is None else segment.start_second
        end = "end" if segment.end_second is None else f"{segment.end_second:.0f}s"
        details.append(f"{start:.0f}s-{end}")
    if segment.possession_id is not None:
        details.append(f"possession {segment.possession_id}")
    return f"{label} | {', '.join(details)}" if details else label
