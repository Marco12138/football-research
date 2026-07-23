"""Interpretable geometric pressure metrics for StatsBomb 360 pass events."""

from __future__ import annotations

import math
from typing import Any, Mapping, Sequence

import pandas as pd

from .config import DEFAULT_CONFIG, ProjectConfig
from .data_loader import get_event_freeze_frame


def calculate_nearest_defender_metrics(
    event: Mapping[str, Any],
    freeze_frame: Mapping[str, Any],
    config: ProjectConfig = DEFAULT_CONFIG,
) -> dict[str, Any]:
    """Calculate the passer-to-nearest-opponent distance at the event moment.

    StatsBomb coordinates are retained as raw pitch units. A second distance is
    estimated in metres by scaling the x and y axes from 120 x 80 to 105 x 68.
    The pressure band is a transparent project heuristic, not a StatsBomb label.
    """
    players = freeze_frame.get("freeze_frame") or []
    actors = [player for player in players if player.get("actor")]
    opponents = [
        player
        for player in players
        if not player.get("teammate") and _has_xy(player.get("location"))
    ]
    if len(actors) != 1 or not _has_xy(actors[0].get("location")):
        raise ValueError("A 360 pressure calculation requires exactly one located actor.")
    if not opponents:
        raise ValueError("A 360 pressure calculation requires at least one visible opponent.")

    passer_x, passer_y = actors[0]["location"][:2]
    candidates = []
    for opponent in opponents:
        opponent_x, opponent_y = opponent["location"][:2]
        delta_x = opponent_x - passer_x
        delta_y = opponent_y - passer_y
        distance_units = math.hypot(delta_x, delta_y)
        distance_m = math.hypot(
            delta_x * config.physical_pitch_length_m / config.pitch_length,
            delta_y * config.physical_pitch_width_m / config.pitch_width,
        )
        candidates.append((distance_m, distance_units, opponent_x, opponent_y))

    distance_m, distance_units, defender_x, defender_y = min(
        candidates, key=lambda candidate: candidate[0]
    )
    pressure_band, pressure_label_zh = _pressure_band(distance_m, config)
    return {
        "passer_x": float(passer_x),
        "passer_y": float(passer_y),
        "nearest_defender_x": float(defender_x),
        "nearest_defender_y": float(defender_y),
        "nearest_defender_distance_units": round(float(distance_units), 3),
        "nearest_defender_distance_m": round(float(distance_m), 3),
        "distance_pressure_band": pressure_band,
        "distance_pressure_label_zh": pressure_label_zh,
        "statsbomb_under_pressure": bool(event.get("under_pressure", False)),
    }


def build_pass_pressure_comparison(
    events: Sequence[Mapping[str, Any]],
    three_sixty: Mapping[str, Mapping[str, Any]],
    event_ids: Sequence[str],
    config: ProjectConfig = DEFAULT_CONFIG,
) -> pd.DataFrame:
    """Build a reproducible comparison table for selected completed passes."""
    rows = []
    for order, event_id in enumerate(event_ids, start=1):
        event, frame = get_event_freeze_frame(events, three_sixty, event_id)
        pass_data = event.get("pass") or {}
        if _nested_name(event, "type") != "Pass":
            raise ValueError(f"Comparison event is not a pass: {event_id}")
        if pass_data.get("outcome"):
            raise ValueError(f"Comparison pass is not complete: {event_id}")
        if _nested_name(event, "team") != config.team_for_plots:
            raise ValueError(f"Comparison pass is not by {config.team_for_plots}: {event_id}")

        metrics = calculate_nearest_defender_metrics(event, frame, config=config)
        start = event.get("location") or [None, None]
        end = pass_data.get("end_location") or [None, None]
        players = frame.get("freeze_frame") or []
        teammate_count = sum(bool(player.get("teammate")) for player in players)
        row = {
            "comparison_order": order,
            "event_id": event_id,
            "minute": event.get("minute"),
            "second": event.get("second"),
            "timestamp": event.get("timestamp"),
            "passer": _nested_name(event, "player"),
            "recipient": _nested_name(pass_data, "recipient"),
            "start_x": _xy_value(start, 0),
            "start_y": _xy_value(start, 1),
            "end_x": _xy_value(end, 0),
            "end_y": _xy_value(end, 1),
            "x_progression": round(float(end[0] - start[0]), 1),
            "pass_height": _nested_name(pass_data, "height"),
            "pass_outcome": "Complete",
            "box_entry": _is_box_entry(start, end),
            "visible_players": len(players),
            "visible_teammates": teammate_count,
            "visible_opponents": len(players) - teammate_count,
            **metrics,
        }
        rows.append(row)
    return pd.DataFrame(rows)


