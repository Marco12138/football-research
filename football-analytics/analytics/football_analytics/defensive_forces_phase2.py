"""Phase-2 defensive interaction forces for the three Metrica samples.

All model geometry in this module is expressed in real metres on Metrica's
105 x 68 pitch.  Conversion to the project's 120 x 80 display convention is
performed only by :func:`to_display_point` when building public payloads.

The model is deliberately low capacity: six interpretable vector components
are combined by ridge regression per position group and defensive state.
It is an experimental description of three anonymous sample matches, not a
validated professional player-evaluation standard.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

import numpy as np
import pandas as pd

from .defensive_forces import (
    DISPLAY_PITCH_LENGTH,
    DISPLAY_PITCH_WIDTH,
    DT,
    FPS,
    FORCE_NAMES as PHASE1_FORCE_NAMES,
    PITCH_LENGTH,
    PITCH_WIDTH,
    POSITION_GROUPS,
    SMOOTH_WINDOW,
    GameArrays,
    _decay,
    _unit,
    derive_causal_velocities,
    derive_velocities,
    force_features,
)
from .providers import build_default_registry


PHASE2_FORCE_NAMES = (
    "damping",
    "ball_carrier",
    "threat_opponents",
    "teammate_repulsion",
    "goal_side",
    "formation_recovery",
)
DEFENSIVE_STATES = (
    "high_press",
    "mid_low_block",
    "defensive_transition",
    "box_defense",
)
HORIZON_FRAMES = (5, 10, 25)
MIN_STATE_SAMPLES = 250
TRANSITION_WINDOW_FRAMES = 75

DEFAULT_SCALES = {
    "ball": 12.0,
    "opponent": 9.0,
    "teammate": 3.5,
    "goal": 12.0,
    "formation": 18.0,
}
SCALE_CANDIDATES = (
    {"ball": 8.0, "opponent": 6.0, "teammate": 2.5, "goal": 8.0, "formation": 12.0},
    DEFAULT_SCALES,
    {"ball": 18.0, "opponent": 13.0, "teammate": 5.0, "goal": 18.0, "formation": 25.0},
)

ROLE_DEPTH = {
    "center_back": 0.20,
    "fullback": 0.28,
    "midfielder": 0.44,
    "winger": 0.60,
    "forward": 0.66,
}


@dataclass(frozen=True)
class PossessionResult:
    """Event-first possession labels plus explicit source-quality evidence."""

    team: np.ndarray
    source: np.ndarray
    audit: dict[str, Any]


@dataclass(frozen=True)
class Phase2Samples:
    """Vectorized prediction samples for one game and horizon."""

    game_id: str
    horizon_frames: int
    frame_indices: np.ndarray
    player_indices: np.ndarray
    player_ids: np.ndarray
    groups: np.ndarray
    states: np.ndarray
    possession_sources: np.ndarray
    positions: np.ndarray
    velocities: np.ndarray
    true_positions: np.ndarray
    target_dv: np.ndarray
    phase1_features: np.ndarray
    phase2_features: np.ndarray
    ball_features: np.ndarray
    nearest_opponent_features: np.ndarray
    duration_seconds: float | None = None
    velocity_source: str = "legacy_centered"
    target_observed: np.ndarray = field(
        default_factory=lambda: np.empty(0, dtype=bool)
    )
    scene_observed_ratio: np.ndarray = field(
        default_factory=lambda: np.empty(0, dtype=float)
    )

    @property
    def size(self) -> int:
        """Return sample count."""
        return int(self.frame_indices.size)

    @property
    def prediction_duration(self) -> float:
        """Return explicit source duration or the legacy 25 Hz duration."""
        if self.duration_seconds is not None:
            return float(self.duration_seconds)
        return self.horizon_frames * DT


def load_metrica_events(root: str | Path) -> pd.DataFrame:
    """Load synchronized native events through the existing Metrica adapter."""
    provider = build_default_registry().get("metrica")
    events = provider.load_events(Path(root)).copy()
    required = {"Team", "Type", "Period", "Start Frame", "End Frame"}
    missing = sorted(required - set(events.columns))
    if missing:
        raise ValueError(f"Metrica events missing required columns: {missing}")
    for column in ("Start Frame", "End Frame", "Period"):
        events[column] = pd.to_numeric(events[column], errors="coerce")
    return events.sort_values(
        ["Period", "Start Frame", "End Frame"], kind="stable"
    ).reset_index(drop=True)


def infer_possession_event_first(
    game: GameArrays,
    events: pd.DataFrame,
    *,
    fallback_radius_metres: float = 2.5,
) -> PossessionResult:
    """Infer possession from synchronized events, then strict distance fallback.

    PASS, CARRY, RECOVERY, SHOT and SET PIECE identify the event team during
    their documented interval. BALL LOST identifies the losing team only over
    its documented action interval; the following unlabelled frames remain
    unknown unless a later event or strict distance fallback resolves them.
    """
    n = len(game.frame)
    event_team = np.full(n, None, dtype=object)
    event_rule = np.full(n, None, dtype=object)
    frame_lookup = {
        (int(period), int(frame)): index
        for index, (period, frame) in enumerate(zip(game.period, game.frame))
    }
    strong_types = {"PASS", "CARRY", "RECOVERY", "SHOT", "SET PIECE"}
    losing_types = {"BALL LOST"}
    unsupported_rows = 0
    for _, row in events.iterrows():
        try:
            period = int(row["Period"])
            start_frame = int(row["Start Frame"])
        except (TypeError, ValueError):
            unsupported_rows += 1
            continue
        end_value = row.get("End Frame")
        end_frame = start_frame if pd.isna(end_value) else int(end_value)
        start = frame_lookup.get((period, start_frame))
        end = frame_lookup.get((period, end_frame))
        if start is None:
            unsupported_rows += 1
            continue
        if end is None or end < start:
            end = start
        event_type = str(row.get("Type") or "").strip().upper()
        team = _normalize_team(row.get("Team"))
        if team is None:
            unsupported_rows += 1
            continue
        if event_type in strong_types:
            event_team[start : end + 1] = team
            event_rule[start : end + 1] = event_type.lower().replace(" ", "_")
        elif event_type in losing_types:
            event_team[start : end + 1] = team
            event_rule[start : end + 1] = "ball_lost_interval"

    distance_team, distance_decided = _distance_possession(
        game, fallback_radius_metres
    )
    both = (event_team != None) & distance_decided  # noqa: E711
    agreement = int(np.sum(event_team[both] == distance_team[both]))
    disagreement = int(np.sum(event_team[both] != distance_team[both]))

    possession = event_team.copy()
    source = np.where(event_team != None, "event_rule", "unknown").astype(object)  # noqa: E711
    fallback = (possession == None) & distance_decided  # noqa: E711
    possession[fallback] = distance_team[fallback]
    source[fallback] = "distance_fallback"
    decided = possession != None  # noqa: E711
    audit = {
        "event_rule_frames": int(np.sum(event_team != None)),  # noqa: E711
        "distance_fallback_frames": int(np.sum(fallback)),
        "unresolved_frames": int(np.sum(~decided)),
        "event_distance_comparable_frames": int(np.sum(both)),
        "event_distance_agreement_frames": agreement,
        "event_distance_disagreement_frames": disagreement,
        "event_distance_agreement_rate": (
            round(agreement / int(np.sum(both)), 6) if np.sum(both) else None
        ),
        "fallback_rate": round(float(np.mean(fallback)), 6),
        "unresolved_rate": round(float(np.mean(~decided)), 6),
        "unsupported_event_rows": unsupported_rows,
        "fallback_radius_metres": fallback_radius_metres,
        "rule_order": "synchronized Metrica event interval, then nearest player <= radius",
    }
    return PossessionResult(possession, source, audit)


def defending_goal_sides(
    game: GameArrays,
    groups: Mapping[str, str],
) -> dict[tuple[str, int], float]:
    """Return each team's defended goal x-coordinate for each half."""
    output: dict[tuple[str, int], float] = {}
    for team in sorted(set(game.teams)):
        keepers = [
            index
            for index, player_id in enumerate(game.player_ids)
            if game.teams[index] == team and groups.get(player_id) == "goalkeeper"
        ]
        for period in sorted(set(game.period.tolist())):
            if keepers:
                values = game.xy[game.period == period, keepers[0], 0]
                values = values[np.isfinite(values)]
            else:
                values = np.array([], dtype=float)
            if values.size:
                output[(team, int(period))] = (
                    0.0 if float(np.median(values)) < PITCH_LENGTH / 2 else PITCH_LENGTH
                )
    return output


