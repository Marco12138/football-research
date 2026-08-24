#!/usr/bin/env python3
"""Train and validate the StatsBomb event-only xT baseline."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time
from typing import Any

import pandas as pd
import requests


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "analytics"))

from football_analytics.action_chain import build_action_table, zone_center  # noqa: E402
from football_analytics.config import EventValueConfig  # noqa: E402
from football_analytics.event_value import (  # noqa: E402
    fit_xt_model,
    validate_leave_one_match_out,
    write_event_value_artifact,
)
from football_analytics.ingestion.statsbomb import load_statsbomb_bundle  # noqa: E402


RAW_BASE = "https://raw.githubusercontent.com/statsbomb/open-data/master/data"


def main() -> None:
    """Download a provider-isolated corpus and write model evidence files."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--competition-id", type=int, default=9)
    parser.add_argument("--season-id", type=int, default=281)
    parser.add_argument(
        "--cache-dir",
        type=Path,
        default=PROJECT_ROOT / "var" / "cache" / "event_value",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=PROJECT_ROOT / "outputs" / "event_value",
    )
    parser.add_argument(
        "--artifact",
        type=Path,
        default=PROJECT_ROOT / "data" / "processed" / "event_xt_model.json",
    )
    args = parser.parse_args()
    config = EventValueConfig()
    matches_url = f"{RAW_BASE}/matches/{args.competition_id}/{args.season_id}.json"
    matches_path = args.cache_dir / "matches.json"
    matches = _download_json(matches_url, matches_path)
    if not matches:
        raise RuntimeError("The selected competition-season has no matches.")

    action_tables: list[pd.DataFrame] = []
    match_metadata: list[dict[str, Any]] = []
    for sequence, match in enumerate(matches, start=1):
        match_id = int(match["match_id"])
        print(f"[{sequence}/{len(matches)}] match {match_id}", flush=True)
        event_path = args.cache_dir / "events" / f"{match_id}.json"
        _download_json(f"{RAW_BASE}/events/{match_id}.json", event_path)
        bundle = load_statsbomb_bundle(
            events_path=event_path,
            matches_path=matches_path,
            match_id=match_id,
        )
        actions = build_action_table(bundle.events, config)
        if actions.empty:
            continue
        action_tables.append(actions)
        match_metadata.append({
            "match_id": match_id,
            "match_date": match.get("match_date"),
            "home_team": (match.get("home_team") or {}).get("home_team_name"),
            "away_team": (match.get("away_team") or {}).get("away_team_name"),
        })
    if len(action_tables) < 3:
        raise RuntimeError("At least three complete matches are required for validation.")
    actions = pd.concat(action_tables, ignore_index=True)

    folds, validation = validate_leave_one_match_out(actions, config)
    global_model = fit_xt_model(actions, config)
    held_out_models = {
        str(match_id): fit_xt_model(
            actions.loc[actions["match_id"].ne(match_id)], config
        )
        for match_id in sorted(actions["match_id"].dropna().unique())
    }
    competition_name = _nested_name(matches[0], "competition", "competition_name")
    season_name = _nested_name(matches[0], "season", "season_name")
    artifact = {
        "schema_version": 1,
        "model_name": "event_xt",
        "model_version": "v1",
        "provider_scope": "StatsBomb",
        "training_competition": competition_name,
        "training_season": season_name,
        "training_match_count": len(action_tables),
        "training_match_ids": [row["match_id"] for row in match_metadata],
        "training_action_count": int(len(actions)),
        "source_url": matches_url,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "config": config.to_dict(),
        "global_model": global_model,
        "held_out_models": held_out_models,
        "validation": validation,
        "limitations": [
            "Training uses one public competition-season and may reflect competition-specific event coding and tactics.",
            "Raw provider files are cached locally and are not duplicated in repository outputs.",
            "The model has no access to unobserved off-ball movement, defender locations, or available alternatives.",
        ],
    }
    write_event_value_artifact(artifact, args.artifact)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    folds.to_csv(args.output_dir / "cross_validation.csv", index=False, lineterminator="\n")
    (args.output_dir / "validation.json").write_text(
        json.dumps(validation, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    pd.DataFrame(match_metadata).to_csv(
        args.output_dir / "matches.csv", index=False, lineterminator="\n"
    )
    _zone_frame(global_model, config).to_csv(
        args.output_dir / "zone_values.csv", index=False, lineterminator="\n"
    )
    _write_documentation(
        PROJECT_ROOT / "docs" / "event-value-v1.md",
        artifact,
        folds,
    )
    print(json.dumps(validation, ensure_ascii=False, indent=2))


def _download_json(url: str, path: Path, retries: int = 4) -> list[dict[str, Any]]:
    """Download and cache a JSON list with bounded retries and validation."""
    if path.exists():
        try:
            cached = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(cached, list):
                return cached
        except (OSError, json.JSONDecodeError):
            path.unlink(missing_ok=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    last_error: Exception | None = None
    for attempt in range(retries):
        try:
            response = requests.get(url, timeout=60)
            response.raise_for_status()
            payload = response.json()
            if not isinstance(payload, list):
                raise ValueError(f"Expected a JSON list from {url}")
            path.write_text(
                json.dumps(payload, ensure_ascii=False), encoding="utf-8"
            )
            return payload
        except (requests.RequestException, ValueError) as exc:
            last_error = exc
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"Could not download valid JSON from {url}: {last_error}")


def _nested_name(row: dict[str, Any], key: str, field: str) -> str | None:
    """Read one provider metadata name safely."""
    value = row.get(key)
    return value.get(field) if isinstance(value, dict) else None


def _zone_frame(model: dict[str, Any], config: EventValueConfig) -> pd.DataFrame:
    """Return the fitted grid as an auditable CSV table."""
    rows = []
    for zone, xt in enumerate(model["xt"]):
        x, y = zone_center(zone, config)
        rows.append({
            "zone": zone,
            "center_x": x,
            "center_y": y,
            "xt": xt,
            "shot_probability": model["shot_probability"][zone],
            "successful_move_probability": model["successful_move_probability"][zone],
            "goal_probability_given_shot": model["goal_probability"][zone],
        })
    return pd.DataFrame(rows)


def _write_documentation(
    path: Path,
    artifact: dict[str, Any],
    folds: pd.DataFrame,
) -> None:
    """Write a concise, evidence-bounded research note from real outputs."""
    validation = artifact["validation"]
    fold_table = folds.to_markdown(index=False, floatfmt=".4f")
    status = "通过" if validation["gate_pass"] else "未通过"
    text = f"""# 事件动作链与 xT 基线 v1

## 研究定位

本模块把 StatsBomb 事件标准化为 Pass、Carry、Shot 动作链，并估计事件数据层面的 expected threat（xT）。它回答“动作把球权带入了多高价值的区域”，不观察无球跑动、防守位置或球员可选方案，因此不能单独评价决策优劣。

## 数据与切分

- 数据源：StatsBomb Open Data
- 训练语料：{artifact['training_competition']} {artifact['training_season']}
- 完整比赛：{artifact['training_match_count']} 场
- 空间动作：{artifact['training_action_count']} 次
- 验证：逐场留出；每折仅用其余完整比赛拟合模型
- 原始数据：只保存在本地缓存，不复制进研究输出

## 模型

球场划分为 12×8 网格。每个区域的价值满足：

`xT(z) = P(shot|z) × P(goal|shot,z) + P(successful move|z) × Σ T(z,z')xT(z')`

成功传球或带球的动作价值为 `xT(end)-xT(start)`；失败移动为 `-xT(start)`；射门使用数据源 xG（缺失时使用区域进球率）减去起点 xT。类别、转移和射门进球率均使用固定先验平滑，参数保存在模型产物中。

## 留出结果

- 状态：**{status}**
- 平均 ROC-AUC：{_format_metric(validation['mean_roc_auc'])}
- 平均前25%提升倍数：{_format_metric(validation['mean_top_quartile_lift'])}
- 门槛：AUC ≥ {validation['auc_gate']:.2f} 且提升倍数 ≥ {validation['top_quartile_lift_gate']:.2f}

{fold_table}

## 边界

1. 这是单一公开赛事赛季的事件模型，不代表跨联赛稳定结论。
2. 留出单位是完整比赛，但同场控球回合仍相关；报告以描述性验证为主。
3. xT 不使用 Tracking、StatsBomb 360 或 Phase 2 防守模型，避免跨证据层混合。
4. 验证目标是区分最终形成射门的控球回合，不证明动作与射门之间存在因果关系。
5. 只有验证门槛通过时，页面才标记为“留出验证通过”；否则保留模型但显示“实验基线”。
"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _format_metric(value: float | None) -> str:
    """Format an optional validation metric for Markdown."""
    return "不可计算" if value is None else f"{value:.4f}"


if __name__ == "__main__":
    main()
