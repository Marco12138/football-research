"""SkillCorner source-isolation and quality-label tests."""

from __future__ import annotations

import numpy as np
import pandas as pd

from football_analytics.defensive_forces import GameArrays
from football_analytics.defensive_forces_skillcorner import infer_skillcorner_possession


def test_skillcorner_provider_phase_precedes_distance_fallback() -> None:
    """Published phase ownership must win over contradictory geometry."""
    n = 8
    xy = np.zeros((n, 2, 2), dtype=float)
    xy[:, 0] = [10.0, 20.0]
    xy[:, 1] = [80.0, 20.0]
    ball = np.full((n, 2), [10.1, 20.0])
    game = GameArrays(
        game_id="skillcorner-toy",
        frame=np.arange(10, 18),
        period=np.ones(n, dtype=int),
        timestamp=np.arange(n) / 10.0,
        player_ids=["1", "2"],
        teams=["Home", "Away"],
        xy=xy,
        ball=ball,
        fps=10.0,
        observed_mask=np.ones((n, 2), dtype=bool),
    )
    phases = pd.DataFrame(
        [{"frame_start": 12, "frame_end": 14, "team_in_possession_id": 22}]
    )
    result = infer_skillcorner_possession(game, phases, {"22": "Away"})
    assert result.team[3] == "Away"
    assert result.source[3] == "provider_phase"
    assert result.team[0] == "Home"
    assert result.source[0] == "distance_fallback"
    assert result.audit["provider_distance_disagreement_frames"] == 3
