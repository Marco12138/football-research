"""Measure how observed future touches bound long-horizon ball CV error."""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "analytics"))

from football_analytics.config import TrajectoryBaselineConfig  # noqa: E402
from football_analytics.defensive_forces import load_game_arrays  # noqa: E402
from football_analytics.touch_aware_ball import (  # noqa: E402
    predict_ball_constant_velocity,
    predict_ball_with_observed_touch_resets,
)


GAME_IDS = ("sample-game-1", "sample-game-2", "sample-game-3")
HORIZONS = (1.0, 2.0, 3.0)
DATA = ROOT / "data" / "downloads" / "metrica"
ALIGNMENT = ROOT / "outputs" / "event_tracking_alignment"
OUTPUT = ROOT / "outputs" / "ball_touch_reset"


def run_evaluation() -> dict[str, Any]:
    """Evaluate online CV and a labelled retrospective touch-conditioned bound."""
    config = TrajectoryBaselineConfig()
    config.validate()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, Any]] = []
    for game_id in GAME_IDS:
        game = load_game_arrays(DATA / game_id)
        touch_indices = _verified_touch_indices(game, ALIGNMENT / f"{game_id}.json")
        lookup = {(int(period), int(frame)): index for index, (period, frame) in enumerate(
            zip(game.period, game.frame)
        )}
        step = max(1, int(round(config.sample_step_seconds * game.fps)))
        history = max(2, int(round(config.history_seconds * game.fps)))
        for horizon in HORIZONS:
            target_frames = int(round(horizon * game.fps))
            online_errors: list[float] = []
            conditioned_errors: list[float] = []
            touch_counts: list[int] = []
            for start in range(history, len(game.frame) - target_frames, step):
                target = start + target_frames
                if game.period[target] != game.period[start]:
                    continue
                if not (
                    np.all(np.isfinite(game.ball[start]))
                    and np.all(np.isfinite(game.ball[target]))
                ):
                    continue
                try:
                    online = predict_ball_constant_velocity(game, start, target, config)
                    conditioned = predict_ball_with_observed_touch_resets(
                        game, start, target, touch_indices, config
                    )
                except ValueError:
                    continue
                truth = game.ball[target]
                online_errors.append(float(np.linalg.norm(online.position - truth)))
                conditioned_errors.append(float(np.linalg.norm(
                    conditioned.position - truth
                )))
                touch_counts.append(conditioned.touch_count)
            for stratum, mask in (
                ("all", np.ones(len(touch_counts), dtype=bool)),
                ("future_touch_observed", np.asarray(touch_counts) > 0),
                ("no_future_touch", np.asarray(touch_counts) == 0),
            ):
                if not np.any(mask):
                    continue
                online_array = np.asarray(online_errors)[mask]
                conditioned_array = np.asarray(conditioned_errors)[mask]
                rows.append({
                    "game_id": game_id,
                    "horizon_seconds": horizon,
                    "stratum": stratum,
                    "sample_count": int(np.sum(mask)),
                    "online_causal_cv_rmse": float(np.sqrt(np.mean(online_array**2))),
                    "retrospective_touch_conditioned_rmse": float(np.sqrt(
                        np.mean(conditioned_array**2)
                    )),
                    "future_touch_information_used": stratum != "no_future_touch",
                    "online_eligible": stratum == "no_future_touch",
                })
    _write_csv(OUTPUT / "evaluation.csv", rows)
    overall = [row for row in rows if row["stratum"] == "all"]
    summary = {
        "schema_version": 1,
        "source": "Metrica Sports Sample Games 1-3",
        "online_model": "causal_constant_velocity",
        "diagnostic_model": "retrospective_observed_touch_conditioned",
        "future_event_information_used_by_diagnostic": True,
        "diagnostic_is_online_forecast": False,
        "results": overall,
        "limitations": [
            "Observed future touch frames are used only by the retrospective diagnostic.",
            "The diagnostic is an explanatory upper bound, not a deployable online model.",
            "Only verified event-alignment rows are accepted as touch resets.",
        ],
    }
    (OUTPUT / "report.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)
    return summary


def _verified_touch_indices(game: Any, path: Path) -> list[int]:
    """Map verified provider event frames to native tracking indices."""
    if not path.exists():
        return []
    artifact = json.loads(path.read_text(encoding="utf-8"))
    lookup = {(int(period), int(frame)): index for index, (period, frame) in enumerate(
        zip(game.period, game.frame)
    )}
    touches: list[int] = []
    for row in artifact.get("rows") or []:
        if row.get("alignment_status") != "verified":
            continue
        if str(row.get("event_type") or "").upper() not in {
            "PASS", "SHOT", "CARRY", "SET PIECE", "BALL LOST", "RECOVERY"
        }:
            continue
        index = lookup.get((int(row["period"]), int(row["documented_frame"])))
        if index is not None:
            touches.append(index)
    return sorted(set(touches))


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    """Write deterministic diagnostic rows."""
    fields = list(rows[0]) if rows else []
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    run_evaluation()