def classify_defensive_state(
    ball: np.ndarray,
    own_goal_x: float,
    frame_index: int,
    last_turnover_frame: int | None,
    transition_window_frames: int = TRANSITION_WINDOW_FRAMES,
) -> str:
    """Classify one defensive frame with explicit metre-space rules."""
    if last_turnover_frame is not None and frame_index - last_turnover_frame <= transition_window_frames:
        return "defensive_transition"
    oriented_ball_x = float(ball[0]) if own_goal_x == 0 else PITCH_LENGTH - float(ball[0])
    if oriented_ball_x <= 22.0:
        return "box_defense"
    if oriented_ball_x >= 68.0:
        return "high_press"
    return "mid_low_block"


def phase2_force_features(
    pos: np.ndarray,
    vel: np.ndarray,
    group: str,
    teammates: np.ndarray,
    opponents: np.ndarray,
    ball: np.ndarray,
    own_goal_x: float,
    scales: Mapping[str, float] | None = None,
) -> tuple[np.ndarray, dict[str, Any]] | None:
    """Compute six continuous-decay force components for one defender."""
    scales = scales or DEFAULT_SCALES
    if not (_finite_point(pos) and _finite_point(vel) and _finite_point(ball)):
        return None
    mates = teammates[np.isfinite(teammates[:, 0])]
    opp = opponents[np.isfinite(opponents[:, 0])]
    if not len(opp):
        return None
    own_goal = np.array([own_goal_x, PITCH_WIDTH / 2.0])

    damping = -vel
    ball_vector = ball - pos
    ball_force = _unit(ball_vector) * _decay(float(np.linalg.norm(ball_vector)), float(scales["ball"]))
    possessor_index = int(np.argmin(np.linalg.norm(opp - ball, axis=1)))
    possessor_vector = opp[possessor_index] - pos
    carrier_force = _unit(possessor_vector) * _decay(float(np.linalg.norm(possessor_vector)), float(scales["ball"]))
    ball_carrier = 0.6 * ball_force + 0.4 * carrier_force

    threat_rows: list[tuple[float, int, float]] = []
    for index, opponent in enumerate(opp):
        defender_distance = float(np.linalg.norm(opponent - pos))
        ball_distance = float(np.linalg.norm(opponent - ball))
        goal_distance = float(np.linalg.norm(opponent - own_goal))
        arrival = 1.0 / (0.4 + defender_distance / 6.0)
        score = _decay(defender_distance, float(scales["opponent"])) * (
            0.35
            + 0.20 * _decay(ball_distance, 15.0)
            + 0.20 * _decay(goal_distance, 30.0)
            + 0.15 * min(arrival / 2.5, 1.0)
            + 0.10 * (1.0 if goal_distance < np.linalg.norm(pos - own_goal) else 0.0)
        )
        threat_rows.append((float(score), index, defender_distance))
    selected = sorted(threat_rows, key=lambda item: (-item[0], item[1]))[:3]
    weight_sum = sum(item[0] for item in selected) or 1.0
    threat_force = np.zeros(2)
    for score, index, distance in selected:
        threat_force += (
            score / weight_sum
            * _unit(opp[index] - pos)
            * _decay(distance, float(scales["opponent"]))
        )

    repulsion = np.zeros(2)
    for mate in mates:
        distance = float(np.linalg.norm(mate - pos))
        if distance <= 1e-3:
            continue
        repulsion += _unit(pos - mate) * _decay(distance, float(scales["teammate"])) ** 2
    if len(mates) > 1:
        repulsion /= min(len(mates) - 1, 3)

    danger = opp[selected[0][1]]
    cover_target = own_goal + 0.62 * (danger - own_goal)
    goal_side = _unit(cover_target - pos) * _decay(
        float(np.linalg.norm(cover_target - pos)), float(scales["goal"])
    )

    depth = ROLE_DEPTH.get(group, 0.42)
    target_x = depth * PITCH_LENGTH if own_goal_x == 0 else (1.0 - depth) * PITCH_LENGTH
    team_y = float(np.median(mates[:, 1])) if len(mates) else PITCH_WIDTH / 2
    formation_target = np.array([target_x, team_y])
    formation = _unit(formation_target - pos) * _decay(
        float(np.linalg.norm(formation_target - pos)), float(scales["formation"])
    )
    block = np.stack(
        [damping, ball_carrier, threat_force, repulsion, goal_side, formation],
        axis=0,
    )
    return block, {
        "top_opponent_indices": [int(item[1]) for item in selected],
        "top_opponent_weights": [round(float(item[0] / weight_sum), 6) for item in selected],
        "possessor_index": possessor_index,
    }


