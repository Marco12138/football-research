"""Compact, display-safe summaries of strong-null research artifacts."""

from __future__ import annotations

import json
import hashlib
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd


DISPLAY_MODELS = (
    "constant_velocity",
    "damping_only",
    "raw_ca",
    "shrunk_ca",
    "general_kinematic",
    "phase1_interaction",
    "phase2_interaction",
)
FACTOR_MODELS = (
    "factor_ball_carrier",
    "factor_threat_opponents",
    "factor_teammate_repulsion",
    "factor_goal_side",
    "factor_formation_recovery",
)


def build_public_evidence(output_dir: str | Path) -> dict[str, Any]:
    """Aggregate detailed CSV evidence into a bounded public API payload."""
    root = Path(output_dir)
    summary = json.loads((root / "summary.json").read_text(encoding="utf-8"))
    models = pd.read_csv(root / "model_comparison.csv")
    coefficients = pd.read_csv(root / "fold_parameters.csv", low_memory=False)
    collinearity = pd.read_csv(root / "collinearity.csv")
    permutation = pd.read_csv(root / "permutation.csv")
    bootstrap = _read_optional_csv(root / "robustness_bootstrap.csv")
    radial = pd.read_csv(root / "radial_profile.csv")
    uncertainty = pd.read_csv(root / "uncertainty_coverage.csv")
    stream = json.loads((root / "stream_decimation.json").read_text(encoding="utf-8"))

    payload = {
        "schema_version": 2,
        "data_revision": _artifact_digest(
            root,
            (
                "summary.json",
                "model_comparison.csv",
                "fold_parameters.csv",
                "collinearity.csv",
                "permutation.csv",
                "robustness_bootstrap.csv",
                "radial_profile.csv",
                "uncertainty_coverage.csv",
                "stream_decimation.json",
            ),
        ),
        "protocol": summary["protocol"],
        "release_status": summary["release_status"],
        "strict_primary_gate_passed": summary["strict_primary_gate_passed"],
        "sources": summary["sources"],
        "primary_model_comparison": _model_means(models, horizon=1.0),
        "horizon_comparison": _model_means(models, horizon=None),
        "single_factor_comparison": _factor_means(models),
        "factor_coefficients": _factor_coefficients(coefficients),
        "h_scaling": _h_scaling(coefficients),
        "collinearity": _collinearity_summary(collinearity),
        "permutation": permutation.replace({np.nan: None}).to_dict("records"),
        "within_match_bootstrap": bootstrap.replace({np.nan: None}).to_dict("records"),
        "alignment_sensitivity": _alignment_sensitivity(root, summary),
        "stream_decimation": stream,
        "uncertainty": _uncertainty_summary(uncertainty),
        "radial_profile": _radial_summary(radial),
        "limitations": summary.get("limitations", []),
        "evidence_labels": {
            "primary": "held_out_complete_match",
            "single_factors": "exploratory_same_rows",
            "h_scaling": "mechanism_diagnostic_not_physical_proof",
            "permutation": "exploratory_fitted_correction_shift",
            "stream_decimation": "exploratory_changed_history_window",
            "within_match_bootstrap": "descriptive_ten_second_blocks_not_population_inference",
            "alignment_sensitivity": "descriptive_three_match_association_only",
        },
        "artifact_paths": {
            "preregistration": "docs/preregistration/phase2-strong-kinematic-null-v1.md",
            "results": "docs/strong-kinematic-null-results.md",
            "model_comparison": "outputs/strong_kinematic_null/model_comparison.csv",
            "coefficients": "outputs/strong_kinematic_null/fold_parameters.csv",
            "uncertainty": "outputs/strong_kinematic_null/uncertainty_coverage.csv",
            "stream_decimation": "outputs/strong_kinematic_null/stream_decimation.csv",
            "bootstrap": "outputs/strong_kinematic_null/robustness_bootstrap.csv",
        },
    }
    return _json_safe(payload)


def _read_optional_csv(path: Path) -> pd.DataFrame:
    """Read an optional diagnostic table without breaking the public page."""
    if not path.exists() or path.stat().st_size == 0:
        return pd.DataFrame()
    return pd.read_csv(path)


