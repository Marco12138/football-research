"""Tests for standardized action chains and event-only xT."""

from __future__ import annotations

import numpy as np
import pandas as pd

from football_analytics.action_chain import build_action_table
from football_analytics.config import EventValueConfig
from football_analytics.event_value import (
    analyze_event_value,
    fit_xt_model,
    score_actions,
    validate_leave_one_match_out,
)
from football_analytics.ingestion.statsbomb import load_statsbomb_bundle


def test_statsbomb_actions_preserve_possession_outcome(statsbomb_files):
    """Actions inherit outcomes only inside their match/team possession chain."""
    bundle = load_statsbomb_bundle(
        statsbomb_files["events"],
        statsbomb_files["matches"],
        statsbomb_files["lineups"],
        statsbomb_files["three_sixty"],
        match_id=1,
    )
    actions = build_action_table(bundle.events)
    assert actions["action_type"].tolist() == ["Pass", "Shot", "Pass", "Shot"]
    assert actions.iloc[0]["possession_ends_in_goal"]
    assert actions.iloc[2]["possession_ends_in_shot"]
    assert not actions.iloc[2]["possession_ends_in_goal"]
    assert actions.iloc[0]["start_zone"] != actions.iloc[0]["end_zone"]


def test_xt_converges_and_scores_failed_moves_as_terminal():
    """xT is finite and a failed move loses the zone's continuation value."""
    actions = _synthetic_actions(match_count=3)
    model = fit_xt_model(actions)
    scored = score_actions(actions, model)
    assert model["converged"]
    assert np.isfinite(model["xt"]).all()
    failed = scored.loc[scored["result"].eq("failure")].iloc[0]
    assert failed["end_xt"] == 0.0
    assert np.isclose(failed["xt_added"], -failed["start_xt"])
    assert scored.loc[scored["result"].eq("goal"), "value_source"].eq(
        "provider_xg"
    ).all()


def test_leave_one_match_out_is_deterministic_and_uses_complete_matches():
    """Validation repeats stably and never trains on the held-out match."""
    actions = _synthetic_actions(match_count=4)
    first, first_summary = validate_leave_one_match_out(actions)
    second, second_summary = validate_leave_one_match_out(actions)
    pd.testing.assert_frame_equal(first, second)
    assert first_summary == second_summary
    assert first["training_match_count"].eq(3).all()
    assert first["held_out_match_id"].tolist() == [1, 2, 3, 4]


def test_analysis_uses_match_specific_held_out_model():
    """Known training matches use their leakage-safe held-out model artifact."""
    actions = _synthetic_actions(match_count=3)
    config = EventValueConfig()
    global_model = fit_xt_model(actions, config)
    held_out = fit_xt_model(actions.loc[actions["match_id"].ne(1)], config)
    artifact = {
        "schema_version": 1,
        "config": config.to_dict(),
        "global_model": global_model,
        "held_out_models": {"1": held_out},
        "validation": {"status": "validation_not_passed", "limitations": []},
        "provider_scope": "StatsBomb",
    }
    events = _actions_to_events(actions.loc[actions["match_id"].eq(1)])
    result, scored = analyze_event_value(events, artifact, match_id=1)
    assert result["available"]
    assert result["evaluation_mode"] == "held_out_model"
    assert len(scored) > 0
    assert result["team_summary"]


def _synthetic_actions(match_count: int) -> pd.DataFrame:
    """Build balanced multi-match actions with both shot outcomes."""
    rows = []
    index = 0
    for match_id in range(1, match_count + 1):
        for possession in range(1, 9):
            index += 1
            is_attack = possession % 2 == 0
            start_zone = 40 if is_attack else 20
            end_zone = 82 if is_attack else 25
            rows.append({
                "action_id": f"{match_id}-{possession}-move",
                "event_id": f"{match_id}-{possession}-move",
                "match_id": match_id,
                "index": index,
                "period": 1,
                "timestamp": f"00:00:{index:02d}.000",
                "elapsed_seconds": float(index),
                "possession_id": possession,
                "team": "A" if possession % 2 else "B",
                "player": "Player",
                "action_type": "Pass",
                "result": "success" if possession != 3 else "failure",
                "start_zone": start_zone,
                "end_zone": end_zone,
                "shot_xg": np.nan,
                "possession_ends_in_shot": is_attack,
                "possession_ends_in_goal": is_attack and possession == 8,
            })
            if is_attack:
                index += 1
                rows.append({
                    "action_id": f"{match_id}-{possession}-shot",
                    "event_id": f"{match_id}-{possession}-shot",
                    "match_id": match_id,
                    "index": index,
                    "period": 1,
                    "timestamp": f"00:00:{index:02d}.000",
                    "elapsed_seconds": float(index),
                    "possession_id": possession,
                    "team": "B",
                    "player": "Shooter",
                    "action_type": "Shot",
                    "result": "goal" if possession == 8 else "shot",
                    "start_zone": 82,
                    "end_zone": np.nan,
                    "shot_xg": 0.3 if possession == 8 else 0.08,
                    "possession_ends_in_shot": True,
                    "possession_ends_in_goal": possession == 8,
                })
    return pd.DataFrame(rows)


def _actions_to_events(actions: pd.DataFrame) -> pd.DataFrame:
    """Convert synthetic action rows to the normalized event schema."""
    config = EventValueConfig()
    rows = []
    for row in actions.itertuples(index=False):
        start_x = (int(row.start_zone) % config.grid_x + 0.5) * 10
        start_y = (int(row.start_zone) // config.grid_x + 0.5) * 10
        end_x = end_y = None
        if pd.notna(row.end_zone):
            end_x = (int(row.end_zone) % config.grid_x + 0.5) * 10
            end_y = (int(row.end_zone) // config.grid_x + 0.5) * 10
        rows.append({
            "event_id": row.event_id,
            "match_id": row.match_id,
            "index": row.index,
            "period": row.period,
            "timestamp": row.timestamp,
            "elapsed_seconds": row.elapsed_seconds,
            "possession_id": row.possession_id,
            "team": row.team,
            "player": row.player,
            "event_type": row.action_type,
            "location_x": start_x,
            "location_y": start_y,
            "end_location_x": end_x,
            "end_location_y": end_y,
            "pass_outcome": None if row.result == "success" else "Incomplete",
            "shot_outcome": "Goal" if row.result == "goal" else "Saved",
            "shot_xg": row.shot_xg,
        })
    return pd.DataFrame(rows)
