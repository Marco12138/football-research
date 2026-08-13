"""Evaluate the Metrica-only defensive interaction force Phase 2.

The script preserves ``phase1.json`` unchanged, fits on complete matches only,
writes three-fold leave-one-game-out metrics, runs interpretable ablations,
and generates one observed Game-3 sequence for the web replay.
"""

from __future__ import annotations

import csv
import json
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "analytics"))

from football_analytics.defensive_forces import (  # noqa: E402
    PITCH_LENGTH,
    PITCH_WIDTH,
    infer_position_groups,
    load_game_arrays,
)
from football_analytics.defensive_forces_phase2 import (  # noqa: E402
    DEFAULT_SCALES,
    HORIZON_FRAMES,
    PHASE2_FORCE_NAMES,
    SCALE_CANDIDATES,
    build_phase2_samples,
    concatenate_samples,
    evaluate_model_suite,
    fit_ablation_suite,
    fit_model_suite,
    infer_possession_event_first,
    load_metrica_events,
    select_distance_scales,
)
from football_analytics.defensive_sequence import (  # noqa: E402
    build_key_sequence,
    plot_key_sequence_frame,
)


DATA = ROOT / "data" / "downloads" / "metrica"
OUTPUT = ROOT / "outputs" / "defensive_forces"
GAME_IDS = ("sample-game-1", "sample-game-2", "sample-game-3")
FOLDS = (
    (("sample-game-1", "sample-game-2"), "sample-game-3"),
    (("sample-game-1", "sample-game-3"), "sample-game-2"),
    (("sample-game-2", "sample-game-3"), "sample-game-1"),
)


