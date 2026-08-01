"""Objective, evidence-bounded evaluation for v1 and v2 control fields."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
import math
from typing import Any, Callable

import numpy as np
import pandas as pd

from ..domain import MatchInfo


ON_BALL_EVENT_TYPES = {
    "Ball Receipt*",
    "Ball Recovery",
    "Carry",
    "Clearance",
    "Dribble",
    "Goal Keeper",
    "Interception",
    "Pass",
    "Player Possession",
    "Shot",
}

INDEPENDENT_EVALUATION_MATCH_IDS = {"3869685", "3895158"}
BASELINE_DIAGNOSTIC_DATASET_IDS = {
    "metrica-sample-game-1",
    "skillcorner-match-1886347",
}


def select_evaluation_events(
    events: pd.DataFrame,
    key_moments: list[dict[str, Any]],
) -> pd.DataFrame:
    """Select deterministic Shot and Pass research-card anchors."""
    ids = {
        str(moment["event_id"])
        for moment in key_moments
        if moment.get("event_id")
        and moment.get("event_type") in {"Shot", "Pass"}
    }
    selected = events.loc[events["event_id"].astype(str).isin(ids)].copy()
    return selected.sort_values(
        ["period", "elapsed_seconds", "index", "event_id"], kind="stable"
    ).reset_index(drop=True)


def next_touch_observation(
    events: pd.DataFrame,
    anchor: pd.Series,
    *,
    tracking_mode: bool,
    window_seconds: float = 2.0,
) -> dict[str, Any] | None:
    """Resolve the next evidenced team and location without identity guessing."""
    if str(anchor.get("event_type")) == "Pass" and _completed_pass(anchor):
        recipient = _text(anchor.get("pass_recipient"))
        recipient_id = _identifier(anchor.get("pass_recipient_id"))
        point = _event_end_point(anchor, tracking_mode)
        if (recipient or recipient_id) and point is not None:
            return {
                "player": recipient,
                "player_id": recipient_id,
                "team": _text(anchor.get("team")),
                "x": point[0],
                "y": point[1],
                "elapsed_seconds": float(anchor.get("elapsed_seconds") or 0),
                "evidence": "completed_pass_recipient",
                "touch_player_observed": (
                    _nullable_bool(anchor.get("provider_recipient_observed"))
                    if tracking_mode
                    else True
                ),
            }

    anchor_time = _number(anchor.get("elapsed_seconds"))
    anchor_index = _number(anchor.get("index"))
    if anchor_time is None or anchor_index is None:
        return None
    candidates = events.loc[
        events["period"].eq(anchor.get("period"))
        & events["elapsed_seconds"].gt(anchor_time)
        & events["elapsed_seconds"].le(anchor_time + window_seconds)
        & events["index"].gt(anchor_index)
        & events["event_type"].isin(ON_BALL_EVENT_TYPES)
        & events["team"].notna()
        & (events["player"].notna() | events["player_id"].notna())
    ].sort_values(["elapsed_seconds", "index", "event_id"], kind="stable")
    for _, candidate in candidates.iterrows():
        point = _event_start_point(candidate, tracking_mode)
        if point is None:
            continue
        return {
            "player": _text(candidate.get("player")),
            "player_id": _identifier(candidate.get("player_id")),
            "team": _text(candidate.get("team")),
            "x": point[0],
            "y": point[1],
            "elapsed_seconds": float(candidate.get("elapsed_seconds")),
            "evidence": "next_on_ball_event_within_2s",
            "touch_player_observed": (
                _nullable_bool(candidate.get("provider_player_observed"))
                if tracking_mode
                else True
            ),
        }
    return None


def evaluate_control_at_point(
    home_field: Any,
    away_field: Any,
    x_values: Any,
    y_values: Any,
    *,
    x: float,
    y: float,
    touch_team: str,
    match: MatchInfo,
) -> dict[str, Any]:
    """Judge whether the actual touch team has greater control at one cell."""
    home = np.asarray(home_field, dtype=float)
    away = np.asarray(away_field, dtype=float)
    xs = np.asarray(x_values, dtype=float)
    ys = np.asarray(y_values, dtype=float)
    x_index = int(np.argmin(np.abs(xs - float(x))))
    y_index = int(np.argmin(np.abs(ys - float(y))))
    home_value = float(home[y_index, x_index])
    away_value = float(away[y_index, x_index])
    predicted_team = (
        match.home_team
        if home_value > away_value
        else match.away_team
        if away_value > home_value
        else None
    )
    return {
        "correct": predicted_team == touch_team,
        "predicted_team": predicted_team,
        "actual_team": touch_team,
        "home_control": home_value,
        "away_control": away_value,
        "grid_x_index": x_index,
        "grid_y_index": y_index,
    }


def evaluate_revision(
    *,
    analysis_id: str,
    revision: int,
    source: str,
    provider: str | None,
    match: MatchInfo,
    events: pd.DataFrame,
    key_moments: list[dict[str, Any]],
    tracking_mode: bool,
    payload_builder: Callable[[str, str], dict[str, Any]],
    dataset_id: str | None = None,
    analysis_updated_at: str | None = None,
) -> dict[str, Any]:
    """Evaluate all eligible key moments in one immutable revision."""
    anchors = select_evaluation_events(events, key_moments)
    rows: list[dict[str, Any]] = []
    excluded = Counter()
    evaluation_split = classify_evaluation_split(
        match.match_id,
        dataset_id,
    )
    for _, anchor in anchors.iterrows():
        touch = next_touch_observation(
            events, anchor, tracking_mode=tracking_mode
        )
        if touch is None:
            excluded["no_evidenced_next_touch_within_2s"] += 1
            continue
        x_value, y_value = _model_point(
            touch, match, tracking_mode=tracking_mode
        )
        event_id = str(anchor["event_id"])
        for model_version in ("v1", "v2"):
            try:
                payload = payload_builder(event_id, model_version)
            except (KeyError, ValueError, FileNotFoundError):
                excluded[f"{model_version}_frame_unavailable"] += 1
                continue
            if not payload.get("available"):
                excluded[f"{model_version}_frame_unavailable"] += 1
                continue
            decision = evaluate_control_at_point(
                payload["home_field"],
                payload["away_field"],
                payload["x"],
                payload["y"],
                x=x_value,
                y=y_value,
                touch_team=str(touch["team"]),
                match=match,
            )
            rows.append(
                {
                    "analysis_id": analysis_id,
                    "analysis_updated_at": analysis_updated_at,
                    "revision": int(revision),
                    "match_id": match.match_id,
                    "match_key": evaluation_match_key(
                        match.match_id,
                        dataset_id,
                        source,
                    ),
                    "dataset_id": dataset_id,
                    "evaluation_split": evaluation_split,
                    "event_id": event_id,
                    "event_type": str(anchor.get("event_type")),
                    "model_version": model_version,
                    "correct": bool(decision["correct"]),
                    "predicted_team": decision["predicted_team"],
                    "actual_team": decision["actual_team"],
                    "actual_player": touch.get("player"),
                    "actual_player_id": touch.get("player_id"),
                    "touch_x": round(x_value, 4),
                    "touch_y": round(y_value, 4),
                    "touch_evidence": touch["evidence"],
                    "touch_player_observed": touch.get(
                        "touch_player_observed"
                    ),
                    "home_control": round(decision["home_control"], 6),
                    "away_control": round(decision["away_control"], 6),
                    "calibration_source": payload.get("calibration_source"),
                }
            )
    return {
        "analysis_id": analysis_id,
        "revision": int(revision),
        "source": source,
        "provider": provider,
        "dataset_id": dataset_id,
        "evaluation_split": evaluation_split,
        "match": match.to_dict(),
        "selected_key_moment_count": int(len(anchors)),
        "eligible_moment_count": len({row["event_id"] for row in rows}),
        "excluded": dict(sorted(excluded.items())),
        "models": summarize_models(rows),
        "rows": rows,
    }


def build_evaluation_result(
    analyses: list[dict[str, Any]],
) -> dict[str, Any]:
    """Build aggregate v1/v2 comparison and explicit evidence limitations."""
    rows = [row for analysis in analyses for row in analysis.get("rows", [])]
    deduplicated_rows, duplicate_rows_excluded = deduplicate_evaluation_rows(
        rows
    )
    providers = sorted(
        {str(item["provider"]) for item in analyses if item.get("provider")}
    )
    models = summarize_models(deduplicated_rows)
    event_keys = {
        (str(row.get("match_key")), str(row.get("event_id")))
        for row in deduplicated_rows
    }
    match_keys = {
        str(row.get("match_key")) for row in deduplicated_rows
    }
    split_summaries = {
        split: summarize_evaluation_rows(
            [
                row
                for row in deduplicated_rows
                if row.get("evaluation_split") == split
            ]
        )
        for split in (
            "tuning",
            "independent_evaluation",
            "diagnostic",
        )
    }
    observation_tiers = summarize_touch_observation_tiers(
        deduplicated_rows
    )
    observed_only = observation_tiers["observed"]
    return {
        "schema_version": 2,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "status": "completed" if rows else "insufficient_data",
        "summary": {
            "analysis_revision_count": len(analyses),
            "providers": providers,
            "raw_event_evaluation_count": _event_observation_count(rows),
            "unique_event_count": len(event_keys),
            "unique_match_count": len(match_keys),
            "duplicate_rows_excluded": duplicate_rows_excluded,
            "models": models,
            "comparison": _comparison(models),
            "sets": split_summaries,
            "touch_player_observation": observation_tiers,
            "overall_excluding_extrapolated_touch": observed_only,
        },
        "analyses": analyses,
        "limitations": [
            "Hit rate compares team control at an evidenced next-touch point; it does not prove scientific model validity.",
            "Completed-pass recipient and endpoint are used when they are the strongest direct next-touch evidence.",
            "Other anchors require a located on-ball event executor within two seconds.",
            "StatsBomb 360 is event-time freeze-frame evidence, not continuous tracking.",
            "Tracking broadcast extrapolation and provider identity uncertainty remain in the source evidence.",
            "Observed, provider-extrapolated, and unknown next-touch evidence are reported separately; this stratification is descriptive and does not establish model validity.",
            "Repeated local revisions are reported separately and may represent the same underlying match clip.",
            "Aggregate hit rates deduplicate by match and event, retaining the latest analysis update deterministically; per-analysis details remain unchanged.",
            "Only newly registered datasets are eligible for parameter tuning; the two named original StatsBomb matches remain the independent evaluation set.",
        ],
    }


def classify_evaluation_split(
    match_id: Any,
    dataset_id: str | None,
) -> str:
    """Separate new tuning data from fixed independent and legacy diagnostics."""
    if match_id is not None and str(match_id) in INDEPENDENT_EVALUATION_MATCH_IDS:
        return "independent_evaluation"
    if dataset_id in BASELINE_DIAGNOSTIC_DATASET_IDS or not dataset_id:
        return "diagnostic"
    return "tuning"


def evaluation_match_key(
    match_id: Any,
    dataset_id: str | None,
    source: str,
) -> str:
    """Return a match identity without merging unrelated anonymous samples."""
    if match_id is not None and str(match_id).strip():
        return str(match_id)
    if dataset_id:
        return f"dataset:{dataset_id}"
    return f"source:{source}"


def deduplicate_evaluation_rows(
    rows: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], int]:
    """Keep one latest deterministic row per match, event, and model."""
    selected: dict[tuple[str, str, str], dict[str, Any]] = {}
    for row in rows:
        key = (
            str(row.get("match_key") or row.get("match_id") or row.get("analysis_id")),
            str(row.get("event_id")),
            str(row.get("model_version")),
        )
        incumbent = selected.get(key)
        if incumbent is None or _revision_rank(row) > _revision_rank(incumbent):
            selected[key] = row
    output = sorted(
        selected.values(),
        key=lambda row: (
            str(row.get("match_key")),
            str(row.get("event_id")),
            str(row.get("model_version")),
        ),
    )
    return output, _event_observation_count(rows) - _event_observation_count(output)


def summarize_evaluation_rows(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Summarize one declared evaluation partition."""
    models = summarize_models(rows)
    events = {
        (str(row.get("match_key")), str(row.get("event_id"))) for row in rows
    }
    matches = {str(row.get("match_key")) for row in rows}
    return {
        "unique_event_count": len(events),
        "unique_match_count": len(matches),
        "models": models,
        "comparison": _comparison(models),
    }


