"""Deterministic artificial-mask evaluation for position imputation."""

from __future__ import annotations

from collections import Counter
from typing import Any, Iterable, Mapping, Sequence

import numpy as np

from ..config import ImputationConfig


def visibility_distribution(counts: Iterable[int]) -> dict[str, Any]:
    """Normalize the StatsBomb360 11-18 visible-player count distribution."""
    selected = Counter(int(value) for value in counts if 11 <= int(value) <= 18)
    total = sum(selected.values())
    if total == 0:
        selected = Counter({value: 1 for value in range(11, 19)})
        total = sum(selected.values())
    return {
        "range": [11, 18],
        "counts": {str(key): selected[key] for key in sorted(selected)},
        "probabilities": {
            str(key): selected[key] / total for key in sorted(selected)
        },
        "sample_count": total,
        "source": "StatsBomb 360 local sample freeze-frame counts",
    }


def sample_visible_count(
    rng: np.random.Generator,
    distribution: Mapping[str, Any],
) -> int:
    """Draw one reproducible target count from an explicit distribution."""
    probabilities = distribution.get("probabilities") or {}
    values = np.asarray(sorted(int(key) for key in probabilities), dtype=int)
    if len(values) == 0:
        values = np.arange(11, 19, dtype=int)
        weights = np.repeat(1 / len(values), len(values))
    else:
        weights = np.asarray(
            [float(probabilities[str(value)]) for value in values], dtype=float
        )
        weights = weights / weights.sum()
    return int(rng.choice(values, p=weights))