def run_evaluation() -> dict[str, Any]:
    """Run Phase 2 end to end and return the persisted report payload."""
    started = time.time()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    games: dict[str, Any] = {}
    events: dict[str, Any] = {}
    groups: dict[str, Any] = {}
    possessions: dict[str, Any] = {}
    game_audits: dict[str, Any] = {}
    for game_id in GAME_IDS:
        game = load_game_arrays(DATA / game_id)
        native_events = load_metrica_events(DATA / game_id)
        inferred_groups = infer_position_groups(game)
        possession = infer_possession_event_first(game, native_events)
        games[game_id] = game
        events[game_id] = native_events
        groups[game_id] = inferred_groups
        possessions[game_id] = possession
        game_audits[game_id] = {
            "frames": int(len(game.frame)),
            "fps": 25.0,
            "native_pitch_metres": [PITCH_LENGTH, PITCH_WIDTH],
            "event_rows": int(len(native_events)),
            "possession": possession.audit,
            "position_group_provenance": "tracking_inferred",
        }
        print(f"loaded {game_id} in {time.time() - started:.1f}s", flush=True)

    tuning_sets = []
    for candidate in SCALE_CANDIDATES:
        candidate_samples = concatenate_samples(
            [
                build_phase2_samples(
                    games[game_id],
                    groups[game_id],
                    possessions[game_id],
                    horizon_frames=10,
                    step=100,
                    scales=candidate,
                )
                for game_id in ("sample-game-1", "sample-game-2")
            ]
        )
        tuning_sets.append((candidate, candidate_samples))
    selected_scales, scale_diagnostics = select_distance_scales(tuning_sets)
    print(f"selected scales {selected_scales}", flush=True)

    samples: dict[tuple[str, int], Any] = {}
    for horizon in HORIZON_FRAMES:
        for game_id in GAME_IDS:
            samples[(game_id, horizon)] = build_phase2_samples(
                games[game_id],
                groups[game_id],
                possessions[game_id],
                horizon_frames=horizon,
                step=25,
                scales=selected_scales,
            )
            print(
                f"samples {game_id} h={horizon}: {samples[(game_id, horizon)].size}",
                flush=True,
            )

    independent_rows: list[dict[str, Any]] = []
    cv_rows: list[dict[str, Any]] = []
    fitted_suites: dict[tuple[str, int], dict[str, Any]] = {}
    for train_games, test_game in FOLDS:
        fold = f"train_{'+'.join(train_games)}__test_{test_game}"
        for horizon in HORIZON_FRAMES:
            train = concatenate_samples([samples[(game_id, horizon)] for game_id in train_games])
            test = samples[(test_game, horizon)]
            suite = fit_model_suite(train)
            fitted_suites[(fold, horizon)] = suite
            rows = evaluate_model_suite(test, suite)
            for row in rows:
                row["fold"] = fold
                row["train_games"] = "+".join(train_games)
                row["test_game"] = test_game
            cv_rows.extend(rows)
            if train_games == ("sample-game-1", "sample-game-2") and test_game == "sample-game-3":
                independent_rows.extend(rows)

    ablation_rows: list[dict[str, Any]] = []
    ablations = (
        ("full_phase2", (), False),
        ("without_ball_carrier", ("ball_carrier",), False),
        ("without_threat_opponents", ("threat_opponents",), False),
        ("without_teammate_repulsion", ("teammate_repulsion",), False),
        ("without_goal_and_formation", ("goal_side", "formation_recovery"), False),
        ("without_state_gating", (), True),
    )
    for train_games, test_game in FOLDS:
        train = concatenate_samples([samples[(game_id, 25)] for game_id in train_games])
        test = samples[(test_game, 25)]
        fold = f"train_{'+'.join(train_games)}__test_{test_game}"
        for label, removed, disable_state in ablations:
            suite = fit_ablation_suite(
                train,
                removed,
                disable_state_gating=disable_state,
            )
            row = next(
                item
                for item in evaluate_model_suite(test, suite)
                if item["model"] == "phase2" and item["scope"] == "overall"
            )
            ablation_rows.append(
                {
                    "fold": fold,
                    "train_games": "+".join(train_games),
                    "test_game": test_game,
                    "ablation": label,
                    "removed_terms": "+".join(removed),
                    "state_gating": not disable_state,
                    **row,
                }
            )

    primary_fold = "train_sample-game-1+sample-game-2__test_sample-game-3"
    primary_rows = [
        row
        for row in independent_rows
        if row["scope"] == "overall" and row["horizon_seconds"] == 1.0
    ]
    primary_by_model = {row["model"]: row for row in primary_rows}
    cv_one_second = [
        row
        for row in cv_rows
        if row["scope"] == "overall" and row["horizon_seconds"] == 1.0
    ]
    cv_mean = {
        model: sum(row["position_rmse"] for row in cv_one_second if row["model"] == model)
        / max(1, sum(row["model"] == model for row in cv_one_second))
        for model in sorted({row["model"] for row in cv_one_second})
    }
    independent_pass = (
        primary_by_model["phase2"]["position_rmse"]
        < primary_by_model["constant_velocity"]["position_rmse"]
    )
    cross_validation_pass = cv_mean["phase2"] < cv_mean["constant_velocity"]
    gate_pass = bool(independent_pass and cross_validation_pass)

    main_suite = fitted_suites[(primary_fold, 10)]
    sequence_index: list[dict[str, Any]] = []
    for game_id in GAME_IDS:
        train_games = tuple(value for value in GAME_IDS if value != game_id)
        fold = f"train_{'+'.join(train_games)}__test_{game_id}"
        held_out_suite = fitted_suites[(fold, 10)]
        sequence = build_key_sequence(
            games[game_id],
            events[game_id],
            groups[game_id],
            possessions[game_id],
            held_out_suite["phase2"],
            samples[(game_id, 10)],
            dataset_id=f"metrica-{game_id}",
            force_scales=selected_scales,
        )
        sequence_dir = OUTPUT / "sequences" / game_id
        sequence_dir.mkdir(parents=True, exist_ok=True)
        sequence_path = sequence_dir / "default.json"
        sequence_path.write_text(
            json.dumps(sequence, ensure_ascii=False), encoding="utf-8"
        )
        (sequence_dir / "held_out_model.json").write_text(
            json.dumps(held_out_suite["phase2"], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        plot_key_sequence_frame(sequence, sequence_dir / "default.png")
        sequence_index.append(
            {
                "dataset_id": f"metrica-{game_id}",
                "anchor_frame": sequence["anchor_event"]["frame_id"],
                "shot_count": len(sequence.get("shot_anchors") or []),
                "path": str(sequence_path.relative_to(ROOT)),
            }
        )
        if game_id == "sample-game-3":
            (OUTPUT / "key_sequence.json").write_text(
                json.dumps(sequence, ensure_ascii=False), encoding="utf-8"
            )
            plot_key_sequence_frame(sequence, OUTPUT / "key_sequence.png")

    _write_csv(OUTPUT / "cross_validation.csv", cv_rows)
    _write_csv(OUTPUT / "ablation.csv", ablation_rows)
    phase1 = json.loads((OUTPUT / "phase1.json").read_text(encoding="utf-8"))
    report = {
        "schema_version": 2,
        "source_layer": "metrica_only",
        "scope": "three anonymous Metrica sample games only",
        "data_split": {
            "primary": "train sample-game-1+2, test sample-game-3",
            "cross_validation": [
                {"train": list(train), "test": test} for train, test in FOLDS
            ],
            "random_frame_split_used": False,
        },
        "coordinate_audit": {
            "model_space": "105 x 68 metres",
            "display_space": "120 x 80",
            "grid_resolution": "2 x 2 metres",
            "grid_is_influence_radius": False,
        },
        "games": game_audits,
        "selected_distance_scales_metres": selected_scales,
        "scale_tuning": {
            "source": "training games only",
            "candidates": scale_diagnostics,
        },
        "model": {
            "force_names": list(PHASE2_FORCE_NAMES),
            "states": ["high_press", "mid_low_block", "defensive_transition", "box_defense"],
            "ridge_alpha": 10.0,
            "minimum_state_samples": 250,
            "fallback": "position-group coefficients with explicit reason",
            "primary_phase2_fit": main_suite["phase2"],
        },
        "independent_test_metrics": independent_rows,
        "cross_validation_one_second_mean_rmse": {
            key: round(value, 6) for key, value in cv_mean.items()
        },
        "gate": {
            "rule": "Phase 2 must beat constant velocity on Game 3 and mean leave-one-game-out 1.0 s RMSE",
            "independent_test_pass": independent_pass,
            "cross_validation_pass": cross_validation_pass,
            "gate_pass": gate_pass,
            "status": "passed" if gate_pass else "failed",
        },
        "phase1_preserved": {
            "gate_pass": phase1["validation"]["gate_pass"],
            "statement": "Phase 1 failed every position group and remains a failed historical result.",
        },
        "ablation_rows": len(ablation_rows),
        "key_sequences": sequence_index,
        "key_sequence": {
            "path": "outputs/defensive_forces/key_sequence.json",
            "png": "outputs/defensive_forces/key_sequence.png",
            "frames": sequence["frame_count"],
            "anchor_event": sequence["anchor_event"],
        },
        "limitations": [
            "Results apply only to three anonymized Metrica sample matches.",
            "Position groups are inferred from tracking geometry for anonymous players.",
            "Event-first possession leaves unresolved frames and uses a labelled distance fallback.",
            "Force arrows are model components, not measured physical forces or causal effects.",
            "A passing gate would show only within-sample predictive improvement, not external validity.",
        ],
        "runtime_seconds": round(time.time() - started, 2),
    }
    (OUTPUT / "phase2.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(report["gate"], ensure_ascii=False, indent=2))
    print(f"wrote {OUTPUT / 'phase2.json'} in {report['runtime_seconds']}s")
    return report


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    """Write flat experiment rows with deterministic columns."""
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    fields: list[str] = []
    for row in rows:
        for key in row:
            if key not in fields:
                fields.append(key)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=fields,
            extrasaction="ignore",
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    """CLI entrypoint."""
    run_evaluation()


if __name__ == "__main__":
    main()
