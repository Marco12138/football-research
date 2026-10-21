"""Diagnostics retain paired rows, immutable labels and training-only decisions."""
import json
from pathlib import Path
import numpy as np
import pytest
from football_analytics import rare_action as ra, event_geometry as eg, team_style as ts

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/"outputs/rare_action"/ra.RUN


def test_prior_is_equal_match_and_train_only():
    rows = [{"match_id": m, "label": label} for m in (1, 2) for label in eg.CLASSES]
    assert np.allclose(ra.training_prior(rows), .25)
    assert np.allclose(ra.adjust_prior(np.array([[.1, .6, .2, .1]]), np.ones(4)/4), [[.1, .6, .2, .1]])
    with pytest.raises(ValueError): ra.adjust_prior(np.ones((1, 4)), np.zeros(4))


def test_metadata_replay_is_normalized_and_row_independent():
    model = {"features": ["x"], "mean": [0.], "scale": [2.], "coefficients": [[1], [0], [-1], [2]], "intercept": [0]*4}
    rows = [{"features": {"x": 4.}}]
    p = ra.from_metadata(model, rows)
    assert p.sum() == pytest.approx(1)
    assert np.allclose(p, ra.from_metadata(model, rows+[ {"features": {"x": -100.}}])[:1])


def test_generic_normalization_does_not_require_leverkusen():
    m = {"home_team": {"home_team_name": "A"}, "away_team": {"away_team_name": "B"}, "home_score": 0, "away_score": 0}
    with pytest.raises(ValueError): ts.normalize([], m)
    assert ts.normalize([], m, reference_team="A")[1]["score_matches_metadata"]


def test_locked_results_and_original_rare_recall_unchanged():
    s = json.loads((OUT/"summary.json").read_text())
    d = next(r for r in s["original"]["decisions"] if r["arm"] == "events_geometry" and r["mode"] == "original_argmax")
    assert d["rare_n"] == 654 and d["rare_recall"] == pytest.approx(17/654)
    assert sum(r["represented"] for r in s["original"]["subtypes"]) == 654
    assert s["original"]["raw_checks_failed"] == 0
    frozen = json.loads((OUT/"selection_freeze.json").read_text())
    ids = {r["match_id"] for r in frozen["matches"]}
    assert len(ids) == 10
    assert ids == {r["match_id"] for r in s["external"]["alignment"]}
    trained = json.loads((OUT/"external_models_frozen.json").read_text())
    for model in trained["models"]: assert not ids.intersection(model["training_matches"])
    assert all(r["review_status"] == "pending" for r in s["cases"])


def test_external_paired_row_hash_and_case_quota():
    s = json.loads((OUT/"summary.json").read_text())
    for mid in {r["match_id"] for r in s["external"]["folds"]}:
        rr = [r for r in s["external"]["folds"] if r["match_id"] == mid]
        assert len({r["paired_row_hash"] for r in rr}) == 1
    original = [c for c in s["cases"] if c["source"] == "original_oof"]
    assert len(original) == 10
    assert max(sum(c["match_id"] == m for c in original) for m in {c["match_id"] for c in original}) <= 2


def test_case_sampling_reproducible():
    rows = [{"event_id": str(i), "match_id": i//2, "period": 1, "possession_id": i, "seconds": i,
             "label": "shot_or_dribble"} for i in range(20)]
    scores = {str(i): np.array([.1, .7, .1, .1]) for i in range(20)}
    kinds = {str(i): "Shot" if i%2 else "Dribble" for i in range(20)}
    assert ra.select_cases(rows, scores, kinds) == ra.select_cases(list(reversed(rows)), scores, kinds)


def test_menu_targets_and_catalog_placeholders():
    from html.parser import HTMLParser
    from backend.app.main import app
    class Links(HTMLParser):
        def handle_starttag(self, tag, attrs):
            if tag == "a": self.links.append(dict(attrs).get("href", ""))
    parser = Links(); parser.links = []
    parser.feed((ROOT/"frontend/templates/base.html").read_text())
    routes = {getattr(r, "path", "") for r in app.routes} | {"/docs"}
    for link in parser.links:
        from urllib.parse import urlsplit
        assert urlsplit(link).path in routes
    catalog = json.loads((ROOT/"frontend/static/i18n/content.json").read_text())
    import re
    for source, target in catalog.items():
        assert set(re.findall(r'\{(\w+)\}', source)) == set(re.findall(r'\{(\w+)\}', target)), source
