"""Tracking catalog revision routing tests."""

from __future__ import annotations

from football_analytics.config import InteractionFieldConfig, SegmentFilter

from backend.app.main import analysis_service


def test_tracking_recalculation_uses_catalog_builder_and_new_revision(
    monkeypatch,
) -> None:
    """Route a tracking recalc without looking for a StatsBomb events input."""
    analysis_id = analysis_service.new_analysis_id()
    field = InteractionFieldConfig()
    analysis_service.create_record(
        analysis_id,
        "catalog:skillcorner-match-1886347",
        {
            "dataset_id": "skillcorner-match-1886347",
            "dataset_root": "/private/catalog/skillcorner/1886347",
            "provenance": {},
        },
        SegmentFilter(),
        field,
    )
    analysis_service.repository.mark_completed(
        analysis_id,
        1,
        match={"home_team": "Home", "away_team": "Away"},
        capabilities={"continuous_tracking": True},
        segment={
            "preset": "tracking_clip",
            "start_second": 0.0,
            "end_second": 149.9,
            "possession_id": None,
            "label": "连续位置片段",
        },
        model_params=field.to_dict(),
    )
    called = {}

    def fake_tracking_builder(
        selected_analysis_id,
        dataset_id,
        *,
        segment,
        field_config,
        mark_running,
    ):
        called.update(
            {
                "analysis_id": selected_analysis_id,
                "dataset_id": dataset_id,
                "segment": segment,
                "field_config": field_config,
                "mark_running": mark_running,
            }
        )
        analysis_service.repository.mark_completed(
            selected_analysis_id,
            2,
            match={"home_team": "Home", "away_team": "Away"},
            capabilities={"continuous_tracking": True},
            segment=segment.to_dict(),
            model_params=field_config.to_dict(),
        )

    monkeypatch.setattr(
        analysis_service,
        "_run_tracking_catalog_revision",
        fake_tracking_builder,
    )
    requested_segment = {
        "preset": "tracking_clip",
        "start_second": 10.0,
        "end_second": 20.0,
        "possession_id": None,
    }

    analysis_service.run_revision(
        analysis_id,
        requested_segment,
        field.to_dict(),
    )

    record = analysis_service.repository.get(analysis_id)
    assert called["dataset_id"] == "skillcorner-match-1886347"
    assert called["segment"].start_second == 10.0
    assert called["mark_running"] is False
    assert record.latest_revision == 2
    assert record.status == "completed"