def build_completed_pass_pressure_dataset(
    events: Sequence[Mapping[str, Any]],
    three_sixty: Mapping[str, Mapping[str, Any]],
    config: ProjectConfig = DEFAULT_CONFIG,
) -> pd.DataFrame:
    """Calculate nearest-defender pressure metrics for all linked completed passes.

    Only pass events with a StatsBomb 360 freeze-frame, a located actor, and at
    least one visible opponent are retained. The resulting table covers both
    teams and keeps the StatsBomb pressure flag separate from the geometric
    proxy so their agreement can be evaluated.
    """
    rows: list[dict[str, Any]] = []
    for event in events:
        event_id = str(event.get("id") or "")
        pass_data = event.get("pass") or {}
        if (
            not event_id
            or event_id not in three_sixty
            or _nested_name(event, "type") != "Pass"
            or pass_data.get("outcome")
        ):
            continue

        frame = three_sixty[event_id]
        try:
            metrics = calculate_nearest_defender_metrics(event, frame, config=config)
        except ValueError:
            continue

        start = event.get("location") or []
        end = pass_data.get("end_location") or []
        players = frame.get("freeze_frame") or []
        teammate_count = sum(bool(player.get("teammate")) for player in players)
        rows.append(
            {
                "event_id": event_id,
                "index": event.get("index"),
                "period": event.get("period"),
                "minute": event.get("minute"),
                "second": event.get("second"),
                "timestamp": event.get("timestamp"),
                "team": _nested_name(event, "team"),
                "passer": _nested_name(event, "player"),
                "recipient": _nested_name(pass_data, "recipient"),
                "start_x": _xy_value(start, 0),
                "start_y": _xy_value(start, 1),
                "end_x": _xy_value(end, 0),
                "end_y": _xy_value(end, 1),
                "pass_height": _nested_name(pass_data, "height"),
                "pass_length": pass_data.get("length"),
                "pass_angle": pass_data.get("angle"),
                "play_pattern": _nested_name(event, "play_pattern"),
                "box_entry": _is_box_entry(start, end),
                "visible_players": len(players),
                "visible_teammates": teammate_count,
                "visible_opponents": len(players) - teammate_count,
                **metrics,
            }
        )

    result = pd.DataFrame(rows)
    if result.empty:
        raise ValueError("No completed passes with valid StatsBomb 360 pressure data.")

    result = result.sort_values(["period", "index"], kind="stable").reset_index(drop=True)
    result["geometric_under_pressure"] = (
        result["nearest_defender_distance_m"] < config.pressure_medium_max_m
    )
    result["pressure_label_agreement"] = result["geometric_under_pressure"].eq(
        result["statsbomb_under_pressure"]
    )
    result["distance_outlier"] = _iqr_outlier_mask(
        result["nearest_defender_distance_m"]
    )
    return result