def build_phase2_samples(
    game: GameArrays,
    groups: Mapping[str, str],
    possession: PossessionResult,
    *,
    horizon_frames: int,
    step: int = 25,
    scales: Mapping[str, float] | None = None,
    frame_indices: Sequence[int] | None = None,
    velocity_mode: str = "legacy_centered",
    velocity_history_seconds: float = 0.2,
    velocity_max_speed: float = 12.0,
    velocity_override: np.ndarray | None = None,
    goal_sides: Mapping[tuple[str, int], float] | None = None,
    eligible_frame_mask: np.ndarray | None = None,
) -> Phase2Samples:
    """Build within-game samples with an explicit velocity evidence mode.

    ``legacy_centered`` preserves the published Phase-2 experiment. The new
    ``causal_history`` mode estimates velocity from positions at or before the
    anchor frame only and is required for like-for-like online comparisons.
    """
    if horizon_frames <= 0:
        raise ValueError("horizon_frames must be positive")
    if velocity_override is not None:
        vel = np.asarray(velocity_override, dtype=float)
        if vel.shape != game.xy.shape:
            raise ValueError("velocity_override must match game.xy")
    elif velocity_mode == "legacy_centered":
        smoothing_seconds = SMOOTH_WINDOW / FPS
        smoothing_frames = max(1, int(round(smoothing_seconds * game.fps)))
        vel = derive_velocities(game.xy, window=smoothing_frames, fps=game.fps)
    elif velocity_mode == "causal_history":
        vel = derive_causal_velocities(
            game.xy,
            game.timestamp,
            game.period,
            history_seconds=velocity_history_seconds,
            max_speed=velocity_max_speed,
        )
    else:
        raise ValueError(
            "velocity_mode must be 'legacy_centered' or 'causal_history'"
        )
    goals = (
        dict(goal_sides)
        if goal_sides is not None
        else defending_goal_sides(game, groups)
    )
    if eligible_frame_mask is not None:
        eligible = np.asarray(eligible_frame_mask, dtype=bool)
        if eligible.shape != (len(game.frame),):
            raise ValueError("eligible_frame_mask must match the frame axis")
    else:
        eligible = np.ones(len(game.frame), dtype=bool)
    last_change = _last_possession_changes(possession.team)
    rows: dict[str, list[Any]] = {
        key: []
        for key in (
            "frame", "player_index", "player", "group", "state", "source",
            "position", "velocity", "truth", "target_dv", "phase1", "phase2",
            "ball", "nearest",
        )
    }
    candidate_frames: Iterable[int] = (
        frame_indices
        if frame_indices is not None
        else range(0, len(game.frame) - horizon_frames, step)
    )
    for frame_index in candidate_frames:
        frame_index = int(frame_index)
        if frame_index < 0 or frame_index + horizon_frames >= len(game.frame):
            continue
        if not eligible[frame_index] or not eligible[frame_index + horizon_frames]:
            continue
        if game.period[frame_index] != game.period[frame_index + horizon_frames]:
            continue
        possessing = possession.team[frame_index]
        if possessing not in {"Home", "Away"} or not _finite_point(game.ball[frame_index]):
            continue
        defending = "Away" if possessing == "Home" else "Home"
        own_goal_x = goals.get((defending, int(game.period[frame_index])))
        if own_goal_x is None:
            continue
        state = classify_defensive_state(
            game.ball[frame_index],
            own_goal_x,
            frame_index,
            last_change[frame_index],
            max(1, int(round(3.0 * game.fps))),
        )
        team_mask = game.team_mask(defending)
        opponent_mask = ~team_mask
        for player_index, player_id in enumerate(game.player_ids):
            group = groups.get(player_id)
            if game.teams[player_index] != defending or group not in POSITION_GROUPS:
                continue
            pos = game.xy[frame_index, player_index]
            truth = game.xy[frame_index + horizon_frames, player_index]
            velocity = vel[frame_index, player_index]
            if not (_finite_point(pos) and _finite_point(truth) and _finite_point(velocity)):
                continue
            phase2 = phase2_force_features(
                pos,
                velocity,
                group,
                game.xy[frame_index, team_mask],
                game.xy[frame_index, opponent_mask],
                game.ball[frame_index],
                own_goal_x,
                scales,
            )
            phase1 = _phase1_features_for_goal(
                pos,
                velocity,
                game.xy[frame_index, team_mask],
                game.xy[frame_index, opponent_mask],
                game.ball[frame_index],
                own_goal_x,
            )
            if phase2 is None or phase1 is None:
                continue
            phase1_block = phase1.reshape(len(PHASE1_FORCE_NAMES), 2)
            duration = horizon_frames / game.fps
            target_dv = (truth - pos) / duration - velocity
            rows["frame"].append(frame_index)
            rows["player_index"].append(player_index)
            rows["player"].append(player_id)
            rows["group"].append(group)
            rows["state"].append(state)
            rows["source"].append(possession.source[frame_index])
            rows["position"].append(pos)
            rows["velocity"].append(velocity)
            rows["truth"].append(truth)
            rows["target_dv"].append(target_dv)
            rows["phase1"].append(phase1_block)
            rows["phase2"].append(phase2[0])
            rows["ball"].append(phase2[0][1])
            rows["nearest"].append(phase1_block[2])
            if game.observed_mask is None:
                rows.setdefault("target_observed", []).append(True)
                rows.setdefault("scene_observed_ratio", []).append(1.0)
            else:
                rows.setdefault("target_observed", []).append(
                    bool(
                        game.observed_mask[frame_index, player_index]
                        and game.observed_mask[frame_index + horizon_frames, player_index]
                    )
                )
                visible = np.isfinite(game.xy[frame_index, :, 0])
                denominator = int(np.sum(visible))
                observed = game.observed_mask[frame_index] & visible
                rows.setdefault("scene_observed_ratio", []).append(
                    float(np.sum(observed) / denominator) if denominator else 0.0
                )
    return Phase2Samples(
        game_id=game.game_id,
        horizon_frames=horizon_frames,
        duration_seconds=horizon_frames / game.fps,
        velocity_source=velocity_mode,
        frame_indices=np.asarray(rows["frame"], dtype=int),
        player_indices=np.asarray(rows["player_index"], dtype=int),
        player_ids=np.asarray(rows["player"], dtype=object),
        groups=np.asarray(rows["group"], dtype=object),
        states=np.asarray(rows["state"], dtype=object),
        possession_sources=np.asarray(rows["source"], dtype=object),
        positions=np.asarray(rows["position"], dtype=float).reshape(-1, 2),
        velocities=np.asarray(rows["velocity"], dtype=float).reshape(-1, 2),
        true_positions=np.asarray(rows["truth"], dtype=float).reshape(-1, 2),
        target_dv=np.asarray(rows["target_dv"], dtype=float).reshape(-1, 2),
        phase1_features=np.asarray(rows["phase1"], dtype=float).reshape(-1, len(PHASE1_FORCE_NAMES), 2),
        phase2_features=np.asarray(rows["phase2"], dtype=float).reshape(-1, len(PHASE2_FORCE_NAMES), 2),
        ball_features=np.asarray(rows["ball"], dtype=float).reshape(-1, 2),
        nearest_opponent_features=np.asarray(rows["nearest"], dtype=float).reshape(-1, 2),
        target_observed=np.asarray(rows.get("target_observed", []), dtype=bool),
        scene_observed_ratio=np.asarray(rows.get("scene_observed_ratio", []), dtype=float),
    )


