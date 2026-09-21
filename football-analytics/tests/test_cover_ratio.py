"""Synthetic checks only; no labels are added to any real review database."""

import numpy as np
import pytest

from football_analytics.cover_ratio import RATIOS, ratio_features, select_ratio, engagement_check, mutual_nearest
from football_analytics.defensive_forces_phase2 import phase2_force_features, SCALE_CANDIDATES
from football_analytics.review_srs import sample_reviews, assigned_reviewers, bounds, summarize_reviews, precision_budget


def test_ratio_only_changes_cover_and_preserves_default():
    """Changing the sole ratio cannot change any other force or the old algorithm."""
    args = (np.array([40., 25.]), np.array([1., 2.]), "defender", np.array([[40., 25.], [42., 28.]]),
            np.array([[43., 30.], [65., 35.]]), np.array([64., 34.]), 0.)
    expected = phase2_force_features(*args, SCALE_CANDIDATES[2])[0][1:]
    changed = ratio_features(*args)
    np.testing.assert_allclose(changed[2], expected, atol=1e-12)
    for i in (0, 1, 2, 4):
        np.testing.assert_array_equal(changed[:, i], np.repeat(expected[None, i], 5, axis=0))
    assert not np.allclose(changed[0, 3], changed[4, 3])


def test_training_selection_is_complete_stable_and_tied():
    """Inner selection has deterministic fixed-arm preference and no missing folds."""
    loss = {r: [1., 1.] for r in RATIOS}
    assert select_ratio(loss) == .62
    loss[.3] = [.8, .9]
    assert select_ratio(loss) == .3
    with pytest.raises(ValueError):
        select_ratio({.62: [0.]})
    loss[.3] = [float('nan'), 0.]
    with pytest.raises(ValueError):
        select_ratio(loss)


def test_review_sample_is_unique_and_order_invariant():
    """Independent assignment domains preserve a 90/30 budget regardless of CSV order."""
    pool = [{"case_id": f"{i:020x}", "opponent_id": "A"} for i in range(200)]
    a = sample_reviews(pool); b = sample_reviews(pool[::-1])
    assert a == b and len(a) == 90
    assert sum(len(assigned_reviewers(r)) for r in a) == 120
    assert len({r["case_id"] for r in a}) == 90
    with pytest.raises(ValueError):
        sample_reviews(pool+pool[:1])


def test_exact_bounds_and_three_way_decision():
    """Finite population bounds are not weighted binomial or a central 95% interval."""
    assert bounds(10, 10, 8) == (.8, .8)
    assert bounds(10, 0, 0) == (0., 1.)
    cases = [{"case_id": str(i), "opponent_id": "A", "primary_reviewer": "reviewer_1", "double_review": True} for i in range(10)]
    rows = [{"case_id": c["case_id"], "reviewer_id": w, "relation": "clear", "chosen_opponent_id": "A", "possession": "supported"}
            for c in cases for w in assigned_reviewers(c)]
    assert summarize_reviews(cases, rows[:1], 10)["statistics"] is None
    result = summarize_reviews(cases, rows, 10)
    assert result["gate"] == "supported_for_next_engineering_step" and result["cohen_kappa"] is None
    for row in rows:
        row['relation'] = 'insufficient'
    assert summarize_reviews(cases, rows, 10)["gate"] == "revise_proxy_definition"
    assert summarize_reviews(cases, rows[:18], 10)["gate"] == "pending"
    with pytest.raises(ValueError):
        summarize_reviews(cases, rows+rows[:1], 10)


def test_no_substitution_for_designated_primary():
    """A supportive duplicate cannot replace a missing or rejecting primary."""
    case = {"case_id": "a", "opponent_id": "A", "primary_reviewer": "reviewer_1", "double_review": True}
    yes = {"case_id": "a", "reviewer_id": "reviewer_2", "relation": "clear", "chosen_opponent_id": "A", "possession": "supported"}
    assert summarize_reviews([case], [yes], 1)["statistics"] is None
    result = summarize_reviews([case], [yes, yes | {"reviewer_id": "reviewer_1", "relation": "no_clear"}], 1)
    assert result['statistics']['support'] == 0 and result['agreement'] == 0


def test_finite_budget_is_attainable():
    """The proposed 90-case gate is numerically reachable before any real labeling."""
    budget = precision_budget(1886, 90)
    assert budget['engineering_gate_reachable']
    assert 69 <= budget['critical_support_count'] <= 71
    assert budget['power']['0.85']['power'] > .9


def test_engagement_uses_correct_event_and_t0_fields():
    """Pass recipients and future outcomes cannot enter the engagement comparison."""
    event = {'event_id': 'e', 'event_type': 'on_ball_engagement', 'player_id': 1, 'team_id': 10,
             'player_targeted_id': 2, 'player_in_possession_id': 2, 'period': 1, 'time_start': '00:12.3'}
    frame = {'frame': 133, 'period': 1, 'timestamp': '00:00:12.30', 'player_data': [
        {'player_id': 1, 'x': 0., 'y': 0., 'is_detected': True},
        {'player_id': 2, 'x': 1., 'y': 1., 'is_detected': True}]}
    teams = {'1': '10', '2': '20'}
    good = engagement_check(event, frame, teams)
    assert good['agreement'] is True and good['target_detected'] is True
    assert engagement_check(event | {'x_end': 9999, 'lead_to_goal': True}, frame, teams) == good
    assert engagement_check(event | {'event_type': 'player_possession'}, frame, teams)['reason'] == 'wrong_event_type'
    assert engagement_check(event | {'period': 2}, frame, teams)['reason'] == 'time_mismatch'
    assert engagement_check(event, None, teams)['reason'] == 'missing_frame'
    assert engagement_check(event | {'player_in_possession_id': 3}, frame, teams)['reason'] == 'identity_or_team_mismatch'


def test_mutual_nearest_uses_stable_tie_and_unknown():
    """Reciprocity is a t0 geometric condition with explicit unknown coordinates."""
    xy = np.array([[0., 0.], [2., 0.], [1., 0.]])
    assert mutual_nearest(xy, ['B', 'A', 'O'], ['D', 'D', 'A'], 1, 2)
    xy[2] = np.nan
    assert mutual_nearest(xy, ['B', 'A', 'O'], ['D', 'D', 'A'], 1, 2) is None