def _artifact_digest(root: Path, names: tuple[str, ...]) -> str:
    """Hash the exact public evidence inputs for cache invalidation."""
    digest = hashlib.sha256()
    for name in names:
        path = root / name
        digest.update(name.encode("utf-8"))
        if path.exists():
            digest.update(path.read_bytes())
        else:
            digest.update(b"<missing>")
    return digest.hexdigest()


def _model_means(frame: pd.DataFrame, horizon: float | None) -> list[dict[str, Any]]:
    """Average held-out RMSE by source, horizon, and named model."""
    selected = frame[frame["model"].isin(DISPLAY_MODELS)].copy()
    if horizon is not None:
        selected = selected[np.isclose(selected["horizon_seconds"], horizon)]
    grouped = selected.groupby(
        ["source", "horizon_seconds", "model"], sort=True, dropna=False
    ).agg(
        mean_rmse=("position_rmse", "mean"),
        mean_tangential_rmse=("tangential_rmse", "mean"),
        mean_normal_rmse=("normal_rmse", "mean"),
        match_count=("test_match", "nunique"),
        sample_count=("sample_count", "sum"),
    ).reset_index()
    baseline = grouped[grouped["model"] == "general_kinematic"].set_index(
        ["source", "horizon_seconds"]
    )["mean_rmse"]
    grouped["improvement_vs_general_kinematic"] = grouped.apply(
        lambda row: (
            (baseline.loc[(row["source"], row["horizon_seconds"])] - row["mean_rmse"])
            / baseline.loc[(row["source"], row["horizon_seconds"])]
        ),
        axis=1,
    )
    return grouped.round(8).to_dict("records")


def _factor_means(frame: pd.DataFrame) -> list[dict[str, Any]]:
    """Summarize single-factor held-out increments on identical rows."""
    selected = frame[
        frame["model"].isin(FACTOR_MODELS)
        & np.isclose(frame["horizon_seconds"], 1.0)
    ].copy()
    grouped = selected.groupby(["source", "model"], sort=True).agg(
        mean_rmse=("position_rmse", "mean"),
        mean_improvement=("improvement_vs_general_kinematic", "mean"),
        positive_folds=("improvement_vs_general_kinematic", lambda values: int(np.sum(values > 0))),
        fold_count=("test_match", "nunique"),
    ).reset_index()
    return grouped.round(8).to_dict("records")


def _factor_coefficients(frame: pd.DataFrame) -> list[dict[str, Any]]:
    """Aggregate raw factor coefficients while retaining position/state labels."""
    selected = frame[
        (frame["family"] == "interaction_models")
        & (frame["model"] == "phase2_interaction")
        & (frame["level"] == "group_coefficients")
        & frame["coefficient"].notna()
    ].copy()
    grouped = selected.groupby(
        ["source", "horizon_seconds", "model", "level", "group_state", "term"],
        sort=True,
    ).agg(
        mean_coefficient=("coefficient", "mean"),
        standard_deviation=("coefficient", "std"),
        positive_fraction=("coefficient", lambda values: float(np.mean(values > 0))),
        fold_count=("fold", "nunique"),
    ).reset_index()
    grouped["sign_stable_70pct"] = np.maximum(
        grouped["positive_fraction"], 1 - grouped["positive_fraction"]
    ) >= 0.70
    return grouped.round(8).to_dict("records")


def _h_scaling(frame: pd.DataFrame) -> list[dict[str, Any]]:
    """Test whether interaction delta-velocity coefficients scale with horizon."""
    selected = frame[
        (frame["family"] == "interaction_models")
        & (frame["model"] == "phase2_interaction")
        & (frame["level"] == "group_coefficients")
        & frame["coefficient"].notna()
    ].copy()
    means = selected.groupby(
        ["source", "term", "group_state", "horizon_seconds"], sort=True
    )["coefficient"].mean().reset_index()
    rows: list[dict[str, Any]] = []
    for keys, group in means.groupby(["source", "term", "group_state"], sort=True):
        x = group["horizon_seconds"].to_numpy(dtype=float)
        y = group["coefficient"].to_numpy(dtype=float)
        slope = float(np.dot(x, y) / np.dot(x, x))
        fitted = slope * x
        denominator = float(np.sum((y - np.mean(y)) ** 2))
        r2 = 1.0 - float(np.sum((y - fitted) ** 2)) / denominator if denominator > 1e-12 else None
        rows.append(
            {
                "source": keys[0],
                "term": keys[1],
                "position_group": keys[2],
                "through_origin_slope": slope,
                "through_origin_r2": r2,
                "coefficient_h_correlation": (
                    float(np.corrcoef(x, y)[0, 1]) if np.std(y) > 1e-12 else None
                ),
                "horizons": [float(value) for value in x],
                "mean_coefficients": [float(value) for value in y],
                "supports_constant_acceleration_shape": bool(r2 is not None and r2 >= 0.7),
            }
        )
    return rows


