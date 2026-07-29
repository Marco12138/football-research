"""Time and possession filter tests."""

from __future__ import annotations

from football_analytics.config import SegmentFilter
from football_analytics.filters import filter_events
from football_analytics.ingestion import load_statsbomb_bundle


def test_custom_time_filter_is_inclusive(statsbomb_files) -> None:
    """Keep events exactly on start and end boundaries."""
    events = load_statsbomb_bundle(statsbomb_files["events"]).events
    filtered = filter_events(
        events,
        SegmentFilter(preset="custom", start_second=10, end_second=20),
    )

    assert filtered["event_id"].tolist() == ["e2", "e3"]


def test_half_and_possession_filter(statsbomb_files) -> None:
    """Combine second-half and possession selection."""
    events = load_statsbomb_bundle(statsbomb_files["events"]).events
    filtered = filter_events(
        events,
        SegmentFilter(preset="second_half", possession_id=2),
    )

    assert filtered["event_id"].tolist() == ["e5", "e6"]