def concatenate_samples(samples: Sequence[Phase2Samples]) -> Phase2Samples:
    """Concatenate full-match training samples without mixing frame identity."""
    if not samples:
        raise ValueError("At least one sample set is required")
    horizon = samples[0].horizon_frames
    if any(item.horizon_frames != horizon for item in samples):
        raise ValueError("Cannot combine different horizons")
    duration = samples[0].prediction_duration
    if any(abs(item.prediction_duration - duration) > 1e-9 for item in samples):
        raise ValueError("Cannot combine samples with different prediction durations")
    velocity_source = samples[0].velocity_source
    if any(item.velocity_source != velocity_source for item in samples):
        raise ValueError("Cannot combine samples with different velocity sources")
    concatenate = lambda name: np.concatenate([getattr(item, name) for item in samples], axis=0)
    return Phase2Samples(
        game_id="+".join(item.game_id for item in samples),
        horizon_frames=horizon,
        duration_seconds=duration,
        velocity_source=velocity_source,
        frame_indices=concatenate("frame_indices"),
        player_indices=concatenate("player_indices"),
        player_ids=concatenate("player_ids"),
        groups=concatenate("groups"),
        states=concatenate("states"),
        possession_sources=concatenate("possession_sources"),
        positions=concatenate("positions"),
        velocities=concatenate("velocities"),
        true_positions=concatenate("true_positions"),
        target_dv=concatenate("target_dv"),
        phase1_features=concatenate("phase1_features"),
        phase2_features=concatenate("phase2_features"),
        ball_features=concatenate("ball_features"),
        nearest_opponent_features=concatenate("nearest_opponent_features"),
        target_observed=concatenate("target_observed"),
        scene_observed_ratio=concatenate("scene_observed_ratio"),
    )


