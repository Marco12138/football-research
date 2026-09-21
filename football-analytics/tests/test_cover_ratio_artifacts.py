"""Real-run regression checks without refitting or requiring favorable outcomes."""

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from football_analytics.cover_ratio import RATIOS, select_ratio
from football_analytics.review_srs import assigned_reviewers

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT/"outputs/residual_diagnostics/20260921-cover-ratio-v1"


def test_frozen_artifacts_and_review_assignments_are_unchanged():
    """All completed bytes, 90 distinct cases and 120 assignments remain auditable."""
    manifest = json.loads((RUN/"manifest.json").read_text())
    assert manifest["status"] == "completed" and not manifest["scientific_gate_passed"]
    for name, expected in manifest["result_hashes"].items():
        assert hashlib.sha256((RUN/name).read_bytes()).hexdigest() == expected, name
    cases = pd.read_csv(RUN/"sampling_manifest.csv").to_dict("records")
    assert len({c["case_id"] for c in cases}) == 90
    assert sum(len(assigned_reviewers(c)) for c in cases) == 120
    reviews = pd.read_csv(RUN/"review_template.csv")
    assert len(reviews) == 120
    for c in cases:
        exported = json.loads((RUN/"cases"/f'{c["case_id"]}.json').read_text())
        assert exported["primary_reviewer"] == c["primary_reviewer"]
        assert exported["analysis_id"] == manifest["analysis_id"]
        assert exported["frames"] and not exported["quality"]["interpolated"]


def test_same_rows_fixed_arm_replication_and_complete_comparisons():
    """The new fixed arm reproduces the historical OOF independent-horizon fit."""
    rows = pd.read_csv(RUN/"evaluation.csv")
    assert len(rows) == 135
    for _, part in rows.groupby(["test_match", "state", "horizon_seconds"]):
        assert part.row_hash.nunique() == part.sample_count.nunique() == 1
        assert set(zip(part.model, part.comparison)) == {
            ("fixed", "vs_K_gs_b"), ("learned", "vs_K_gs_b"), ("learned", "vs_fixed")}
    old = pd.read_csv(ROOT/"outputs/residual_diagnostics/20260919-residual-crossfit-v1/evaluation.csv")
    old = old.query("residual_mode == 'leave_half_out' and model == 'per_horizon' and comparison == 'vs_K_gs_b'")
    keys = ["test_match", "state", "horizon_seconds"]
    fixed = rows.query("model == 'fixed'").sort_values(keys)
    np.testing.assert_allclose(fixed[["baseline_rmse", "candidate_rmse"]],
                               old.sort_values(keys)[["baseline_rmse", "candidate_rmse"]], atol=1e-9, rtol=0)


def test_training_side_selection_and_half_residuals_exclude_held_out_data():
    """Inspect every stored tuning and OOF split, not only selected coefficients."""
    inner = pd.read_csv(RUN/"inner_selection.csv")
    selected = pd.read_csv(RUN/"selected_parameters.csv")
    assert len(inner) == 30
    for row in inner.itertuples():
        assert len({row.outer_test, row.inner_train, row.inner_validation}) == 3
        assert row.horizon_seconds == 3
    for row in selected.itertuples():
        losses = {ratio: inner[(inner.outer_test == row.test_match) & (inner["lambda"] == ratio)].mse_m2.tolist() for ratio in RATIOS}
        assert select_ratio(losses) == row.selected_lambda
    audit = pd.read_csv(RUN/"crossfit_audit.csv")
    for row in audit.itertuples():
        outer = row.stage.split("_")[0]
        training = row.training_halves.split("+")
        assert row.residual_half not in training
        assert all(not half.startswith(outer+"|") for half in training+[row.residual_half])
        if "_inner_" in row.stage:
            inner_validation = row.stage.split("_inner_")[1]
            assert all(not half.startswith(inner_validation+"|") for half in training+[row.residual_half])


def test_gate_is_derived_not_assumed_and_missing_audits_are_retained():
    """No positive-only filtering or conversion of geometry into human judgments."""
    summary = pd.read_csv(RUN/"summary.csv")
    folds = pd.read_csv(RUN/"evaluation.csv")
    main = summary.query("comparison == 'vs_fixed' and state == 'all' and horizon_seconds == 3").iloc[0]
    short = folds.query("comparison == 'vs_fixed' and state == 'all' and horizon_seconds == 1")
    expected = bool(main.gain_pct >= .5 and main.positive_folds == 3 and (short.gain_pct >= -1).all())
    public = json.loads((RUN/"public_summary.json").read_text())
    assert public["investment_criterion_met"] is expected
    assert not public["s5_authorized"] and not public["default_model_changed"]
    checks = pd.read_csv(RUN/"engagement_checks.csv")
    assert len(checks) == 8911 and checks.status.eq("unavailable").any()
    assert len(pd.read_csv(RUN/"offball_checks.csv")) == 1886