def summarize_pressure_validation(
    pressure_data: pd.DataFrame,
    config: ProjectConfig = DEFAULT_CONFIG,
) -> pd.DataFrame:
    """Summarize distribution, outliers, and binary label agreement.

    Geometric pressure is defined as a nearest visible opponent within the
    configured medium-pressure boundary. This is a validation proxy rather
    than a reconstruction of the proprietary StatsBomb annotation process.
    """
    required = {
        "nearest_defender_distance_m",
        "distance_pressure_band",
        "statsbomb_under_pressure",
        "geometric_under_pressure",
        "pressure_label_agreement",
        "distance_outlier",
    }
    missing = required.difference(pressure_data.columns)
    if missing:
        raise ValueError(f"Pressure validation data is missing columns: {sorted(missing)}")

    statsbomb = pressure_data["statsbomb_under_pressure"].astype(bool)
    geometric = pressure_data["geometric_under_pressure"].astype(bool)
    tp = int((statsbomb & geometric).sum())
    fp = int((~statsbomb & geometric).sum())
    fn = int((statsbomb & ~geometric).sum())
    tn = int((~statsbomb & ~geometric).sum())
    total = len(pressure_data)

    accuracy = _safe_ratio(tp + tn, total)
    precision = _safe_ratio(tp, tp + fp)
    recall = _safe_ratio(tp, tp + fn)
    specificity = _safe_ratio(tn, tn + fp)
    f1 = _safe_ratio(2 * precision * recall, precision + recall)
    observed = accuracy
    expected = (
        _safe_ratio((tp + fp) * (tp + fn), total * total)
        + _safe_ratio((tn + fn) * (tn + fp), total * total)
    )
    kappa = _safe_ratio(observed - expected, 1 - expected)

    distances = pressure_data["nearest_defender_distance_m"].astype(float)
    labeled_distances = distances[statsbomb]
    unlabeled_distances = distances[~statsbomb]
    rows = [
        _summary_row("sample_size", total, "有360且可计算最近防守人距离的成功传球"),
        _summary_row("statsbomb_pressure_count", int(statsbomb.sum()), "StatsBomb under_pressure=True"),
        _summary_row(
            "geometric_pressure_count",
            int(geometric.sum()),
            f"最近防守人距离小于 {config.pressure_medium_max_m:g} 米",
        ),
        _summary_row("true_positive", tp, "两种标签均判定有压力"),
        _summary_row("false_positive", fp, "仅几何代理判定有压力"),
        _summary_row("false_negative", fn, "仅StatsBomb判定有压力"),
        _summary_row("true_negative", tn, "两种标签均判定无压力"),
        _summary_row("agreement_rate", accuracy, "两种二元标签的总体一致率"),
        _summary_row("precision", precision, "几何有压样本中StatsBomb有压比例"),
        _summary_row("recall", recall, "StatsBomb有压样本被几何规则识别的比例"),
        _summary_row("specificity", specificity, "StatsBomb无压样本被几何规则识别的比例"),
        _summary_row("f1_score", f1, "几何压力标签的F1值"),
        _summary_row("cohen_kappa", kappa, "扣除随机一致后的标签一致性"),
        _summary_row("distance_median_all", float(distances.median()), "全部样本最近防守人距离中位数"),
        _summary_row(
            "distance_median_statsbomb_pressure",
            float(labeled_distances.median()) if len(labeled_distances) else math.nan,
            "StatsBomb有压样本距离中位数",
        ),
        _summary_row(
            "distance_median_statsbomb_no_pressure",
            float(unlabeled_distances.median()) if len(unlabeled_distances) else math.nan,
            "StatsBomb无压样本距离中位数",
        ),
        _summary_row(
            "distance_outlier_count",
            int(pressure_data["distance_outlier"].sum()),
            "按1.5倍IQR规则识别的高距离异常值",
        ),
    ]
    for band in ("high", "medium", "low"):
        rows.append(
            _summary_row(
                f"{band}_distance_band_count",
                int(pressure_data["distance_pressure_band"].eq(band).sum()),
                f"{band}几何距离分层样本数",
            )
        )
    return pd.DataFrame(rows)


def _pressure_band(distance_m: float, config: ProjectConfig) -> tuple[str, str]:
    """Classify geometric pressure using configurable metre thresholds."""
    if distance_m < config.pressure_high_max_m:
        return "high", "近距离高压"
    if distance_m < config.pressure_medium_max_m:
        return "medium", "中距离压力"
    return "low", "远距离低压"


def _iqr_outlier_mask(values: pd.Series) -> pd.Series:
    """Return a boolean mask for high-distance outliers using 1.5 times IQR."""
    numeric = pd.to_numeric(values, errors="coerce")
    first_quartile = numeric.quantile(0.25)
    third_quartile = numeric.quantile(0.75)
    upper_bound = third_quartile + 1.5 * (third_quartile - first_quartile)
    return numeric.gt(upper_bound).fillna(False)


def _safe_ratio(numerator: float, denominator: float) -> float:
    """Divide two values and return NaN when the denominator is zero."""
    return float(numerator / denominator) if denominator else math.nan


def _summary_row(metric: str, value: Any, interpretation: str) -> dict[str, Any]:
    """Create one tidy pressure-validation summary row."""
    if isinstance(value, float) and not math.isnan(value):
        value = round(value, 4)
    return {
        "metric": metric,
        "value": value,
        "interpretation_zh": interpretation,
    }


def _is_box_entry(start: Sequence[Any], end: Sequence[Any]) -> bool:
    """Return whether a pass enters the StatsBomb penalty-area rectangle."""
    if len(start) < 2 or len(end) < 2:
        return False
    start_in_box = start[0] >= 102 and 18 <= start[1] <= 62
    end_in_box = end[0] >= 102 and 18 <= end[1] <= 62
    return bool(end_in_box and not start_in_box)


def _has_xy(value: Any) -> bool:
    """Return whether a value contains at least two numeric coordinates."""
    return (
        isinstance(value, list)
        and len(value) >= 2
        and isinstance(value[0], (int, float))
        and isinstance(value[1], (int, float))
    )


def _nested_name(container: Mapping[str, Any], key: str) -> str | None:
    """Return a nested StatsBomb name value."""
    value = container.get(key)
    return value.get("name") if isinstance(value, Mapping) else None


def _xy_value(value: Sequence[Any], index: int) -> Any:
    """Read one coordinate without raising on short values."""
    return value[index] if len(value) > index else None
