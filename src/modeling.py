"""Regression modeling for shot creation after crosses."""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from .config import AnalysisConfig


MODEL_FEATURES = ["time_period", "team", "start_zone", "end_zone", "cross_type", "period", "location_x", "location_y"]


def fit_shot_creation_model(crosses: pd.DataFrame, config: AnalysisConfig) -> tuple[pd.DataFrame, str]:
    """Fit logistic regression explaining whether a cross creates a shot."""
    if crosses.empty:
        return _empty_coefficients(), "caution: no cross events available for regression."

    model_data = crosses.dropna(subset=["created_shot"]).copy()
    positives = int(model_data["created_shot"].sum())
    negatives = int(len(model_data) - positives)
    if len(model_data) < config.min_model_samples or positives < config.min_positive_model_samples or negatives < config.min_positive_model_samples:
        message = (
            "caution: sample size is too small for stable logistic regression "
            f"(n={len(model_data)}, positives={positives}, negatives={negatives})."
        )
        return _empty_coefficients(), message

    categorical_features = ["time_period", "team", "start_zone", "end_zone", "cross_type"]
    numeric_features = ["period", "location_x", "location_y"]
    transformer = ColumnTransformer(
        transformers=[
            (
                "categorical",
                Pipeline(
                    steps=[
                        ("imputer", SimpleImputer(strategy="constant", fill_value="unknown")),
                        ("onehot", OneHotEncoder(handle_unknown="ignore")),
                    ]
                ),
                categorical_features,
            ),
            (
                "numeric",
                Pipeline(
                    steps=[
                        ("imputer", SimpleImputer(strategy="median")),
                        ("scaler", StandardScaler()),
                    ]
                ),
                numeric_features,
            ),
        ]
    )
    pipeline = Pipeline(
        steps=[
            ("preprocess", transformer),
            ("model", LogisticRegression(max_iter=1000, class_weight="balanced")),
        ]
    )
    pipeline.fit(model_data[MODEL_FEATURES], model_data["created_shot"].astype(int))

    feature_names = pipeline.named_steps["preprocess"].get_feature_names_out()
    coefficients = pipeline.named_steps["model"].coef_[0]
    output = pd.DataFrame(
        {
            "feature": feature_names,
            "coefficient": coefficients,
            "odds_ratio": np.exp(coefficients),
            "interpretation": [
                _interpret_coefficient(feature, coefficient) for feature, coefficient in zip(feature_names, coefficients)
            ],
        }
    ).sort_values("coefficient", ascending=False)
    return output, "ok"


def _interpret_coefficient(feature: str, coefficient: float) -> str:
    """Create a plain-language interpretation of one model coefficient."""
    direction = "higher" if coefficient > 0 else "lower"
    return f"{feature} is associated with {direction} odds of creating a shot, holding other model inputs constant."


def _empty_coefficients() -> pd.DataFrame:
    """Return an empty coefficient dataframe with stable columns."""
    return pd.DataFrame(columns=["feature", "coefficient", "odds_ratio", "interpretation"])