def summarize_touch_observation_tiers(
    rows: list[dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    """Summarize observed, extrapolated, and unresolved touch evidence."""
    tiers: dict[str, list[dict[str, Any]]] = {
        "observed": [],
        "extrapolated": [],
        "unknown": [],
    }
    for row in rows:
        observed = _nullable_bool(row.get("touch_player_observed"))
        key = (
            "observed"
            if observed is True
            else "extrapolated"
            if observed is False
            else "unknown"
        )
        tiers[key].append(row)
    return {
        key: summarize_evaluation_rows(selected)
        for key, selected in tiers.items()
    }
def summarize_models(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Return hit rates and Wilson intervals for v1 and v2."""
    output: dict[str, Any] = {}
    for version in ("v1", "v2"):
        selected = [row for row in rows if row.get("model_version") == version]
        hits = sum(bool(row.get("correct")) for row in selected)
        count = len(selected)
        low, high = wilson_interval(hits, count)
        output[version] = {
            "hits": hits,
            "sample_count": count,
            "hit_rate": hits / count if count else None,
            "wilson_95": {"low": low, "high": high},
        }
    return output


def wilson_interval(
    hits: int,
    sample_count: int,
    z: float = 1.959963984540054,
) -> tuple[float | None, float | None]:
    """Calculate a 95% Wilson score interval for one binomial rate."""
    if sample_count <= 0:
        return None, None
    n = float(sample_count)
    p = float(hits) / n
    denominator = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denominator
    margin = (
        z
        * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
        / denominator
    )
    return max(0.0, centre - margin), min(1.0, centre + margin)


def _comparison(models: dict[str, Any]) -> dict[str, Any]:
    """Return a nullable v2-minus-v1 descriptive difference."""
    v1 = models["v1"]["hit_rate"]
    v2 = models["v2"]["hit_rate"]
    return {
        "v2_minus_v1": (v2 - v1) if v1 is not None and v2 is not None else None,
        "interpretation": (
            "descriptive_model_comparison_only"
            if v1 is not None and v2 is not None
            else "insufficient_eligible_samples"
        ),
    }


def _revision_rank(row: dict[str, Any]) -> tuple[str, int, str]:
    """Rank duplicate evidence by analysis update time and local revision."""
    return (
        str(row.get("analysis_updated_at") or ""),
        int(row.get("revision") or 0),
        str(row.get("analysis_id") or ""),
    )


def _event_observation_count(rows: list[dict[str, Any]]) -> int:
    """Count event observations once rather than once per model version."""
    return len(
        {
            (
                str(row.get("analysis_id")),
                int(row.get("revision") or 0),
                str(row.get("event_id")),
            )
            for row in rows
        }
    )


def _model_point(
    touch: dict[str, Any],
    match: MatchInfo,
    *,
    tracking_mode: bool,
) -> tuple[float, float]:
    """Orient provider coordinates into the model's home-team reference."""
    x_value, y_value = float(touch["x"]), float(touch["y"])
    if not tracking_mode and str(touch["team"]) == match.away_team:
        return 120.0 - x_value, 80.0 - y_value
    return x_value, y_value


def _event_start_point(
    event: pd.Series,
    tracking_mode: bool,
) -> tuple[float, float] | None:
    """Read a global tracking point or a normalized event point."""
    x_key = "tracking_location_x" if tracking_mode else "location_x"
    y_key = "tracking_location_y" if tracking_mode else "location_y"
    return _point(event.get(x_key), event.get(y_key))


def _event_end_point(
    event: pd.Series,
    tracking_mode: bool,
) -> tuple[float, float] | None:
    """Read a global tracking endpoint or a normalized event endpoint."""
    x_key = "tracking_end_location_x" if tracking_mode else "end_location_x"
    y_key = "tracking_end_location_y" if tracking_mode else "end_location_y"
    return _point(event.get(x_key), event.get(y_key))


def _point(x: Any, y: Any) -> tuple[float, float] | None:
    """Return a finite coordinate pair."""
    try:
        values = float(x), float(y)
    except (TypeError, ValueError):
        return None
    return values if all(np.isfinite(value) for value in values) else None


def _completed_pass(event: pd.Series) -> bool:
    """Apply the project's common empty-outcome completion convention."""
    value = event.get("pass_outcome")
    return value is None or pd.isna(value) or str(value).strip().lower() in {
        "", "nan", "none", "null"
    }


def _number(value: Any) -> float | None:
    """Return one finite float."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if np.isfinite(number) else None


def _identifier(value: Any) -> str | None:
    """Normalize nullable numeric or string provider IDs."""
    if value is None or pd.isna(value):
        return None
    try:
        number = float(value)
        if number.is_integer():
            return str(int(number))
    except (TypeError, ValueError):
        pass
    text = str(value).strip()
    return text or None


def _text(value: Any) -> str | None:
    """Return non-empty text without serializing pandas missing values."""
    if value is None or pd.isna(value):
        return None
    text = str(value).strip()
    return text or None


def _nullable_bool(value: Any) -> bool | None:
    """Normalize nullable booleans from pandas, JSON, or CSV values."""
    if value is None or pd.isna(value):
        return None
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    text = str(value).strip().lower()
    if text in {"1", "true", "yes"}:
        return True
    if text in {"0", "false", "no"}:
        return False
    return None