def subset_samples(samples: Phase2Samples, mask: np.ndarray) -> Phase2Samples:
    """Return a deterministic row subset while preserving sample provenance."""
    selected = np.asarray(mask, dtype=bool)
    if selected.shape != (samples.size,):
        raise ValueError("Sample mask must match the number of rows")
    return Phase2Samples(
        game_id=samples.game_id,
        horizon_frames=samples.horizon_frames,
        duration_seconds=samples.duration_seconds,
        velocity_source=samples.velocity_source,
        frame_indices=samples.frame_indices[selected],
        player_indices=samples.player_indices[selected],
        player_ids=samples.player_ids[selected],
        groups=samples.groups[selected],
        states=samples.states[selected],
        possession_sources=samples.possession_sources[selected],
        positions=samples.positions[selected],
        velocities=samples.velocities[selected],
        true_positions=samples.true_positions[selected],
        target_dv=samples.target_dv[selected],
        phase1_features=samples.phase1_features[selected],
        phase2_features=samples.phase2_features[selected],
        ball_features=samples.ball_features[selected],
        nearest_opponent_features=samples.nearest_opponent_features[selected],
        target_observed=samples.target_observed[selected],
        scene_observed_ratio=samples.scene_observed_ratio[selected],
    )


def fit_model_suite(
    samples: Phase2Samples,
    *,
    alpha: float = 10.0,
    min_state_samples: int = MIN_STATE_SAMPLES,
) -> dict[str, Any]:
    """Fit four learned baselines plus the Phase-2 gated model on training games."""
    return {
        "ball_attraction": _fit_variant(samples, samples.ball_features[:, None, :], alpha, False, ("ball",), min_state_samples),
        "nearest_opponent": _fit_variant(samples, samples.nearest_opponent_features[:, None, :], alpha, False, ("opponent",), min_state_samples),
        "phase1": _fit_variant(samples, samples.phase1_features, alpha, False, tuple(PHASE1_FORCE_NAMES), min_state_samples),
        "phase2": _fit_variant(samples, samples.phase2_features, alpha, True, PHASE2_FORCE_NAMES, min_state_samples),
        "metadata": {
            "train_games": samples.game_id.split("+"),
            "horizon_frames": samples.horizon_frames,
            "alpha": alpha,
            "min_state_samples": min_state_samples,
            "coordinate_space": "105x68_metres",
            "velocity_source": samples.velocity_source,
        },
    }


