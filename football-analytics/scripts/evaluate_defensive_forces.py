"""Phase-1 defensive gravity/repulsion model evaluation (Metrica-only).

Fits per-position-group ridge models on Metrica Sample Games 1+2 and tests
on Sample Game 3 with a 1 s rollout versus dead reckoning. Writes
``outputs/defensive_forces/phase1.json``.

Methodological discipline: Metrica source layer only; conclusions valid only
within the 3-game Metrica sample.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "analytics"))

import numpy as np

from football_analytics.defensive_forces import (  # noqa: E402
    FORCE_NAMES,
    POSITION_GROUPS,
    build_samples,
    fit_ridge,
    group_speed_caps,
    infer_possession,
    infer_position_groups,
    load_game_arrays,
    rollout_positions,
)

DATA = ROOT / "data" / "downloads" / "metrica"
CALIBRATION = ROOT / "var" / "calibration_library.json"
OUTPUT = ROOT / "outputs" / "defensive_forces" / "phase1.json"


def main() -> None:
    t0 = time.time()
    report: dict = {"source_layer": "metrica_only", "games": {}}

    games = {}
    for name in ("sample-game-1", "sample-game-2", "sample-game-3"):
        game = load_game_arrays(DATA / name)
        groups = infer_position_groups(game)
        possession = infer_possession(game)
        decided = possession != None  # noqa: E711
        observed_players = int((~np.isnan(game.xy[:, :, 0])).sum(axis=1).max())
        report["games"][name] = {
            "frames": int(game.frame.shape[0]),
            "fps": 25.0,
            "players_registered": len(game.player_ids),
            "max_players_per_frame": observed_players,
            "ball_observed_frac": round(float((~np.isnan(game.ball[:, 0])).mean()), 4),
            "possession_decided_frac": round(float(decided.mean()), 4),
            "possession_share": {
                t: round(float((possession == t).mean()), 4) for t in ("Home", "Away")
            },
            "inferred_groups": {
                g: sum(1 for v in groups.values() if v == g)
                for g in ["goalkeeper"] + POSITION_GROUPS
            },
        }
        games[name] = (game, groups, possession)
        print(f"loaded {name} in {time.time()-t0:.1f}s", flush=True)

    caps = group_speed_caps(CALIBRATION)
    report["speed_caps_ms"] = caps

    # Fit on Games 1+2.
    train_samples: dict[str, dict[str, list]] = {
        g: {"X": [], "y": []} for g in POSITION_GROUPS
    }
    for name in ("sample-game-1", "sample-game-2"):
        game, groups, possession = games[name]
        samples = build_samples(game, groups, possession)
        for g in POSITION_GROUPS:
            train_samples[g]["X"].append(samples[g]["X"])
            train_samples[g]["y"].append(samples[g]["y"])
        print(f"built samples for {name} in {time.time()-t0:.1f}s", flush=True)

    coefficients: dict[str, np.ndarray] = {}
    report["fit"] = {}
    for g in POSITION_GROUPS:
        X = np.concatenate([a for a in train_samples[g]["X"] if a.size], axis=0)
        y = np.concatenate([a for a in train_samples[g]["y"] if a.size], axis=0)
        coef = fit_ridge(X, y) if X.shape[0] >= 50 else np.full(len(FORCE_NAMES), np.nan)
        coefficients[g] = coef
        report["fit"][g] = {
            "train_samples": int(X.shape[0]),
            "coefficients": {
                name: (None if np.isnan(c) else round(float(c), 4))
                for name, c in zip(FORCE_NAMES, coef)
            },
        }
        print(f"fit {g}: n={X.shape[0]}", flush=True)

    # Test on Game 3.
    game3, groups3, poss3 = games["sample-game-3"]
    validation = rollout_positions(game3, groups3, poss3, coefficients, caps)
    report["validation"] = {
        "setup": "fit on sample-game-1+2, test on sample-game-3, 1 s rollout, "
        "environment from ground truth, defender state simulated",
        "groups": validation,
        "gate": "each group's model RMSE must beat dead reckoning",
        "gate_pass": all(
            v.get("gate_pass", False) for v in validation.values() if v.get("samples")
        ),
    }
    report["runtime_seconds"] = round(time.time() - t0, 1)

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report["validation"]["groups"], indent=2))
    print("gate_pass:", report["validation"]["gate_pass"])
    print(f"wrote {OUTPUT}")


if __name__ == "__main__":
    main()
