"""Interpretable event-only expected-threat estimation and validation."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable

import numpy as np
import pandas as pd

from .action_chain import build_action_table, zone_center
from .config import EventValueConfig


MODEL_SCHEMA_VERSION = 1


def fit_xt_model(
    actions: pd.DataFrame,
    config: EventValueConfig | None = None,
) -> dict[str, Any]:
    """Fit a smoothed event-only xT grid from Pass, Carry, and Shot actions.

    A zone's value is the probability of scoring through either an immediate
    shot or a successful move followed by future valuable actions. Failed
    moves are terminal and therefore contribute zero continuation value.
    """
    config = config or EventValueConfig()
    config.validate()
    if actions.empty:
        raise ValueError("Cannot fit event xT from an empty action table.")
    n_zones = config.grid_x * config.grid_y
    frame = actions.loc[actions["start_zone"].notna()].copy()
    if frame.empty:
        raise ValueError("No actions have valid start zones.")
    frame["start_zone"] = frame["start_zone"].astype(int)

    shots = frame["action_type"].eq("Shot")
    successful_moves = frame["action_type"].isin(["Pass", "Carry"]) & frame[
        "result"
    ].eq("success") & frame["end_zone"].notna()
    failed_moves = frame["action_type"].isin(["Pass", "Carry"]) & ~successful_moves

    shot_counts = _zone_counts(frame.loc[shots, "start_zone"], n_zones)
    success_counts = _zone_counts(
        frame.loc[successful_moves, "start_zone"], n_zones
    )
    failure_counts = _zone_counts(frame.loc[failed_moves, "start_zone"], n_zones)
    action_counts = shot_counts + success_counts + failure_counts

    global_categories = np.array(
        [shots.sum(), successful_moves.sum(), failed_moves.sum()], dtype=float
    )
    global_categories = (global_categories + 1.0) / (global_categories.sum() + 3.0)
    category_denominator = action_counts + config.action_prior_strength
    p_shot = (
        shot_counts + config.action_prior_strength * global_categories[0]
    ) / category_denominator
    p_move = (
        success_counts + config.action_prior_strength * global_categories[1]
    ) / category_denominator

    shot_rows = frame.loc[shots]
    goals = shot_rows["result"].eq("goal").astype(float)
    global_goal_rate = float((goals.sum() + 1.0) / (len(goals) + 2.0))
    goal_counts = _weighted_zone_counts(
        shot_rows["start_zone"], goals, n_zones
    )
    goal_probability = (
        goal_counts + config.goal_prior_strength * global_goal_rate
    ) / (shot_counts + config.goal_prior_strength)

    transitions = np.zeros((n_zones, n_zones), dtype=float)
    move_rows = frame.loc[successful_moves, ["start_zone", "end_zone"]].copy()
    move_rows["end_zone"] = move_rows["end_zone"].astype(int)
    for start, end in move_rows.itertuples(index=False):
        transitions[int(start), int(end)] += 1.0
    global_destinations = transitions.sum(axis=0) + 1.0
    global_destinations /= global_destinations.sum()
    for zone in range(n_zones):
        denominator = transitions[zone].sum() + config.transition_prior_strength
        transitions[zone] = (
            transitions[zone]
            + config.transition_prior_strength * global_destinations
        ) / denominator

    xt = np.zeros(n_zones, dtype=float)
    convergence_delta = float("inf")
    iterations = 0
    for iterations in range(1, config.max_iterations + 1):
        updated = p_shot * goal_probability + p_move * transitions.dot(xt)
        convergence_delta = float(np.max(np.abs(updated - xt)))
        xt = updated
        if convergence_delta < config.convergence_tolerance:
            break

    return {
        "schema_version": MODEL_SCHEMA_VERSION,
        "model_name": "event_xt",
        "model_version": "v1",
        "grid_x": config.grid_x,
        "grid_y": config.grid_y,
        "xt": xt.tolist(),
        "shot_probability": p_shot.tolist(),
        "successful_move_probability": p_move.tolist(),
        "goal_probability": goal_probability.tolist(),
        "training_action_count": int(len(frame)),
        "training_match_count": int(frame["match_id"].nunique(dropna=True)),
        "global_goal_rate": global_goal_rate,
        "iterations": iterations,
        "converged": convergence_delta < config.convergence_tolerance,
        "convergence_delta": convergence_delta,
        "parameters": config.to_dict(),
        "provenance": {
            "data_level": "event_data_only",
            "uses_tracking": False,
            "uses_360": False,
            "uses_future_information_at_scoring_time": False,
            "formula": "xT = P(shot)*P(goal|shot) + P(successful move)*T*xT",
        },
    }


def score_actions(
    actions: pd.DataFrame,
    model: dict[str, Any],
) -> pd.DataFrame:
    """Attach start value, continuation value, and xT added to each action."""
    if actions.empty:
        return actions.assign(
            start_xt=pd.Series(dtype=float),
            end_xt=pd.Series(dtype=float),
            xt_added=pd.Series(dtype=float),
            value_source=pd.Series(dtype=str),
        )
    xt = np.asarray(model["xt"], dtype=float)
    goal_probability = np.asarray(model["goal_probability"], dtype=float)
    scored = actions.copy()
    start_zones = scored["start_zone"].astype(int).to_numpy()
    scored["start_xt"] = xt[start_zones]
    end_values: list[float] = []
    added_values: list[float] = []
    sources: list[str] = []
    for row in scored.itertuples(index=False):
        start_value = float(xt[int(row.start_zone)])
        if row.action_type in {"Pass", "Carry"} and row.result == "success":
            end_value = float(xt[int(row.end_zone)])
            source = "zone_transition"
        elif row.action_type == "Shot":
            provider_xg = _finite_or_none(row.shot_xg)
            end_value = (
                provider_xg
                if provider_xg is not None
                else float(goal_probability[int(row.start_zone)])
            )
            source = "provider_xg" if provider_xg is not None else "zone_goal_probability"
        else:
            end_value = 0.0
            source = "failed_move_terminal"
        end_values.append(end_value)
        added_values.append(end_value - start_value)
        sources.append(source)
    scored["end_xt"] = end_values
    scored["xt_added"] = added_values
    scored["value_source"] = sources
    return scored


def validate_leave_one_match_out(
    actions: pd.DataFrame,
    config: EventValueConfig | None = None,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Evaluate possession-level shot prediction with whole-match holdouts.

    Shot actions are excluded from predictors so the validation never uses the
    outcome event itself to predict whether a possession reaches a shot.
    """
    config = config or EventValueConfig()
    config.validate()
    match_ids = sorted(actions["match_id"].dropna().unique().tolist())
    if len(match_ids) < 2:
        raise ValueError("Whole-match validation requires at least two matches.")
    rows: list[dict[str, Any]] = []
    for held_out in match_ids:
        train = actions.loc[actions["match_id"].ne(held_out)]
        test = actions.loc[actions["match_id"].eq(held_out)]
        model = fit_xt_model(train, config)
        possession_predictions = _possession_predictions(score_actions(test, model))
        row = {
            "held_out_match_id": held_out,
            "training_match_count": int(train["match_id"].nunique()),
            "test_action_count": int(len(test)),
            "test_possession_count": int(len(possession_predictions)),
        }
        row.update(_binary_metrics(possession_predictions, "ends_in_shot"))
        goal_metrics = _binary_metrics(possession_predictions, "ends_in_goal")
        row.update({f"goal_{key}": value for key, value in goal_metrics.items()})
        rows.append(row)
    folds = pd.DataFrame(rows)
    valid_auc = pd.to_numeric(folds["roc_auc"], errors="coerce").dropna()
    valid_lift = pd.to_numeric(folds["top_quartile_lift"], errors="coerce").dropna()
    mean_auc = float(valid_auc.mean()) if not valid_auc.empty else None
    mean_lift = float(valid_lift.mean()) if not valid_lift.empty else None
    gate_pass = bool(
        len(valid_auc) >= 3
        and mean_auc is not None
        and mean_auc >= config.validation_auc_gate
        and mean_lift is not None
        and mean_lift >= config.validation_top_quartile_lift_gate
    )
    summary = {
        "validation_design": "leave_one_complete_match_out",
        "prediction_unit": "possession_with_at_least_one_pass_or_carry",
        "predictor": "maximum post_action_xT_before_any_shot",
        "fold_count": int(len(folds)),
        "valid_auc_fold_count": int(len(valid_auc)),
        "mean_roc_auc": mean_auc,
        "mean_top_quartile_lift": mean_lift,
        "auc_gate": config.validation_auc_gate,
        "top_quartile_lift_gate": config.validation_top_quartile_lift_gate,
        "gate_pass": gate_pass,
        "status": "validation_passed" if gate_pass else "validation_not_passed",
        "limitations": [
            "This is competition-specific event-model validation, not a universal football value scale.",
            "Possession observations within a match are correlated; complete matches, not actions, define holdouts.",
            "The test asks whether xT ranks shot-ending possessions, not whether xT proves causal decision quality.",
        ],
    }
    return folds, summary


