"""Regression checks against the additive real Metrica run, without refitting models."""

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT/"outputs/residual_diagnostics/20260919-residual-crossfit-v1"


def test_completed_run_keeps_frozen_bytes_and_all_cases():
    """The published artifact set must retain the precommitted case membership."""
    manifest = json.loads((RUN/"manifest.json").read_text())
    assert manifest["status"] == "completed" and not manifest["scientific_gate_passed"]
    for name, expected in manifest["result_hashes"].items():
        assert hashlib.sha256((RUN/name).read_bytes()).hexdigest() == expected, name
    cases = pd.read_csv(RUN/"sampling_manifest.csv")
    assert len(cases) == 60 and cases.candidate_type.eq("single").sum() == 40
    assert not cases.duplicated(["match_id", "period", "start_time"]).any()
    for row in cases.itertuples():
        case = json.loads((RUN/"cases"/f"{row.case_id}.json").read_text())
        assert case["opponent_id"] == row.opponent_id and case["frames"]
        assert not case["quality"]["interpolated"] and case["analysis_id"] == manifest["analysis_id"]


def test_all_comparisons_have_same_rows_and_unchanged_outer_null():
    """Negative outcomes and identical membership remain in all 945 comparison rows."""
    rows = pd.read_csv(RUN/"evaluation.csv")
    assert len(rows) == 945
    assert (rows.gain_pct < 0).any()
    for _, subset in rows.groupby(["test_match", "state", "horizon_seconds"]):
        assert subset.row_hash.nunique() == 1 and subset.sample_count.nunique() == 1
        reference = subset[subset.comparison == "vs_K_gs_b"]
        np.testing.assert_allclose(reference.baseline_rmse, reference.baseline_rmse.iloc[0], atol=1e-12, rtol=0)
    assert len(pd.read_csv(RUN/"legacy_e.csv")) == 45
    audit = pd.read_csv(RUN/"inner_baseline.csv")
    for row in audit[audit.split == "inner_held_out"].itertuples():
        train, held = set(row.train_members.split("+")), set(row.evaluation_members.split("+"))
        assert train.isdisjoint(held)
        assert all(not item.startswith(row.test_match+"|") for item in train | held)


def test_in_sample_reproduces_old_temporal_and_e_values():
    """The added OOF diagnostic must not rewrite its existing comparator results."""
    new = pd.read_csv(RUN/"evaluation.csv")
    old = pd.read_csv(ROOT/"outputs/temporal_diagnostics/20260919-temporal-response-v1/evaluation.csv")
    keys = ["test_match", "state", "horizon_seconds"]
    for name in ("linear", "quadratic"):
        a = new[(new.residual_mode == "in_sample") & (new.model == name) & (new.comparison == "vs_K_gs_b")].sort_values(keys)
        b = old[old.comparison == name+"_vs_K_gs_b"].sort_values(keys)
        np.testing.assert_allclose(a[["baseline_rmse", "candidate_rmse"]], b[["baseline_rmse", "candidate_rmse"]], atol=1e-12, rtol=0)
    legacy = pd.read_csv(RUN/"legacy_e.csv").query("residual_mode == 'in_sample'").sort_values(keys)
    e = pd.read_csv(ROOT/"outputs/target_dynamics/20260915-target-feasibility-v1/closeout_evaluation.csv")
    e = e.query("source == 'Metrica' and comparison == 'E'").sort_values(keys)
    np.testing.assert_allclose(legacy[["baseline_rmse", "candidate_rmse"]], e[["baseline_rmse", "candidate_rmse"]], atol=1e-12, rtol=0)
