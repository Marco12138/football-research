"""Train and evaluate L0/L1 missing-player position estimates offline."""

from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from typing import Any, Iterable

import numpy as np


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT / "analytics"))

from football_analytics.config import (  # noqa: E402
    POSITION_GROUP_PRIORS,
    ImputationConfig,
    InteractionFieldConfig,
)
from football_analytics.interaction_field.imputation import (  # noqa: E402
    dead_reckon_player,
)
from football_analytics.interaction_field.imputation_eval import (  # noqa: E402
    evaluate_imputation_records,
    imputation_report_markdown,
    mask_detected_players,
    offset_samples_for_mask,
    sample_visible_count,
    visibility_distribution,
)
from football_analytics.interaction_field.role_imputer import (  # noqa: E402
    ball_zone,
    fit_role_imputer,
    position_group,
    predict_role_position,
    tactical_lane,
    write_role_imputer,
)
from football_analytics.providers.coordinates import (  # noqa: E402
    centered_metric_to_pitch,
)
from football_analytics.providers.metrica import MetricaProvider  # noqa: E402


SKILLCORNER_MATCH_IDS = ("1886347", "2013725", "2015213", "2017461")


def run_evaluation(
    *,
    project_root: Path = PROJECT_ROOT,
    config: ImputationConfig | None = None,
) -> dict[str, Any]:
    """Fit L1, compare it with L0, and persist evidence-gated artifacts."""
    settings = config or ImputationConfig()
    settings.validate()
    field_config = InteractionFieldConfig(model_version="v2")
    rng = np.random.default_rng(settings.random_seed)
    distribution = _statsbomb_visibility_distribution(project_root)

    training_samples: list[dict[str, Any]] = []
    validation_examples: list[dict[str, Any]] = []
    training_sources: list[dict[str, Any]] = []
    for match_id in SKILLCORNER_MATCH_IDS:
        source = project_root / "data" / "downloads" / "skillcorner" / match_id
        samples, examples, source_summary = _skillcorner_samples(
            source, distribution, rng, settings, field_config
        )
        training_samples.extend(samples)
        validation_examples.extend(examples)
        training_sources.append(source_summary)

    model = fit_role_imputer(
        training_samples,
        training_sources=training_sources,
        visibility_distribution=distribution,
        config=settings,
    )
    skillcorner_records = _predict_examples(
        validation_examples, model, field_config, settings
    )
    skillcorner_metrics = evaluate_imputation_records(skillcorner_records, settings)

    metrica_examples, metrica_source = _metrica_examples(
        project_root / "data" / "downloads" / "metrica" / "sample-game-1",
        distribution,
        np.random.default_rng(settings.random_seed + 1),
        settings,
        field_config,
    )
    metrica_records = _predict_examples(
        metrica_examples, model, field_config, settings
    )
    metrica_metrics = evaluate_imputation_records(metrica_records, settings)
    generated_at = datetime.now(timezone.utc).isoformat()
    payload = {
        "schema_version": 1,
        "generated_at": generated_at,
        "status": "completed",
        "configuration": settings.to_dict(),
        "visibility_distribution": distribution,
        "training": {
            "sources": training_sources,
            "sample_count": len(training_samples),
            "detected_only": True,
            "profile_count": len(model.get("profiles", {})),
        },
        "skillcorner": skillcorner_metrics,
        "metrica": {
            **metrica_metrics,
            "source": metrica_source,
            "used_for_gate": False,
        },
        "gate_passed": bool(skillcorner_metrics["gate"]["passed"]),
        "limitations": [
            "Imputed positions are tactical plausibility estimates, not recovered truth.",
            "SkillCorner provider-extrapolated positions are excluded from truth.",
            "Metrica position groups are inferred from anonymous average locations and are not used for the gate.",
        ],
    }
    model["validation"] = {
        "gate_passed": payload["gate_passed"],
        "skillcorner": skillcorner_metrics,
        "metrica": metrica_metrics,
        "generated_at": generated_at,
    }

    output_dir = project_root / "outputs" / "imputation"
    output_dir.mkdir(parents=True, exist_ok=True)
    timestamp = generated_at.replace("-", "").replace(":", "").split(".")[0] + "Z"
    report = imputation_report_markdown(payload)
    for path, content in (
        (output_dir / "latest.json", json.dumps(payload, ensure_ascii=False, indent=2)),
        (output_dir / "latest.md", report),
        (output_dir / f"imputation-evaluation-{timestamp}.json", json.dumps(payload, ensure_ascii=False, indent=2)),
        (output_dir / f"imputation-evaluation-{timestamp}.md", report),
    ):
        _write_atomic(path, content)
    if payload["gate_passed"]:
        write_role_imputer(project_root / "var" / "role_imputer.json", model)
    return payload