def analyze_event_value(
    events: pd.DataFrame,
    artifact: dict[str, Any] | str | Path,
    match_id: int | str | None = None,
) -> tuple[dict[str, Any], pd.DataFrame]:
    """Score one match with its held-out model when available."""
    artifact_data = load_event_value_artifact(artifact)
    config = EventValueConfig(**artifact_data.get("config", {}))
    actions = build_action_table(events, config)
    if actions.empty:
        return ({
            "available": False,
            "reason": "No spatial Pass, Carry, or Shot actions are available.",
            "limitations": ["Current event fields do not support event xT."],
        }, actions)
    model_key = str(match_id if match_id is not None else actions.iloc[0]["match_id"])
    held_out_models = artifact_data.get("held_out_models", {})
    if model_key in held_out_models:
        model = held_out_models[model_key]
        evaluation_mode = "held_out_model"
    else:
        model = artifact_data["global_model"]
        evaluation_mode = "global_model_external_application"
    scored = score_actions(actions, model)
    team_summary = _group_summary(scored, "team")
    player_summary = _group_summary(scored.loc[scored["player"].notna()], "player")
    top = scored.sort_values(["xt_added", "index"], ascending=[False, True], kind="stable").head(20)
    validation = artifact_data.get("validation", {})
    result = {
        "available": True,
        "model_name": "event_xt",
        "model_version": model.get("model_version", "v1"),
        "evaluation_mode": evaluation_mode,
        "provider_scope": artifact_data.get("provider_scope", "StatsBomb"),
        "training_competition": artifact_data.get("training_competition"),
        "training_season": artifact_data.get("training_season"),
        "training_match_count": artifact_data.get("training_match_count"),
        "action_count": int(len(scored)),
        "possession_count": int(scored["possession_id"].nunique(dropna=True)),
        "validation": validation,
        "parameters": model.get("parameters", config.to_dict()),
        "team_summary": team_summary,
        "player_summary": player_summary[:20],
        "top_actions": [_action_record(row) for _, row in top.iterrows()],
        "grid": _grid_records(model, config),
        "limitations": list(dict.fromkeys([
            "xT is learned from event coordinates and outcomes; it does not observe off-ball movement or defensive pressure.",
            "A high action value is a model estimate, not proof that the action was the best available decision.",
            "Provider xG is used for shot reward when present; otherwise the learned zone goal rate is used.",
            *validation.get("limitations", []),
        ])),
    }
    return result, scored


