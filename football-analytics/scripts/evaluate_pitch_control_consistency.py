"""Compare v1 and v2 against the next identified touch after shot frames.

The check is deliberately conservative. A shot is eligible only when the next
on-ball event occurs within two seconds and that player's stable ID is present
in the shot freeze frame. Anonymous StatsBomb 360 points are never linked to a
later event actor.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

import numpy as np


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "analytics"))

from football_analytics import InteractionFieldConfig  # noqa: E402
from football_analytics.ingestion import load_statsbomb_bundle  # noqa: E402
from football_analytics.interaction_field import build_keyframe_pitch_control  # noqa: E402


ON_BALL_EVENTS = {
    "Ball Receipt*",
    "Carry",
    "Clearance",
    "Dispossessed",
    "Dribble",
    "Goal Keeper",
    "Interception",
    "Miscontrol",
    "Pass",
    "Shot",
}
MINIMUM_ELIGIBLE_SHOTS = 10


def evaluate_sample(sample_dir: Path) -> dict[str, Any]:
    """Evaluate all eligible sample shot frames for both model versions."""
    bundle = load_statsbomb_bundle(
        sample_dir / "events.json",
        sample_dir / "matches.json",
        sample_dir / "lineups.json",
        sample_dir / "three-sixty.json",
        match_id=3895158,
    )
    events = bundle.events.sort_values(
        ["elapsed_seconds", "index"], kind="stable"
    ).reset_index(drop=True)
    shots = events.loc[
        events["event_type"].eq("Shot")
        & events["event_id"].astype(str).isin(bundle.three_sixty)
    ]
    rows: list[dict[str, Any]] = []
    for _, shot in shots.iterrows():
        next_events = events.loc[
            events["elapsed_seconds"].gt(float(shot["elapsed_seconds"]))
            & events["elapsed_seconds"].le(float(shot["elapsed_seconds"]) + 2.0)
            & events["event_type"].isin(ON_BALL_EVENTS)
            & events["player_id"].notna()
        ]
        if next_events.empty:
            rows.append(_ineligible_row(shot, "No identified on-ball event within two seconds."))
            continue
        next_touch = next_events.iloc[0]
        next_player_id = str(int(next_touch["player_id"]))
        outcomes: dict[str, Any] = {}
        eligible = True
        reason = None
        for version in ("v1", "v2"):
            payload = build_keyframe_pitch_control(
                events,
                bundle.three_sixty,
                bundle.lineups,
                bundle.match,
                str(shot["event_id"]),
                InteractionFieldConfig(model_version=version),
            )
            stable_ids = {
                str(player["id"])
                for player in payload.get("players", [])
                if player.get("stable_identity")
            }
            if next_player_id not in stable_ids:
                eligible = False
                reason = (
                    "The next toucher is not identified in the shot freeze frame; "
                    "anonymous 360 points cannot be linked across events."
                )
                break
            x_value, y_value = _oriented_location(next_touch, shot, payload)
            x_index = int(np.argmin(np.abs(np.asarray(payload["x"]) - x_value)))
            y_index = int(np.argmin(np.abs(np.asarray(payload["y"]) - y_value)))
            probabilities = [
                float(player["layers"]["control"][y_index][x_index])
                for player in payload["players"]
            ]
            predicted = str(payload["players"][int(np.argmax(probabilities))]["id"])
            outcomes[version] = predicted == next_player_id
        if not eligible:
            rows.append(_ineligible_row(shot, reason or "Identity evidence is insufficient."))
            continue
        rows.append(
            {
                "event_id": str(shot["event_id"]),
                "eligible": True,
                "next_player_id": next_player_id,
                "v1_hit": bool(outcomes["v1"]),
                "v2_hit": bool(outcomes["v2"]),
                "reason": None,
            }
        )

    eligible_rows = [row for row in rows if row["eligible"]]
    v1_hits = sum(bool(row["v1_hit"]) for row in eligible_rows)
    v2_hits = sum(bool(row["v2_hit"]) for row in eligible_rows)
    eligible_count = len(eligible_rows)
    v1_rate = v1_hits / eligible_count if eligible_count else None
    v2_rate = v2_hits / eligible_count if eligible_count else None
    default_gate_passed = bool(
        eligible_count >= MINIMUM_ELIGIBLE_SHOTS
        and v2_rate is not None
        and v1_rate is not None
        and v2_rate >= v1_rate
    )
    return {
        "match_id": bundle.match.match_id,
        "shot_frame_count": int(len(shots)),
        "eligible_shot_count": eligible_count,
        "v1_hits": v1_hits,
        "v2_hits": v2_hits,
        "v1_hit_rate": v1_rate,
        "v2_hit_rate": v2_rate,
        "v2_default_gate_passed": default_gate_passed,
        "minimum_eligible_shots_for_default": MINIMUM_ELIGIBLE_SHOTS,
        "default_model_version": "v2" if default_gate_passed else "v1",
        "evidence_rule": (
            "The next identified on-ball actor within two seconds must also have a stable ID in the shot freeze frame."
        ),
        "rows": rows,
    }


def write_report(result: dict[str, Any], output_path: Path) -> None:
    """Write the consistency result and its eligibility boundary to Markdown."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    eligible = result["eligible_shot_count"]
    v1_rate = _rate(result["v1_hit_rate"])
    v2_rate = _rate(result["v2_hit_rate"])
    decision = (
        "v2 满足不低于 v1 的门槛，可以进入进一步人工复核。"
        if result["v2_default_gate_passed"]
        else "当前证据不足以启用 v2 为默认模型，项目继续默认使用 v1。"
    )
    output_path.write_text(
        "\n".join(
            [
                "# Pitch Control v1/v2 客观一致性检验",
                "",
                f"- 比赛：`{result['match_id']}`",
                f"- 含位置快照的射门：`{result['shot_frame_count']}`",
                f"- 可评价射门：`{eligible}`",
                f"- v1 命中率：`{v1_rate}`",
                f"- v2 命中率：`{v2_rate}`",
                f"- 默认模型：`{result['default_model_version']}`",
                "",
                "## 判定",
                "",
                decision,
                "",
                "## 口径",
                "",
                "射门后 2 秒内的下一名持球事件球员，必须同时以稳定 player_id 出现在射门定格帧中，才进入命中率分母。StatsBomb 360 的普通可见球员多数没有稳定身份，因此不会通过最近距离把匿名点与后续事件球员强行关联。",
                "",
                "## 局限",
                "",
                "若可评价样本为 0，命中率显示为数据不足，而不是 0%。这说明公开 360 快照不支持该身份级验证，并不代表两个模型均未命中。需要带稳定 player_id 的连续 tracking 数据才能完成该项检验。",
                "",
                "```json",
                json.dumps(result, ensure_ascii=False, indent=2),
                "```",
            ]
        )
        + "\n",
        encoding="utf-8",
    )