def mask_detected_players(
    players: Sequence[Mapping[str, Any]],
    target_visible_count: int,
    *,
    camera_polygon: Sequence[Sequence[float]] | None,
    rng: np.random.Generator,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Artificially hide detected truth using camera footprint as a prior.

    Points inside the provider camera projection receive first priority. A
    seeded random tie-break avoids learning a fixed coordinate ordering. The
    target is capped below the truth count so every sample has held-out truth.
    """
    truth = [dict(player) for player in players if _finite_xy(player)]
    if len(truth) < 2:
        return truth, []
    keep = max(1, min(int(target_visible_count), len(truth) - 1))
    polygon = list(camera_polygon or [])
    scored: list[tuple[int, float, str, dict[str, Any]]] = []
    for player in truth:
        inside = point_in_polygon(float(player["x"]), float(player["y"]), polygon)
        scored.append(
            (
                0 if inside else 1,
                float(rng.random()),
                str(player.get("player_id") or ""),
                player,
            )
        )
    ordered = [item[3] for item in sorted(scored, key=lambda item: item[:3])]
    visible = ordered[:keep]
    hidden = ordered[keep:]
    return visible, hidden


def offset_samples_for_mask(
    visible: Sequence[Mapping[str, Any]],
    hidden: Sequence[Mapping[str, Any]],
    *,
    ball_zone_by_team: Mapping[str, str],
    ball_by_team: Mapping[str, Mapping[str, Any] | None] | None = None,
    attack_direction_by_team: Mapping[str, int],
    pitch_length: float = 120.0,
    pitch_width: float = 80.0,
) -> list[dict[str, Any]]:
    """Build detected-only L1 offset samples in team attacking orientation."""
    output: list[dict[str, Any]] = []
    teams = sorted({str(row.get("team")) for row in hidden if row.get("team")})
    for team in teams:
        team_visible = [row for row in visible if row.get("team") == team]
        if not team_visible:
            continue
        direction = int(attack_direction_by_team.get(team, 1))
        oriented = np.asarray(
            [
                _orient(float(row["x"]), float(row["y"]), direction, pitch_length, pitch_width)
                for row in team_visible
            ],
            dtype=float,
        )
        centroid = np.mean(oriented, axis=0)
        spread = np.std(oriented, axis=0)
        team_ball = (ball_by_team or {}).get(team)
        if team_ball and "x" in team_ball and "y" in team_ball:
            oriented_ball = _orient(
                float(team_ball["x"]), float(team_ball["y"]), direction,
                pitch_length, pitch_width,
            )
            ball_available = True
        else:
            oriented_ball = (float(centroid[0]), float(centroid[1]))
            ball_available = False
        for player in hidden:
            if player.get("team") != team or not player.get("position_group"):
                continue
            x, y = _orient(
                float(player["x"]), float(player["y"]), direction,
                pitch_length, pitch_width,
            )
            output.append(
                {
                    "match_id": player.get("match_id"),
                    "frame_id": player.get("frame_id"),
                    "player_id": str(player.get("player_id")),
                    "position_name": player.get("position_name"),
                    "position_group": player.get("position_group"),
                    "tactical_lane": player.get("tactical_lane") or "center",
                    "ball_zone": ball_zone_by_team.get(team, "unknown"),
                    "offset_x": x - float(centroid[0]),
                    "offset_y": y - float(centroid[1]),
                    "visible_centroid_x": float(centroid[0]),
                    "visible_centroid_y": float(centroid[1]),
                    "visible_spread_x": float(spread[0]),
                    "visible_spread_y": float(spread[1]),
                    "visible_player_count": len(team_visible),
                    "ball_x": float(oriented_ball[0]),
                    "ball_y": float(oriented_ball[1]),
                    "ball_available": ball_available,
                    "detected_truth": True,
                }
            )
    return output


def evaluate_imputation_records(
    records: Iterable[Mapping[str, Any]],
    config: ImputationConfig | None = None,
) -> dict[str, Any]:
    """Summarize paired L0/L1 errors overall and by broad position group."""
    settings = config or ImputationConfig()
    rows = [dict(row) for row in records]
    for row in rows:
        for method in ("l0", "l1", "l1_role_only"):
            prediction = row.get(method)
            row[f"{method}_error"] = (
                float(np.hypot(
                    float(prediction["x"]) - float(row["truth_x"]),
                    float(prediction["y"]) - float(row["truth_y"]),
                ))
                if isinstance(prediction, Mapping)
                else None
            )
    paired = [
        row
        for row in rows
        if row.get("l0_error") is not None and row.get("l1_error") is not None
    ]
    groups = sorted({str(row.get("position_group") or "unknown") for row in paired})
    by_group = {
        group: _comparison(
            [row for row in paired if str(row.get("position_group") or "unknown") == group]
        )
        for group in groups
    }
    overall = _comparison(paired)
    role_only_values = [
        float(row["l1_role_only_error"])
        for row in rows
        if row.get("l1_role_only_error") is not None
    ]
    l1_rmse = overall["l1"]["rmse"]
    l0_rmse = overall["l0"]["rmse"]
    improvement = (
        (l0_rmse - l1_rmse) / l0_rmse
        if l0_rmse is not None and l1_rmse is not None and l0_rmse > 0
        else None
    )
    gate_passed = bool(
        improvement is not None
        and improvement >= settings.rmse_improvement_gate
        and overall["l1"]["median_error"] is not None
        and overall["l1"]["median_error"] <= settings.median_error_gate_metres
    )
    return {
        "sample_count": len(rows),
        "paired_sample_count": len(paired),
        "coverage": {
            "l0": sum(row.get("l0_error") is not None for row in rows) / len(rows)
            if rows else 0.0,
            "l1": sum(row.get("l1_error") is not None for row in rows) / len(rows)
            if rows else 0.0,
            "paired": len(paired) / len(rows) if rows else 0.0,
        },
        "overall": overall,
        "role_only_diagnostic": _error_summary(role_only_values),
        "by_position_group": by_group,
        "rmse_improvement_rate": improvement,
        "gate": {
            "required_rmse_improvement_rate": settings.rmse_improvement_gate,
            "maximum_l1_median_error_metres": settings.median_error_gate_metres,
            "passed": gate_passed,
            "reason": (
                "L1 passed both offline thresholds."
                if gate_passed
                else "L1 did not pass both offline thresholds and must stay offline."
            ),
            "evaluated_pipeline": (
                "recent detected reference when gap is within the configured "
                "cutoff; otherwise tactical role model"
            ),
        },
    }


def imputation_report_markdown(payload: Mapping[str, Any]) -> str:
    """Render a concise Chinese evidence report from machine-readable results."""
    skillcorner = payload.get("skillcorner") or {}
    overall = skillcorner.get("overall") or {}
    l0 = overall.get("l0") or {}
    l1 = overall.get("l1") or {}
    role_only = skillcorner.get("role_only_diagnostic") or {}
    improvement = skillcorner.get("rmse_improvement_rate")
    gate = skillcorner.get("gate") or {}
    lines = [
        "# 镜头外球员补位遮罩验证",
        "",
        f"生成时间：{payload.get('generated_at')}",
        "",
        "## 结论",
        "",
        (
            "L1 已通过离线准入，可进入受控端点与下游回归验证。"
            if gate.get("passed")
            else "L1 未通过离线准入，不接入线上关键帧端点。"
        ),
        "",
        "## SkillCorner 人工遮罩验证",
        "",
        "仅使用 `is_detected=true` 的球员位置作为真值；数据商外推位置不参与训练或验证。",
        "",
        "| 方法 | RMSE（米） | 中位误差（米） | P75（米） | 配对样本 |",
        "|---|---:|---:|---:|---:|",
        f"| L0 死推法 | {_fmt(l0.get('rmse'))} | {_fmt(l0.get('median_error'))} | {_fmt(l0.get('p75_error'))} | {l0.get('sample_count', 0)} |",
        f"| L1 战术结构 | {_fmt(l1.get('rmse'))} | {_fmt(l1.get('median_error'))} | {_fmt(l1.get('p75_error'))} | {l1.get('sample_count', 0)} |",
        f"| L1 纯角色模型（诊断） | {_fmt(role_only.get('rmse'))} | {_fmt(role_only.get('median_error'))} | {_fmt(role_only.get('p75_error'))} | {role_only.get('sample_count', 0)} |",
        "",
        f"L1 相对 L0 的 RMSE 降幅：{_pct(improvement)}。",
        "L1 部署管线优先保留 5 秒内的实测历史锚点；历史缺失或过旧时才使用战术角色模型。纯角色模型单列为诊断，不隐去其误差。",
        "",
        "### 按位置组",
        "",
        "| 位置组 | L0 RMSE | L1 RMSE | L1 中位误差 | 样本数 |",
        "|---|---:|---:|---:|---:|",
    ]
    for group, metrics in (skillcorner.get("by_position_group") or {}).items():
        lines.append(
            f"| {group} | {_fmt(metrics['l0']['rmse'])} | {_fmt(metrics['l1']['rmse'])} | {_fmt(metrics['l1']['median_error'])} | {metrics['l1']['sample_count']} |"
        )
    metrica = payload.get("metrica") or {}
    metrica_overall = metrica.get("overall") or {}
    lines.extend(
        [
            "",
            "## Metrica 跨数据集描述性验证",
            "",
            "Metrica 球员身份匿名，位置组依据样例内长期平均站位推定，仅用于跨数据集敏感性检查，不作为准入门槛。",
            "",
            "| 方法 | RMSE（米） | 中位误差（米） | P75（米） |",
            "|---|---:|---:|---:|",
            f"| L0 死推法 | {_fmt((metrica_overall.get('l0') or {}).get('rmse'))} | {_fmt((metrica_overall.get('l0') or {}).get('median_error'))} | {_fmt((metrica_overall.get('l0') or {}).get('p75_error'))} |",
            f"| L1 战术结构 | {_fmt((metrica_overall.get('l1') or {}).get('rmse'))} | {_fmt((metrica_overall.get('l1') or {}).get('median_error'))} | {_fmt((metrica_overall.get('l1') or {}).get('p75_error'))} |",
            "",
            "## 证据边界",
            "",
            "- 补位结果是战术合理性估计，不是真实位置还原。",
            "- SkillCorner 推断位置已排除；Metrica 的匿名位置组属于研究性推定。",
            "- 通过离线遮罩门槛不等于模型已经获得职业足球评价效度。",
        ]
    )
    return "\n".join(lines) + "\n"


def point_in_polygon(
    x: float,
    y: float,
    polygon: Sequence[Sequence[float]],
) -> bool:
    """Return point inclusion using a deterministic ray-casting rule."""
    if len(polygon) < 3:
        return True
    inside = False
    previous = polygon[-1]
    for current in polygon:
        x1, y1 = float(previous[0]), float(previous[1])
        x2, y2 = float(current[0]), float(current[1])
        crosses = (y1 > y) != (y2 > y)
        if crosses:
            boundary_x = (x2 - x1) * (y - y1) / (y2 - y1 + 1e-12) + x1
            if x < boundary_x:
                inside = not inside
        previous = current
    return inside


def _comparison(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Return paired descriptive errors for both methods."""
    return {
        method: _error_summary([float(row[f"{method}_error"]) for row in rows])
        for method in ("l0", "l1")
    }


def _error_summary(values: list[float]) -> dict[str, Any]:
    """Return RMSE, median, and p75 for finite position errors."""
    array = np.asarray([value for value in values if np.isfinite(value)], dtype=float)
    if len(array) == 0:
        return {"sample_count": 0, "rmse": None, "median_error": None, "p75_error": None}
    return {
        "sample_count": len(array),
        "rmse": round(float(np.sqrt(np.mean(np.square(array)))), 4),
        "median_error": round(float(np.median(array)), 4),
        "p75_error": round(float(np.percentile(array, 75)), 4),
    }


def _orient(
    x: float,
    y: float,
    direction: int,
    pitch_length: float,
    pitch_width: float,
) -> tuple[float, float]:
    """Rotate right-to-left teams into a shared attacking orientation."""
    return (x, y) if direction >= 0 else (pitch_length - x, pitch_width - y)


def _finite_xy(row: Mapping[str, Any]) -> bool:
    """Return whether one row contains finite pitch coordinates."""
    try:
        return bool(np.isfinite(float(row["x"])) and np.isfinite(float(row["y"])))
    except (KeyError, TypeError, ValueError):
        return False


def _fmt(value: Any) -> str:
    """Format optional metres for Markdown."""
    return "/" if value is None else f"{float(value):.2f}"


def _pct(value: Any) -> str:
    """Format an optional ratio as a percentage."""
    return "/" if value is None else f"{float(value) * 100:.1f}%"