def evaluate_model_suite(
    samples: Phase2Samples,
    suite: Mapping[str, Any],
    *,
    ablation_terms: Iterable[str] = (),
    disable_state_gating: bool = False,
) -> list[dict[str, Any]]:
    """Return overall and group/state metrics for all six model variants."""
    duration = samples.prediction_duration
    actual_displacement = samples.true_positions - samples.positions
    predictions: dict[str, np.ndarray] = {
        "stationary": samples.positions.copy(),
        "constant_velocity": samples.positions + samples.velocities * duration,
    }
    for name, features in (
        ("ball_attraction", samples.ball_features[:, None, :]),
        ("nearest_opponent", samples.nearest_opponent_features[:, None, :]),
        ("phase1", samples.phase1_features),
        ("phase2", samples.phase2_features.copy()),
    ):
        if name == "phase2":
            for term in ablation_terms:
                if term in PHASE2_FORCE_NAMES:
                    features[:, PHASE2_FORCE_NAMES.index(term), :] = 0.0
        dv = _predict_variant(
            samples,
            suite[name],
            features,
            disable_state_gating=(disable_state_gating and name == "phase2"),
        )
        predictions[name] = samples.positions + (samples.velocities + dv) * duration

    rows: list[dict[str, Any]] = []
    partitions: list[tuple[str, str, np.ndarray]] = [
        ("overall", "all", np.ones(samples.size, dtype=bool))
    ]
    partitions.extend(
        ("position_group", group, samples.groups == group)
        for group in POSITION_GROUPS
    )
    partitions.extend(
        ("defensive_state", state, samples.states == state)
        for state in DEFENSIVE_STATES
    )
    constant_error = np.linalg.norm(
        predictions["constant_velocity"] - samples.true_positions, axis=1
    )
    for scope, label, mask in partitions:
        if not np.any(mask):
            continue
        baseline_rmse = float(np.sqrt(np.mean(constant_error[mask] ** 2)))
        for model_name, predicted in predictions.items():
            error = np.linalg.norm(predicted - samples.true_positions, axis=1)
            predicted_displacement = predicted - samples.positions
            row = _metric_row(
                error[mask],
                predicted_displacement[mask],
                actual_displacement[mask],
                duration,
            )
            row.update(
                {
                    "game_id": samples.game_id,
                    "horizon_seconds": round(duration, 3),
                    "model": model_name,
                    "scope": scope,
                    "scope_value": label,
                    "sample_count": int(np.sum(mask)),
                    "improvement_vs_constant_velocity": round(
                        (baseline_rmse - row["position_rmse"]) / baseline_rmse,
                        6,
                    ) if baseline_rmse > 0 else None,
                }
            )
            rows.append(row)
    return rows


def predict_model_positions(
    samples: Phase2Samples,
    suite: Mapping[str, Any],
    model_name: str,
) -> np.ndarray:
    """Return raw endpoint predictions for one fitted suite variant.

    This helper exposes the same prediction path used by
    :func:`evaluate_model_suite` so trajectory calibration can compare all
    models on identical rows without duplicating Phase-2 internals.
    """
    duration = samples.prediction_duration
    if model_name == "stationary":
        return samples.positions.copy()
    if model_name == "constant_velocity":
        return samples.positions + samples.velocities * duration
    feature_by_model = {
        "ball_attraction": samples.ball_features[:, None, :],
        "nearest_opponent": samples.nearest_opponent_features[:, None, :],
        "phase1": samples.phase1_features,
        "phase2": samples.phase2_features,
    }
    if model_name not in feature_by_model:
        raise ValueError(f"Unsupported fitted model: {model_name}")
    delta_velocity = _predict_variant(
        samples,
        suite[model_name],
        feature_by_model[model_name],
    )
    return samples.positions + (samples.velocities + delta_velocity) * duration