def _oriented_location(next_touch, shot, payload: dict[str, Any]) -> tuple[float, float]:
    """Orient a later event location exactly as the anchor key frame."""
    x_value = float(next_touch["location_x"])
    y_value = float(next_touch["location_y"])
    if str(shot["team"]) != str(payload["frames"][0]["team"]):
        return x_value, y_value
    # The key-frame builder rotates away-team anchors; event orientation in the
    # response is intentionally stable but match teams are not duplicated here.
    actor_ball = payload["frames"][0].get("ball")
    if actor_ball and abs(float(actor_ball["x"]) - float(shot["location_x"])) > 1e-6:
        return 120.0 - x_value, 80.0 - y_value
    return x_value, y_value


def _ineligible_row(shot, reason: str) -> dict[str, Any]:
    """Return one transparent excluded-shot record."""
    return {
        "event_id": str(shot["event_id"]),
        "eligible": False,
        "next_player_id": None,
        "v1_hit": None,
        "v2_hit": None,
        "reason": reason,
    }


def _rate(value: float | None) -> str:
    """Format a nullable rate for the report."""
    return "数据不足" if value is None else f"{value:.1%}"


def main() -> None:
    """Run the pinned sample check and write a reproducible report."""
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--sample-dir",
        type=Path,
        default=PROJECT_ROOT / "var" / "sample_cache",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=PROJECT_ROOT / "docs" / "pitch_control_v2_validation.md",
    )
    args = parser.parse_args()
    result = evaluate_sample(args.sample_dir)
    write_report(result, args.output)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