def load_event_value_artifact(
    artifact: dict[str, Any] | str | Path,
) -> dict[str, Any]:
    """Load and minimally validate a persisted event-value artifact."""
    data = artifact if isinstance(artifact, dict) else json.loads(Path(artifact).read_text(encoding="utf-8"))
    if data.get("schema_version") != MODEL_SCHEMA_VERSION:
        raise ValueError("Unsupported event-value artifact schema.")
    if "global_model" not in data:
        raise ValueError("Event-value artifact does not contain a global model.")
    return data


def write_event_value_artifact(data: dict[str, Any], path: str | Path) -> Path:
    """Persist one deterministic UTF-8 event-value model artifact."""
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    return destination


def _possession_predictions(scored: pd.DataFrame) -> pd.DataFrame:
    """Collapse pre-shot move values to one leakage-safe possession record."""
    moves = scored.loc[scored["action_type"].isin(["Pass", "Carry"])].copy()
    if moves.empty:
        return pd.DataFrame(columns=["prediction", "ends_in_shot", "ends_in_goal"])
    keys = ["match_id", "period", "possession_id", "team"]
    records = []
    for _, group in moves.groupby(keys, dropna=False, sort=False):
        if group["possession_ends_in_shot"].any() and "seconds_to_shot" in group:
            group = group.loc[
                pd.to_numeric(group["seconds_to_shot"], errors="coerce").ge(0)
            ]
        if group.empty:
            continue
        records.append({
            "prediction": float(group["end_xt"].max()),
            "ends_in_shot": int(group["possession_ends_in_shot"].any()),
            "ends_in_goal": int(group["possession_ends_in_goal"].any()),
        })
    return pd.DataFrame(records)


