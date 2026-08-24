"""End-to-end API contract tests."""

from __future__ import annotations

import csv
import io

from fastapi.testclient import TestClient
import numpy as np

from backend.app.main import app


client = TestClient(app)


def test_analysis_api_and_revision_flow(statsbomb_files) -> None:
    """Create, query, render, report, and recalculate one uploaded match."""
    with (
        statsbomb_files["events"].open("rb") as events,
        statsbomb_files["matches"].open("rb") as matches,
        statsbomb_files["lineups"].open("rb") as lineups,
        statsbomb_files["three_sixty"].open("rb") as three_sixty,
    ):
        response = client.post(
            "/api/football/analyses",
            files={
                "events_file": ("events.json", events, "application/json"),
                "matches_file": ("matches.json", matches, "application/json"),
                "lineups_file": ("lineups.json", lineups, "application/json"),
                "three_sixty_file": (
                    "three-sixty.json",
                    three_sixty,
                    "application/json",
                ),
            },
            data={"match_id": "1", "preset": "full_match"},
        )
    assert response.status_code == 202
    analysis_id = response.json()["analysis_id"]

    status = client.get(f"/api/football/analyses/{analysis_id}")
    assert status.status_code == 200
    assert status.json()["status"] == "completed"
    assert status.json()["revision"] == 1

    result = client.get(f"/api/football/analyses/{analysis_id}/results")
    assert result.status_code == 200
    payload = result.json()
    assert payload["analysis_id"] == analysis_id
    assert payload["match"]["home_team"] == "Home FC"
    assert payload["interaction_field"]["available"] is True
    assert len(payload["visualizations"]) == 5
    assert payload["provenance"]["provider"] == "user_upload"
    assert payload["provenance"]["public_distribution_allowed"] is False
    assert payload["metrics"]["teams"][0]["xg"] == 0.35
    assert payload["metrics"]["teams"][1]["xg"] == 0.12
    assert "progressive_passes" in payload["metrics"]["teams"][0]
    assert payload["metrics"]["key_moments"]
    cards = payload["metrics"]["key_moment_research_cards"]
    assert cards
    assert payload["metrics"]["brief_key_moments"] == cards[:3]
    assert all(
        card["importance_score"]
        == round(sum(card["score_breakdown"].values()), 2)
        for card in cards
    )
    assert payload["metrics"]["player_profiles"]
    assert payload["event_value"]["available"] is True
    assert payload["event_value"]["evaluation_mode"] == (
        "global_model_external_application"
    )
    assert payload["capabilities"]["event_value"] is True
    assert payload["links"]["brief_page"].endswith("/brief")
    assert payload["links"]["key_moments_csv"].endswith(
        "/key-moments.csv"
    )
    brief = client.get(payload["links"]["brief_page"])
    assert brief.status_code == 200
    assert "一页复盘简报" in brief.text
    csv_response = client.get(payload["links"]["key_moments_csv"])
    assert csv_response.status_code == 200
    assert "key_moment_research_cards.csv" in csv_response.headers[
        "content-disposition"
    ]

    summary_response = client.get(
        f"/api/football/analyses/{analysis_id}/results/summary"
    )
    assert summary_response.status_code == 200
    summary = summary_response.json()
    assert "events" not in summary
    assert summary["response_mode"] == "summary"
    assert summary["event_collection"]["total_events"] == len(
        payload.get("events", [])
    )
    event_page = client.get(
        f"/api/football/analyses/{analysis_id}/results/events",
        params={"offset": 0, "limit": 2},
    )
    assert event_page.status_code == 200
    assert event_page.json()["returned"] == min(2, len(payload.get("events", [])))
    assert event_page.json()["total_events"] == len(payload.get("events", []))
    cached_summary = client.get(
        f"/api/football/analyses/{analysis_id}/results/summary",
        headers={"If-None-Match": summary_response.headers["etag"]},
    )
    assert cached_summary.status_code == 304
    event_value = client.get(
        f"/api/football/analyses/{analysis_id}/event-value",
        params={"revision": 1},
    )
    assert event_value.status_code == 200
    assert event_value.json()["available"] is True
    assert event_value.json()["validation"]["gate_pass"] is True
    assert event_value.json()["team_summary"]
    csv_rows = list(
        csv.DictReader(
            io.StringIO(csv_response.content.decode("utf-8-sig"))
        )
    )
    assert csv_rows
    assert {
        "analysis_id",
        "revision",
        "event_id",
        "timestamp",
        "team",
        "player",
        "event_type",
        "importance_score",
        "score_breakdown",
        "reason_codes",
        "possession_id",
        "review_status",
    }.issubset(csv_rows[0])

    animation = client.get(
        f"/api/football/analyses/{analysis_id}/animation"
    )
    assert animation.status_code == 200, animation.text
    animation_payload = animation.json()
    assert animation_payload["available"] is True
    assert animation_payload["frame_count_used"] == 4
    assert animation_payload["frames"][0]["players"]

    event_manifest = client.get(
        f"/api/football/analyses/{analysis_id}/animation/manifest"
    )
    assert event_manifest.status_code == 200
    assert event_manifest.json()["schema_version"] == 2
    assert event_manifest.json()["data_mode"] == "event_snapshot"
    assert event_manifest.json()["total_frames"] == 4
    event_chunk = client.get(event_manifest.json()["chunks"][0]["url"])
    assert event_chunk.status_code == 200
    assert event_chunk.json()["frames"][0]["is_observed"] is True
    assert event_chunk.json()["frames"][0]["vector_field"] is None
    actor = next(
        player
        for player in event_chunk.json()["frames"][0]["players"]
        if player["actor"]
    )
    pass_event = event_chunk.json()["frames"][0]["event"]
    assert actor["player_name"] == "Home One"
    assert pass_event["recipient"] == "Home Two"
    assert pass_event["end_location"] == {"x": 48.0, "y": 34.0}
    assert all(
        player["player_id"] is None
        for player in event_chunk.json()["frames"][0]["players"]
    )
    assert event_manifest.json()["capabilities"]["labels"] is True

    dense = client.get(
        f"/api/football/analyses/{analysis_id}/dense-segment",
        params={
            "revision": 1,
            "event_id": "e4",
            "before_seconds": 25,
            "after_seconds": 0,
        },
    )
    assert dense.status_code == 200, dense.text
    dense_payload = dense.json()
    assert dense_payload["data_mode"] == "dense_event_snapshot"
    assert dense_payload["anchor_event_id"] == "e4"
    assert dense_payload["frame_count"] == 2
    assert dense_payload["frames"][-1]["event_type"] == "Shot"
    assert dense_payload["frames"][-1]["players"]
    assert dense_payload["frames"][-1]["is_interpolated"] is False
    assert dense_payload["coverage"]["anonymous_trajectories_created"] is False
    assert payload["links"]["dense_segment"].endswith("/dense-segment")

    pitch_control = client.get(
        f"/api/football/analyses/{analysis_id}/keyframes/e4/pitch-control",
        params={"revision": 1, "model_version": "v2"},
    )
    assert pitch_control.status_code == 200, pitch_control.text
    control_payload = pitch_control.json()
    assert control_payload["schema_version"] == 3
    assert control_payload["model_version"] == "v2"
    assert control_payload["visible_player_count"] == 4
    assert control_payload["total_expected"] == 22
    assert control_payload["frames"][0]["event_id"] == "e4"
    assert control_payload["frames"][0]["is_interpolated"] is False
    assert control_payload["players"][0]["layers"]["control"]
    team_total = (
        np.asarray(control_payload["home_field"])
        + np.asarray(control_payload["away_field"])
    )
    assert np.max(np.abs(team_total - 1.0)) < 1e-6
    assert control_payload["quality"]["probability_normalization_max_error"] < 1e-6
    assert control_payload["calibration_source"] == "position_prior"
    assert payload["links"]["keyframe_pitch_control"].endswith(
        "/keyframes/{event_id}/pitch-control"
    )

    default_pitch_control = client.get(
        f"/api/football/analyses/{analysis_id}/keyframes/e4/pitch-control",
        params={"revision": 1},
    )
    assert default_pitch_control.status_code == 200
    assert default_pitch_control.json()["model_version"] == "v2"

    v1_pitch_control = client.get(
        f"/api/football/analyses/{analysis_id}/keyframes/e4/pitch-control",
        params={"model_version": "v1"},
    )
    assert v1_pitch_control.status_code == 200
    assert v1_pitch_control.json()["model_version"] == "v1"
    assert v1_pitch_control.json()["quality"]["probability_normalization_max_error"] is None
    analysis_page = client.get(f"/analyses/{analysis_id}")
    assert analysis_page.status_code == 200
    assert 'id="return-full-playback"' in analysis_page.text
    assert 'id="dense-event-chain"' in analysis_page.text
    assert 'id="pitch-control-panel"' in analysis_page.text
    assert 'id="pitch-control-model"' in analysis_page.text
    assert 'id="defensive-interaction-panel"' in analysis_page.text
    assert 'id="defensive-interaction-canvas"' in analysis_page.text
    assert 'id="event-value-section"' in analysis_page.text
    frontend_script = client.get("/static/js/analysis.js")
    assert frontend_script.status_code == 200
    assert "await enterDenseSegment(moment)" in frontend_script.text
    assert 'animationState.playbackMode = "dense"' in frontend_script.text
    assert "returnToFullPlayback" in frontend_script.text
    assert "openPitchControl" in frontend_script.text
    assert "renderPitchControlCanvas" in frontend_script.text
    assert "loadDefensiveInteraction" in frontend_script.text
    assert "renderDefensiveFrame" in frontend_script.text
    assert "loadEventValue" in frontend_script.text

    missing_dense_event = client.get(
        f"/api/football/analyses/{analysis_id}/dense-segment",
        params={"event_id": "missing-event"},
    )
    assert missing_dense_event.status_code == 404
    assert missing_dense_event.json()["error"]["code"] == (
        "artifact_not_found"
    )
    missing_dense_revision = client.get(
        f"/api/football/analyses/{analysis_id}/dense-segment",
        params={"revision": 99, "event_id": "e4"},
    )
    assert missing_dense_revision.status_code == 404
    unknown_dense_analysis = client.get(
        "/api/football/analyses/unknown/dense-segment",
        params={"event_id": "e4"},
    )
    assert unknown_dense_analysis.status_code == 404
    assert unknown_dense_analysis.json()["error"]["code"] == (
        "analysis_not_found"
    )
    missing_pitch_event = client.get(
        f"/api/football/analyses/{analysis_id}/keyframes/missing/pitch-control"
    )
    assert missing_pitch_event.status_code == 404
    missing_pitch_revision = client.get(
        f"/api/football/analyses/{analysis_id}/keyframes/e4/pitch-control",
        params={"revision": 99},
    )
    assert missing_pitch_revision.status_code == 404
    unknown_pitch_analysis = client.get(
        "/api/football/analyses/unknown/keyframes/e4/pitch-control"
    )
    assert unknown_pitch_analysis.status_code == 404

    tracking_csv = "\n".join(
        [
            "frame_id,timestamp,period,entity_type,player_id,player_name,team_id,team_name,x,y",
            "1,0.00,1,player,101,Home One,10,Home FC,20.0,30.0",
            "1,0.00,1,player,201,Away One,20,Away FC,80.0,50.0",
            "1,0.00,1,ball,,,,,60.0,40.0",
            "2,0.04,1,player,101,Home One,10,Home FC,20.1,30.0",
            "2,0.04,1,player,201,Away One,20,Away FC,79.9,50.0",
            "2,0.04,1,ball,,,,,60.1,40.0",
            "3,0.08,1,player,101,Home One,10,Home FC,20.2,30.0",
            "3,0.08,1,player,201,Away One,20,Away FC,79.8,50.0",
            "3,0.08,1,ball,,,,,60.2,40.0",
        ]
    )
    tracking = client.post(
        f"/api/football/analyses/{analysis_id}/tracking",
        files={
            "tracking_file": (
                "tracking.csv",
                tracking_csv.encode("utf-8"),
                "text/csv",
            )
        },
        data={
            "revision": "1",
            "smoothing_window": "1",
            "chunk_duration_seconds": "5",
        },
    )
    assert tracking.status_code == 200
    assert tracking.json()["quality"]["estimated_fps"] == 25.0
    assert tracking.json()["quality"]["capabilities"]["vector_field"] is True

    quality = client.get(
        f"/api/football/analyses/{analysis_id}/tracking/quality?revision=1"
    )
    assert quality.status_code == 200
    assert quality.json()["total_frame_count"] == 3

    tracking_manifest = client.get(
        f"/api/football/analyses/{analysis_id}/animation/manifest?revision=1"
    )
    assert tracking_manifest.status_code == 200
    tracking_manifest_payload = tracking_manifest.json()
    assert tracking_manifest_payload["schema_version"] == 2
    assert tracking_manifest_payload["data_mode"] == "continuous_tracking"
    assert tracking_manifest_payload["total_frames"] == 3
    assert tracking_manifest_payload["chunks"][0]["frame_count"] == 3
    tracking_chunk = client.get(
        tracking_manifest_payload["chunks"][0]["url"],
        headers={"Accept-Encoding": "gzip"},
    )
    assert tracking_chunk.status_code == 200
    assert tracking_chunk.json()["frames"][0]["vector_field"]["u"]
    assert tracking_chunk.json()["frames"][0]["scalar_fields"]["difference"]

    feedback = client.post(
        f"/api/football/analyses/{analysis_id}/model-feedback",
        json={
            "revision": 1,
            "frame_id": "2",
            "start_time": 0.04,
            "end_time": 5.04,
            "model_parameters": tracking_manifest_payload["model_parameters"],
            "rating": "partially_matches",
            "notes": "Pressure shape is plausible but needs more defenders.",
        },
    )
    assert feedback.status_code == 201
    assert feedback.json()["rating"] == "partially_matches"
    assert "not proof" in feedback.json()["interpretation_boundary"]
    feedback_list = client.get(
        f"/api/football/analyses/{analysis_id}/model-feedback?revision=1"
    )
    assert feedback_list.status_code == 200
    assert len(feedback_list.json()["feedback"]) == 1
    assert feedback_list.json()["feedback"][0]["frame_id"] == "2"

    event_feedback = client.post(
        f"/api/football/analyses/{analysis_id}/model-feedback",
        json={
            "revision": 1,
            "frame_id": "e2",
            "start_time": 5.0,
            "end_time": 15.0,
            "rating": "matches_tactical_intuition",
            "notes": "Progressive pass selection matches the review intent.",
        },
    )
    assert event_feedback.status_code == 201
    reviewed_csv = client.get(
        f"/api/football/analyses/{analysis_id}/key-moments.csv?revision=1"
    )
    reviewed_rows = list(
        csv.DictReader(
            io.StringIO(reviewed_csv.content.decode("utf-8-sig"))
        )
    )
    reviewed_pass = next(
        row for row in reviewed_rows if row["event_id"] == "e2"
    )
    assert (
        reviewed_pass["review_status"]
        == "matches_tactical_intuition"
    )
    assert reviewed_pass["review_count"] == "1"

    invalid_feedback = client.post(
        f"/api/football/analyses/{analysis_id}/model-feedback",
        json={
            "revision": 1,
            "frame_id": "2",
            "rating": "scientifically_validated",
        },
    )
    assert invalid_feedback.status_code == 422
    assert invalid_feedback.json()["error"]["code"] == "validation_error"

    invalid_tracking = client.post(
        f"/api/football/analyses/{analysis_id}/tracking",
        files={
            "tracking_file": (
                "invalid.csv",
                b"frame_id,timestamp\n1,0.0\n",
                "text/csv",
            )
        },
        data={"revision": "1"},
    )
    assert invalid_tracking.status_code == 422
    assert invalid_tracking.json()["error"]["code"] == "invalid_request"

    mismatched_tracking_csv = tracking_csv.replace(
        "Home FC",
        "Provider Home",
    ).replace(
        "Away FC",
        "Provider Away",
    )
    mismatched_tracking = client.post(
        f"/api/football/analyses/{analysis_id}/tracking",
        files={
            "tracking_file": (
                "mismatched.csv",
                mismatched_tracking_csv.encode("utf-8"),
                "text/csv",
            )
        },
        data={"revision": "1", "smoothing_window": "1"},
    )
    assert mismatched_tracking.status_code == 200
    mismatch_quality = mismatched_tracking.json()["quality"]
    assert mismatch_quality["team_mapping_complete"] is False
    assert mismatch_quality["capabilities"]["scalar_field"] is False
    assert any(
        row["feature"] == "team_fields"
        for row in mismatch_quality["unsupported"]
    )

    figure = client.get(payload["visualizations"][0]["url"])
    assert figure.status_code == 200
    assert figure.headers["content-type"] == "image/png"
    assert len(figure.content) > 1000

    report = client.get(
        f"/api/football/analyses/{analysis_id}/report?format=json"
    )
    assert report.status_code == 200
    assert "markdown" in report.json()

    recalculated = client.post(
        f"/api/football/analyses/{analysis_id}/recalculate",
        json={
            "segment": {
                "preset": "custom",
                "start_second": 10,
                "end_second": 30,
            },
            "interaction_field": {
                "grid_x": 24,
                "grid_y": 16,
                "influence_radius": 8,
            },
        },
    )
    assert recalculated.status_code == 202
    revised_status = client.get(f"/api/football/analyses/{analysis_id}").json()
    assert revised_status["status"] == "completed"
    assert revised_status["revision"] == 2
    revised = client.get(f"/api/football/analyses/{analysis_id}/results").json()
    assert revised["segment"]["start_second"] == 10
    assert revised["interaction_field"]["parameters"]["grid_x"] == 24


def test_unknown_analysis_uses_error_contract() -> None:
    """Return a stable external error envelope for unknown IDs."""
    response = client.get("/api/football/analyses/not-a-real-id")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "analysis_not_found"