def fit_ablation_suite(
    samples: Phase2Samples,
    removed_terms: Iterable[str],
    *,
    disable_state_gating: bool = False,
    alpha: float = 10.0,
) -> dict[str, Any]:
    """Refit Phase 2 after removing named force components or state gates."""
    features = samples.phase2_features.copy()
    for term in removed_terms:
        if term in PHASE2_FORCE_NAMES:
            features[:, PHASE2_FORCE_NAMES.index(term), :] = 0.0
    model = _fit_variant(
        samples,
        features,
        alpha,
        not disable_state_gating,
        PHASE2_FORCE_NAMES,
        MIN_STATE_SAMPLES,
    )
    suite = fit_model_suite(samples, alpha=alpha)
    suite["phase2"] = model
    return suite


def select_distance_scales(
    candidate_training_sets: Sequence[tuple[Mapping[str, float], Phase2Samples]],
) -> tuple[dict[str, float], list[dict[str, Any]]]:
    """Select continuous-decay scales using training data only."""
    diagnostics: list[dict[str, Any]] = []
    for scales, samples in candidate_training_sets:
        suite = fit_model_suite(samples)
        overall = next(
            row
            for row in evaluate_model_suite(samples, suite)
            if row["model"] == "phase2" and row["scope"] == "overall"
        )
        diagnostics.append(
            {
                "scales": dict(scales),
                "training_rmse": overall["position_rmse"],
                "sample_count": overall["sample_count"],
            }
        )
    winner = min(diagnostics, key=lambda row: (row["training_rmse"], str(row["scales"])))
    return dict(winner["scales"]), diagnostics


def to_display_point(point: Sequence[float]) -> list[float]:
    """Convert one real-metre Metrica point to 120 x 80 display coordinates."""
    return [
        round(float(point[0]) * DISPLAY_PITCH_LENGTH / PITCH_LENGTH, 4),
        round(float(point[1]) * DISPLAY_PITCH_WIDTH / PITCH_WIDTH, 4),
    ]


def pitch_control_grid(
    players: Sequence[Mapping[str, Any]],
    *,
    cell_metres: float = 2.0,
    reaction_time: float = 0.4,
    effective_speed: float = 6.0,
    lambda_: float = 1.5,
) -> dict[str, Any]:
    """Compute a 2 x 2 metre arrival-time control field for one observed frame."""
    xs = np.arange(cell_metres / 2, PITCH_LENGTH, cell_metres)
    ys = np.arange(cell_metres / 2, PITCH_WIDTH, cell_metres)
    xx, yy = np.meshgrid(xs, ys)
    if not players:
        return {"grid_x": len(xs), "grid_y": len(ys), "advantage": []}
    times = []
    for player in players:
        distance = np.hypot(xx - float(player["x_m"]), yy - float(player["y_m"]))
        times.append(reaction_time + distance / effective_speed)
    logits = -lambda_ * np.asarray(times)
    logits -= np.max(logits, axis=0, keepdims=True)
    probability = np.exp(logits)
    probability /= np.sum(probability, axis=0, keepdims=True)
    home = np.sum(
        probability[[index for index, player in enumerate(players) if player["team"] == "Home"]],
        axis=0,
    )
    away = 1.0 - home
    return {
        "grid_x": int(len(xs)),
        "grid_y": int(len(ys)),
        "cell_metres": cell_metres,
        "home": np.round(home, 5).tolist(),
        "away": np.round(away, 5).tolist(),
        "advantage": np.round(home - away, 5).tolist(),
    }


def _fit_variant(
    samples: Phase2Samples,
    features: np.ndarray,
    alpha: float,
    state_gated: bool,
    feature_names: Sequence[str],
    min_state_samples: int,
) -> dict[str, Any]:
    group_models: dict[str, Any] = {}
    state_models: dict[str, Any] = {}
    fallbacks: list[dict[str, Any]] = []
    for group in POSITION_GROUPS:
        group_mask = samples.groups == group
        if np.sum(group_mask) < 50:
            continue
        group_models[group] = _ridge(features[group_mask], samples.target_dv[group_mask], alpha)
        if state_gated:
            for state in DEFENSIVE_STATES:
                mask = group_mask & (samples.states == state)
                key = f"{group}|{state}"
                if np.sum(mask) >= min_state_samples:
                    state_models[key] = _ridge(features[mask], samples.target_dv[mask], alpha)
                else:
                    fallbacks.append(
                        {
                            "position_group": group,
                            "state": state,
                            "sample_count": int(np.sum(mask)),
                            "fallback": "position_group_model",
                            "reason": f"fewer than {min_state_samples} training samples",
                        }
                    )
    return {
        "feature_names": list(feature_names),
        "group_coefficients": {key: value.tolist() for key, value in group_models.items()},
        "state_coefficients": {key: value.tolist() for key, value in state_models.items()},
        "fallbacks": fallbacks,
        "state_gated": state_gated,
        "alpha": alpha,
    }