def _collinearity_summary(frame: pd.DataFrame) -> dict[str, Any]:
    """Return fold condition numbers and the strongest component correlations."""
    condition = frame[frame["diagnostic"] == "condition_number"].copy()
    correlation = frame[
        frame["diagnostic"] == "pearson_component_correlation"
    ].copy()
    correlation["absolute_value"] = correlation["value"].abs()
    top = correlation.sort_values(
        ["source", "absolute_value"], ascending=[True, False], kind="stable"
    ).groupby("source", sort=True).head(8)
    return {
        "condition_numbers": condition[
            ["source", "fold", "test_match", "value", "sample_count"]
        ].round(8).to_dict("records"),
        "top_absolute_correlations": top[
            ["source", "fold", "term_a", "term_b", "value", "sample_count"]
        ].round(8).to_dict("records"),
    }


def _uncertainty_summary(frame: pd.DataFrame) -> list[dict[str, Any]]:
    """Aggregate empirical radius coverage without hiding failed cells."""
    grouped = frame.groupby(
        ["source", "horizon_seconds", "model", "nominal_coverage"], sort=True
    ).agg(
        mean_radius_metres=("empirical_radius_metres", "mean"),
        mean_actual_coverage=("actual_coverage", "mean"),
        passed_cells=("status", lambda values: int(np.sum(values == "passed_empirical_80_range"))),
        cell_count=("status", "size"),
    ).reset_index()
    return grouped.round(8).to_dict("records")


def _radial_summary(frame: pd.DataFrame) -> list[dict[str, Any]]:
    """Aggregate fixed-bin nearest-opponent residual profiles by provider."""
    grouped = frame.groupby(
        ["source", "distance_lower_metres", "distance_upper_metres"], sort=True
    ).agg(
        mean_radial_residual_metres=("mean_radial_residual_metres", "mean"),
        sample_count=("sample_count", "sum"),
    ).reset_index()
    return grouped.round(8).to_dict("records")


def _alignment_sensitivity(root: Path, summary: dict[str, Any]) -> dict[str, Any]:
    """Describe the three-point Metrica alignment/effect relationship only."""
    rows: list[dict[str, Any]] = []
    folds = summary.get("sources", {}).get("Metrica", {}).get("folds", {})
    alignment_root = root.parent / "event_tracking_alignment"
    for game_id, result in folds.items():
        path = alignment_root / f"{game_id}.json"
        if not path.exists():
            continue
        payload = json.loads(path.read_text(encoding="utf-8"))
        rows.append(
            {
                "game_id": game_id,
                "event_tracking_match_rate": payload.get("summary", {}).get("match_rate"),
                "interaction_improvement": result.get("relative_improvement"),
            }
        )
    if len(rows) < 3:
        return {"available": False, "rows": rows}
    x = np.asarray([row["event_tracking_match_rate"] for row in rows], dtype=float)
    y = np.asarray([row["interaction_improvement"] for row in rows], dtype=float)
    rank_x = pd.Series(x).rank(method="average").to_numpy()
    rank_y = pd.Series(y).rank(method="average").to_numpy()
    return {
        "available": True,
        "rows": rows,
        "pearson_correlation": float(np.corrcoef(x, y)[0, 1]),
        "spearman_correlation": float(np.corrcoef(rank_x, rank_y)[0, 1]),
        "independent_match_count": len(rows),
        "inference_status": "descriptive_only_n_equals_3",
    }


def _json_safe(value: Any) -> Any:
    """Recursively replace NumPy values and non-finite floats for strict JSON."""
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_json_safe(item) for item in value]
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        return float(value) if np.isfinite(value) else None
    if isinstance(value, np.bool_):
        return bool(value)
    return value