def _skillcorner_samples(
    source: Path,
    distribution: dict[str, Any],
    rng: np.random.Generator,
    settings: ImputationConfig,
    field_config: InteractionFieldConfig,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    """Stream one SkillCorner match into detected-only train/validation masks."""
    match_id = source.name
    match = json.loads((source / f"{match_id}_match.json").read_text(encoding="utf-8"))
    roster = {
        str(row["id"]): row
        for row in match.get("players", [])
        if row.get("id") is not None
    }
    team_names = {
        str(match["home_team"]["id"]): match["home_team"].get("name"),
        str(match["away_team"]["id"]): match["away_team"].get("name"),
    }
    pitch_length = float(match.get("pitch_length") or 105)
    pitch_width = float(match.get("pitch_width") or 68)
    home_directions = list(match.get("home_team_side") or ["left_to_right", "right_to_left"])
    training: list[dict[str, Any]] = []
    validation: list[dict[str, Any]] = []
    histories: dict[str, list[dict[str, Any]]] = defaultdict(list)
    sampled_frames = 0
    usable_frames = 0
    truth_observations = 0
    tracking_path = source / f"{match_id}_tracking_extrapolated.jsonl"
    with tracking_path.open("r", encoding="utf-8") as handle:
        for raw_index, line in enumerate(handle):
            if raw_index % settings.sample_stride_frames != 0:
                continue
            frame = json.loads(line)
            period = int(frame.get("period") or 0)
            if period not in (1, 2):
                continue
            sampled_frames += 1
            players = []
            for row in frame.get("player_data") or []:
                if not bool(row.get("is_detected")):
                    continue
                player_id = str(row.get("player_id"))
                roster_row = roster.get(player_id)
                if roster_row is None:
                    continue
                role = roster_row.get("player_role") or {}
                group = position_group(role.get("name"), role.get("position_group"))
                if group is None:
                    continue
                x, y = centered_metric_to_pitch(
                    float(row["x"]), float(row["y"]), pitch_length, pitch_width
                )
                team = team_names.get(str(roster_row.get("team_id")))
                players.append(
                    {
                        "match_id": match_id,
                        "frame_id": str(frame.get("frame")),
                        "player_id": player_id,
                        "player_name": roster_row.get("short_name"),
                        "team": team,
                        "x": x,
                        "y": y,
                        "position_name": role.get("name"),
                        "position_group": group,
                        "tactical_lane": tactical_lane(role.get("name")),
                    }
                )
            if len(players) < settings.min_visible_players + 1:
                continue
            target = sample_visible_count(rng, distribution)
            polygon = _skillcorner_polygon(frame, pitch_length, pitch_width)
            visible, hidden = mask_detected_players(
                players, target, camera_polygon=polygon, rng=rng
            )
            team_counts = defaultdict(int)
            for row in visible:
                team_counts[str(row.get("team"))] += 1
            if len(team_counts) < 2 or min(team_counts.values()) < settings.min_team_visible:
                continue
            usable_frames += 1
            truth_observations += len(hidden)
            timestamp = _timestamp_seconds(frame.get("timestamp"))
            ball = _skillcorner_ball(frame, pitch_length, pitch_width)
            directions = _attack_directions(match, period, home_directions)
            zones = {team: ball_zone(ball, direction) for team, direction in directions.items()}
            is_validation = usable_frames % settings.validation_modulus == settings.validation_remainder
            offsets = offset_samples_for_mask(
                visible,
                hidden,
                ball_zone_by_team=zones,
                ball_by_team={team: ball for team in directions},
                attack_direction_by_team=directions,
            )
            if not is_validation:
                training.extend(offsets)
            for player in hidden:
                prior = POSITION_GROUP_PRIORS[player["position_group"]]
                l0 = dead_reckon_player(
                    player,
                    histories[player["player_id"]],
                    target_timestamp=timestamp,
                    target_period=period,
                    effective_speed=prior["effective_speed"],
                    field_config=field_config,
                    imputation_config=settings,
                )
                if is_validation:
                    validation.append(
                        {
                            **player,
                            "truth_x": player["x"],
                            "truth_y": player["y"],
                            "visible_team_players": [
                                dict(row) for row in visible if row.get("team") == player.get("team")
                            ],
                            "ball": ball,
                            "attack_direction": directions.get(str(player.get("team")), 1),
                            "l0": l0,
                        }
                    )
            for player in visible:
                history = histories[player["player_id"]]
                history.append(
                    {
                        "timestamp": timestamp,
                        "period": period,
                        "x": player["x"],
                        "y": player["y"],
                    }
                )
                del history[:-2]
    return training, validation, {
        "dataset_id": f"skillcorner-match-{match_id}",
        "match_id": match_id,
        "provider": "SkillCorner Open Data",
        "sampled_frames": sampled_frames,
        "usable_mask_frames": usable_frames,
        "detected_truth_observations": truth_observations,
        "raw_tracking_committed": False,
    }


def _metrica_examples(
    source: Path,
    distribution: dict[str, Any],
    rng: np.random.Generator,
    settings: ImputationConfig,
    field_config: InteractionFieldConfig,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Create a bounded cross-dataset mask set from Metrica sample game 1."""
    sequence = MetricaProvider().load_tracking(source, max_frames=12000)
    roles, directions = _infer_metrica_roles(sequence.frames)
    histories: dict[str, list[dict[str, Any]]] = defaultdict(list)
    examples: list[dict[str, Any]] = []
    sampled_frames = 0
    for frame_index, frame in enumerate(sequence.frames):
        if frame_index % max(1, settings.sample_stride_frames * 2) != 0:
            continue
        players = []
        for player in frame.players:
            role = roles.get((frame.period, str(player.player_id)))
            if role is None or not player.position_valid:
                continue
            players.append(
                {
                    "match_id": "metrica-sample-game-1",
                    "frame_id": frame.frame_id,
                    "player_id": str(player.player_id),
                    "player_name": None,
                    "team": player.team_name,
                    "x": float(player.x),
                    "y": float(player.y),
                    "position_name": role["position_name"],
                    "position_group": role["position_group"],
                    "tactical_lane": role["tactical_lane"],
                }
            )
        if len(players) < 20:
            continue
        target = sample_visible_count(rng, distribution)
        visible, hidden = mask_detected_players(
            players, target, camera_polygon=None, rng=rng
        )
        team_counts = CounterLike(row.get("team") for row in visible)
        if len(team_counts) < 2 or min(team_counts.values()) < settings.min_team_visible:
            continue
        sampled_frames += 1
        ball = frame.ball.to_dict() if frame.ball and frame.ball.position_valid else None
        for player in hidden:
            prior = POSITION_GROUP_PRIORS[player["position_group"]]
            l0 = dead_reckon_player(
                player,
                histories[player["player_id"]],
                target_timestamp=float(frame.timestamp),
                target_period=frame.period,
                effective_speed=prior["effective_speed"],
                field_config=field_config,
                imputation_config=settings,
            )
            examples.append(
                {
                    **player,
                    "truth_x": player["x"],
                    "truth_y": player["y"],
                    "visible_team_players": [
                        dict(row) for row in visible if row.get("team") == player.get("team")
                    ],
                    "ball": ball,
                    "attack_direction": directions.get((frame.period, str(player.get("team"))), 1),
                    "l0": l0,
                }
            )
        for player in visible:
            history = histories[player["player_id"]]
            history.append(
                {
                    "timestamp": float(frame.timestamp),
                    "period": frame.period,
                    "x": player["x"],
                    "y": player["y"],
                }
            )
            del history[:-2]
    return examples, {
        "dataset_id": "metrica-sample-game-1",
        "provider": "Metrica Sports Sample Data",
        "loaded_frames": len(sequence.frames),
        "usable_mask_frames": sampled_frames,
        "position_group_evidence": "inferred from anonymous period-average formation ranks",
    }


def _predict_examples(
    examples: Iterable[dict[str, Any]],
    model: dict[str, Any],
    field_config: InteractionFieldConfig,
    settings: ImputationConfig,
) -> list[dict[str, Any]]:
    """Apply the L1 evidence policy and retain role-only diagnostics.

    A recent causal observation remains stronger evidence than a tactical
    prior. The role model is selected when that reference is missing or stale;
    this deterministic policy is evaluated as the deployable L1 pipeline.
    """
    output = []
    for example in examples:
        prediction = predict_role_position(
            model,
            example["visible_team_players"],
            position_name=example.get("position_name"),
            ball=example.get("ball"),
            attack_direction=int(example.get("attack_direction") or 1),
            field_config=field_config,
        )
        l0 = example.get("l0")
        recent_reference = bool(
            isinstance(l0, dict)
            and float(l0.get("reference_frame_gap_seconds") or 0)
            <= settings.recent_reference_cutoff_seconds
        )
        selected = dict(l0) if recent_reference else prediction
        if isinstance(selected, dict):
            selected = {
                **selected,
                "l1_selection": (
                    "recent_detected_reference"
                    if recent_reference
                    else "tactical_role_model"
                ),
            }
        output.append(
            {
                **example,
                "l1_role_only": prediction,
                "l1": selected,
            }
        )
    return output


def _statsbomb_visibility_distribution(project_root: Path) -> dict[str, Any]:
    """Read the local StatsBomb360 sample distribution without network access."""
    path = project_root / "var" / "sample_cache" / "three-sixty.json"
    rows = json.loads(path.read_text(encoding="utf-8"))
    return visibility_distribution(len(row.get("freeze_frame") or []) for row in rows)


def _skillcorner_polygon(
    frame: dict[str, Any], pitch_length: float, pitch_width: float
) -> list[tuple[float, float]]:
    """Convert the documented broadcast camera footprint to 120x80 points."""
    corners = frame.get("image_corners_projection") or {}
    output = []
    for prefix in ("top_left", "bottom_left", "bottom_right", "top_right"):
        x = corners.get(f"x_{prefix}")
        y = corners.get(f"y_{prefix}")
        if x is None or y is None:
            return []
        output.append(centered_metric_to_pitch(float(x), float(y), pitch_length, pitch_width))
    return output


def _skillcorner_ball(
    frame: dict[str, Any], pitch_length: float, pitch_width: float
) -> dict[str, float] | None:
    """Return only a provider-detected ball anchor."""
    ball = frame.get("ball_data") or {}
    if not bool(ball.get("is_detected")) or ball.get("x") is None or ball.get("y") is None:
        return None
    x, y = centered_metric_to_pitch(float(ball["x"]), float(ball["y"]), pitch_length, pitch_width)
    return {"x": x, "y": y}


def _attack_directions(
    match: dict[str, Any], period: int, home_directions: list[str]
) -> dict[str, int]:
    """Return provider-declared home direction and the opposite away direction."""
    home = match.get("home_team") or {}
    away = match.get("away_team") or {}
    label = home_directions[min(max(period - 1, 0), len(home_directions) - 1)]
    home_direction = 1 if label == "left_to_right" else -1
    return {
        str(home.get("name")): home_direction,
        str(away.get("name")): -home_direction,
    }


def _infer_metrica_roles(frames) -> tuple[dict[tuple[int, str], dict[str, str]], dict[tuple[int, str], int]]:
    """Infer anonymous position groups from period-average oriented locations."""
    positions: dict[tuple[int, str, str], list[tuple[float, float]]] = defaultdict(list)
    for frame in frames:
        for player in frame.players:
            if player.position_valid and player.team_name:
                positions[(frame.period, str(player.team_name), str(player.player_id))].append((float(player.x), float(player.y)))
    roles: dict[tuple[int, str], dict[str, str]] = {}
    directions: dict[tuple[int, str], int] = {}
    team_periods = sorted({(key[0], key[1]) for key in positions})
    for period, team in team_periods:
        means = []
        for (row_period, row_team, player_id), values in positions.items():
            if row_period == period and row_team == team and values:
                means.append((player_id, float(np.mean([v[0] for v in values])), float(np.mean([v[1] for v in values]))))
        if not means:
            continue
        keeper = max(means, key=lambda row: abs(row[1] - 60.0))
        direction = 1 if keeper[1] < 60 else -1
        directions[(period, team)] = direction
        oriented = sorted(
            [(pid, x if direction > 0 else 120 - x, y if direction > 0 else 80 - y) for pid, x, y in means],
            key=lambda row: (row[1], row[0]),
        )
        for index, (player_id, _, y) in enumerate(oriented):
            if player_id == keeper[0]:
                group, name = "goalkeeper", "Goalkeeper"
            elif index <= 4:
                group = "fullback" if abs(y - 40) > 14 else "center_back"
                name = "Left Back" if y < 40 else "Right Back" if group == "fullback" else "Center Back"
            elif index <= 8:
                group = "winger" if abs(y - 40) > 15 else "midfielder"
                name = "Left Wing" if y < 40 else "Right Wing" if group == "winger" else "Center Midfield"
            else:
                group, name = "forward", "Center Forward"
            roles[(period, player_id)] = {
                "position_group": group,
                "position_name": name,
                "tactical_lane": tactical_lane(name),
            }
    return roles, directions


def _timestamp_seconds(value: Any) -> float:
    """Convert provider HH:MM:SS timestamps to seconds within a period."""
    if isinstance(value, (int, float)):
        return float(value)
    hours, minutes, seconds = str(value).split(":")
    return int(hours) * 3600 + int(minutes) * 60 + float(seconds)


def CounterLike(values: Iterable[Any]) -> dict[str, int]:
    """Return a tiny dependency-free count mapping for optional team labels."""
    counts: dict[str, int] = defaultdict(int)
    for value in values:
        if value is not None:
            counts[str(value)] += 1
    return dict(counts)


def _write_atomic(path: Path, content: str) -> None:
    """Write one evaluation artifact atomically."""
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(content, encoding="utf-8")
    temporary.replace(path)


def main() -> None:
    """Run the local offline imputation evaluation."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--stride", type=int, default=10)
    args = parser.parse_args()
    payload = run_evaluation(config=ImputationConfig(sample_stride_frames=args.stride))
    print(json.dumps({
        "gate_passed": payload["gate_passed"],
        "skillcorner": payload["skillcorner"]["overall"],
        "metrica": payload["metrica"]["overall"],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
