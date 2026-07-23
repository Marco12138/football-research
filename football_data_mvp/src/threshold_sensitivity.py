"""Threshold sensitivity analysis for the nearest-defender pressure proxy."""

from __future__ import annotations

from collections.abc import Iterable

import numpy as np
import pandas as pd

from .config import DEFAULT_CONFIG, ProjectConfig


def create_pressure_thresholds(
    config: ProjectConfig = DEFAULT_CONFIG,
) -> np.ndarray:
    """Create the inclusive metre threshold grid configured for the project."""
    count = int(
        round(
            (config.pressure_sensitivity_max_m - config.pressure_sensitivity_min_m)
            / config.pressure_sensitivity_step_m
        )
    )
    return np.round(
        config.pressure_sensitivity_min_m
        + np.arange(count + 1) * config.pressure_sensitivity_step_m,
        3,
    )


def calculate_threshold_sensitivity(
    pressure_data: pd.DataFrame,
    thresholds: Iterable[float] | None = None,
    scope: str = "overall",
    config: ProjectConfig = DEFAULT_CONFIG,
) -> pd.DataFrame:
    """Evaluate binary pressure-label performance across distance thresholds."""
    required = {"nearest_defender_distance_m", "statsbomb_under_pressure"}
    missing = required.difference(pressure_data.columns)
    if missing:
        raise ValueError(f"Threshold sensitivity data is missing: {sorted(missing)}")
    if pressure_data.empty:
        raise ValueError("Threshold sensitivity requires at least one pass.")

    threshold_values = (
        create_pressure_thresholds(config)
        if thresholds is None
        else np.asarray(list(thresholds), dtype=float)
    )
    if threshold_values.size == 0:
        raise ValueError("Threshold sensitivity requires at least one threshold.")

    distances = pd.to_numeric(
        pressure_data["nearest_defender_distance_m"], errors="coerce"
    )
    valid = distances.notna()
    distances = distances[valid]
    labels = pressure_data.loc[valid, "statsbomb_under_pressure"].astype(bool)
    rows = []
    for threshold in threshold_values:
        predicted = distances.lt(float(threshold))
        rows.append(
            _calculate_binary_metrics(
                labels,
                predicted,
                threshold_m=float(threshold),
                scope=scope,
            )
        )
    return pd.DataFrame(rows)


def build_threshold_stability_analysis(
    pressure_data: pd.DataFrame,
    thresholds: Iterable[float] | None = None,
    config: ProjectConfig = DEFAULT_CONFIG,
) -> pd.DataFrame:
    """Evaluate the same threshold grid overall, by team, and by match half."""
    scopes: list[tuple[str, pd.DataFrame]] = [("overall", pressure_data)]
    for team, group in pressure_data.groupby("team", sort=True):
        scopes.append((f"team:{team}", group))
    for period, label in ((1, "first_half"), (2, "second_half")):
        group = pressure_data.loc[pressure_data["period"].eq(period)]
        if not group.empty:
            scopes.append((f"period:{label}", group))

    results = [
        calculate_threshold_sensitivity(
            group,
            thresholds=thresholds,
            scope=scope,
            config=config,
        )
        for scope, group in scopes
    ]
    return pd.concat(results, ignore_index=True)


def summarize_best_thresholds(stability_data: pd.DataFrame) -> pd.DataFrame:
    """Select best thresholds for F1, kappa, and balanced accuracy per scope."""
    required = {
        "scope",
        "threshold_m",
        "sample_size",
        "statsbomb_pressure_count",
        "precision",
        "recall",
        "specificity",
        "f1_score",
        "cohen_kappa",
        "balanced_accuracy",
    }
    missing = required.difference(stability_data.columns)
    if missing:
        raise ValueError(f"Threshold stability data is missing: {sorted(missing)}")

    rows = []
    criteria = (
        ("f1_score", "平衡精确率与召回率"),
        ("cohen_kappa", "扣除随机一致后的标签一致性"),
        ("balanced_accuracy", "平衡有压召回率与无压识别率"),
    )
    for scope, group in stability_data.groupby("scope", sort=False):
        for criterion, interpretation in criteria:
            ranked = group.sort_values(
                [criterion, "cohen_kappa", "f1_score", "threshold_m"],
                ascending=[False, False, False, True],
                kind="stable",
            )
            best = ranked.iloc[0]
            rows.append(
                {
                    "scope": scope,
                    "criterion": criterion,
                    "best_threshold_m": best["threshold_m"],
                    "criterion_score": best[criterion],
                    "precision": best["precision"],
                    "recall": best["recall"],
                    "specificity": best["specificity"],
                    "f1_score": best["f1_score"],
                    "cohen_kappa": best["cohen_kappa"],
                    "balanced_accuracy": best["balanced_accuracy"],
                    "sample_size": int(best["sample_size"]),
                    "statsbomb_pressure_count": int(
                        best["statsbomb_pressure_count"]
                    ),
                    "interpretation_zh": interpretation,
                }
            )
    return pd.DataFrame(rows)


def _calculate_binary_metrics(
    actual: pd.Series,
    predicted: pd.Series,
    threshold_m: float,
    scope: str,
) -> dict[str, float | int | str]:
    """Calculate confusion counts and performance metrics for one threshold."""
    actual = actual.astype(bool)
    predicted = predicted.astype(bool)
    true_positive = int((actual & predicted).sum())
    false_positive = int((~actual & predicted).sum())
    false_negative = int((actual & ~predicted).sum())
    true_negative = int((~actual & ~predicted).sum())
    sample_size = len(actual)

    accuracy = _safe_ratio(true_positive + true_negative, sample_size)
    precision = _safe_ratio(true_positive, true_positive + false_positive)
    recall = _safe_ratio(true_positive, true_positive + false_negative)
    specificity = _safe_ratio(true_negative, true_negative + false_positive)
    f1_score = _safe_ratio(2 * precision * recall, precision + recall)
    balanced_accuracy = (recall + specificity) / 2
    expected_agreement = (
        _safe_ratio(
            (true_positive + false_positive) * (true_positive + false_negative),
            sample_size * sample_size,
        )
        + _safe_ratio(
            (true_negative + false_negative) * (true_negative + false_positive),
            sample_size * sample_size,
        )
    )
    cohen_kappa = _safe_ratio(
        accuracy - expected_agreement,
        1 - expected_agreement,
    )
    return {
        "scope": scope,
        "threshold_m": round(threshold_m, 3),
        "sample_size": sample_size,
        "statsbomb_pressure_count": int(actual.sum()),
        "predicted_pressure_count": int(predicted.sum()),
        "true_positive": true_positive,
        "false_positive": false_positive,
        "false_negative": false_negative,
        "true_negative": true_negative,
        "accuracy": round(accuracy, 4),
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "specificity": round(specificity, 4),
        "balanced_accuracy": round(balanced_accuracy, 4),
        "f1_score": round(f1_score, 4),
        "cohen_kappa": round(cohen_kappa, 4),
        "youden_j": round(recall + specificity - 1, 4),
        "predicted_positive_rate": round(float(predicted.mean()), 4),
    }


def _safe_ratio(numerator: float, denominator: float) -> float:
    """Divide values and return zero when a confusion-matrix cell is empty."""
    return float(numerator / denominator) if denominator else 0.0