def _predict_variant(
    samples: Phase2Samples,
    model: Mapping[str, Any],
    features: np.ndarray,
    *,
    disable_state_gating: bool = False,
) -> np.ndarray:
    output = np.zeros((samples.size, 2), dtype=float)
    group_coefficients = model.get("group_coefficients") or {}
    state_coefficients = model.get("state_coefficients") or {}
    for index in range(samples.size):
        group = str(samples.groups[index])
        state = str(samples.states[index])
        key = f"{group}|{state}"
        values = (
            state_coefficients.get(key)
            if not disable_state_gating
            else None
        ) or group_coefficients.get(group)
        if values is None:
            continue
        coefficients = np.asarray(values, dtype=float)
        output[index] = np.sum(features[index] * coefficients[:, None], axis=0)
    return output


def _ridge(features: np.ndarray, target: np.ndarray, alpha: float) -> np.ndarray:
    n, terms, _ = features.shape
    design = np.concatenate([features[:, :, 0], features[:, :, 1]], axis=0)
    y = np.concatenate([target[:, 0], target[:, 1]], axis=0)
    gram = design.T @ design + alpha * np.eye(terms)
    return np.linalg.solve(gram, design.T @ y)


def _metric_row(
    error: np.ndarray,
    predicted_displacement: np.ndarray,
    actual_displacement: np.ndarray,
    duration: float,
) -> dict[str, float | None]:
    predicted_speed = np.linalg.norm(predicted_displacement, axis=1) / duration
    actual_speed = np.linalg.norm(actual_displacement, axis=1) / duration
    valid_angle = (predicted_speed > 0.1) & (actual_speed > 0.1)
    angle_error = None
    if np.any(valid_angle):
        dot = np.sum(
            predicted_displacement[valid_angle] * actual_displacement[valid_angle],
            axis=1,
        )
        denom = (
            np.linalg.norm(predicted_displacement[valid_angle], axis=1)
            * np.linalg.norm(actual_displacement[valid_angle], axis=1)
        )
        angle_error = float(np.degrees(np.arccos(np.clip(dot / denom, -1, 1))).mean())
    return {
        "position_rmse": round(float(np.sqrt(np.mean(error**2))), 6),
        "position_mae": round(float(np.mean(error)), 6),
        "direction_angle_error_degrees": round(angle_error, 6) if angle_error is not None else None,
        "speed_mae": round(float(np.mean(np.abs(predicted_speed - actual_speed))), 6),
    }


def _phase1_features_for_goal(
    pos: np.ndarray,
    velocity: np.ndarray,
    teammates: np.ndarray,
    opponents: np.ndarray,
    ball: np.ndarray,
    own_goal_x: float,
) -> np.ndarray | None:
    if own_goal_x == 0:
        return force_features(pos, velocity, teammates, opponents, ball)
    transform = lambda values: np.column_stack((PITCH_LENGTH - values[:, 0], PITCH_WIDTH - values[:, 1]))
    transformed = force_features(
        np.array([PITCH_LENGTH - pos[0], PITCH_WIDTH - pos[1]]),
        -velocity,
        transform(teammates),
        transform(opponents),
        np.array([PITCH_LENGTH - ball[0], PITCH_WIDTH - ball[1]]),
    )
    if transformed is None:
        return None
    return (-transformed.reshape(len(PHASE1_FORCE_NAMES), 2)).reshape(-1)


def _distance_possession(
    game: GameArrays,
    radius: float,
) -> tuple[np.ndarray, np.ndarray]:
    diff = game.xy - game.ball[:, None, :]
    distance = np.linalg.norm(diff, axis=2)
    distance[~np.isfinite(distance)] = np.inf
    nearest = np.argmin(distance, axis=1)
    minimum = distance[np.arange(len(game.frame)), nearest]
    observed_ball = np.isfinite(game.ball[:, 0])
    decided = observed_ball & (minimum <= radius)
    teams = np.asarray(game.teams, dtype=object)[nearest]
    output = np.full(len(game.frame), None, dtype=object)
    output[decided] = teams[decided]
    return output, decided


def _last_possession_changes(possession: np.ndarray) -> list[int | None]:
    output: list[int | None] = []
    previous: str | None = None
    last_change: int | None = None
    for index, value in enumerate(possession):
        team = value if value in {"Home", "Away"} else None
        if team is not None and previous is not None and team != previous:
            last_change = index
        if team is not None:
            previous = team
        output.append(last_change)
    return output


def _normalize_team(value: Any) -> str | None:
    text = str(value or "").strip().lower()
    if text in {"home", "team a", "local"}:
        return "Home"
    if text in {"away", "team b", "visiting"}:
        return "Away"
    return None


def _finite_point(value: np.ndarray) -> bool:
    return bool(np.asarray(value).shape == (2,) and np.isfinite(value).all())