def _binary_metrics(frame: pd.DataFrame, target: str) -> dict[str, Any]:
    """Return discrimination, calibration, and top-quartile lift metrics."""
    if frame.empty or frame[target].nunique() < 2:
        return {
            "roc_auc": None,
            "brier_score": None,
            "top_quartile_lift": None,
            "positive_rate": float(frame[target].mean()) if not frame.empty else None,
        }
    y_true = frame[target].astype(int).to_numpy()
    prediction = frame["prediction"].clip(0.0, 1.0).to_numpy()
    cutoff = float(np.quantile(prediction, 0.75))
    top = y_true[prediction >= cutoff]
    base_rate = float(y_true.mean())
    lift = float(top.mean() / base_rate) if len(top) and base_rate > 0 else None
    return {
        "roc_auc": _roc_auc(y_true, prediction),
        "brier_score": float(np.mean(np.square(prediction - y_true))),
        "top_quartile_lift": lift,
        "positive_rate": base_rate,
    }


def _group_summary(scored: pd.DataFrame, group_column: str) -> list[dict[str, Any]]:
    """Summarize action value contributions for teams or players."""
    rows = []
    for name, group in scored.groupby(group_column, dropna=False, sort=False):
        rows.append({
            group_column: name,
            "actions": int(len(group)),
            "total_xt_added": float(group["xt_added"].sum()),
            "positive_xt_added": float(group["xt_added"].clip(lower=0).sum()),
            "pass_xt_added": float(group.loc[group["action_type"].eq("Pass"), "xt_added"].sum()),
            "carry_xt_added": float(group.loc[group["action_type"].eq("Carry"), "xt_added"].sum()),
            "shot_xt_added": float(group.loc[group["action_type"].eq("Shot"), "xt_added"].sum()),
        })
    return sorted(rows, key=lambda row: (-row["total_xt_added"], str(row[group_column])))


def _action_record(row: pd.Series) -> dict[str, Any]:
    """Return a compact JSON-safe top-action record."""
    return {
        "event_id": row.get("event_id"),
        "timestamp": row.get("timestamp"),
        "elapsed_seconds": _finite_or_none(row.get("elapsed_seconds")),
        "team": row.get("team"),
        "player": row.get("player"),
        "action_type": row.get("action_type"),
        "result": row.get("result"),
        "start_x": _finite_or_none(row.get("start_x")),
        "start_y": _finite_or_none(row.get("start_y")),
        "end_x": _finite_or_none(row.get("end_x")),
        "end_y": _finite_or_none(row.get("end_y")),
        "start_xt": _finite_or_none(row.get("start_xt")),
        "end_xt": _finite_or_none(row.get("end_xt")),
        "xt_added": _finite_or_none(row.get("xt_added")),
        "value_source": row.get("value_source"),
        "possession_id": _json_scalar(row.get("possession_id")),
    }


def _grid_records(model: dict[str, Any], config: EventValueConfig) -> list[dict[str, Any]]:
    """Return xT zones with display coordinates for API and browser use."""
    records = []
    for zone, value in enumerate(model["xt"]):
        x, y = zone_center(zone, config)
        records.append({"zone": zone, "x": x, "y": y, "xt": float(value)})
    return records


def _zone_counts(values: Iterable[Any], size: int) -> np.ndarray:
    """Count integer zone occurrences into a fixed-length vector."""
    parsed = np.asarray(list(values), dtype=int)
    return np.bincount(parsed, minlength=size).astype(float)[:size]


def _weighted_zone_counts(
    zones: Iterable[Any], values: Iterable[Any], size: int
) -> np.ndarray:
    """Sum numeric values by integer zone."""
    zone_array = np.asarray(list(zones), dtype=int)
    value_array = np.asarray(list(values), dtype=float)
    return np.bincount(zone_array, weights=value_array, minlength=size).astype(float)[:size]


def _finite_or_none(value: Any) -> float | None:
    """Return a finite Python float or None."""
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    return parsed if np.isfinite(parsed) else None


def _roc_auc(y_true: np.ndarray, scores: np.ndarray) -> float:
    """Compute binary ROC-AUC from average ranks, including score ties."""
    labels = np.asarray(y_true, dtype=int)
    positives = int(labels.sum())
    negatives = int(len(labels) - positives)
    if positives == 0 or negatives == 0:
        raise ValueError("ROC-AUC requires both positive and negative labels.")
    ranks = pd.Series(np.asarray(scores, dtype=float)).rank(
        method="average"
    ).to_numpy()
    positive_rank_sum = float(ranks[labels == 1].sum())
    return (
        positive_rank_sum - positives * (positives + 1) / 2.0
    ) / (positives * negatives)


def _json_scalar(value: Any) -> Any:
    """Convert numpy scalars and missing values to JSON-compatible values."""
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return None
    return value.item() if isinstance(value, np.generic) else value
