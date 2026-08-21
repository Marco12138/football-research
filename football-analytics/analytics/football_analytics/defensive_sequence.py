"""Build a compact observed Metrica sequence for Phase-2 web replay."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Arc, Rectangle
import numpy as np
import pandas as pd

from .config import MarkingNetworkConfig
from .defensive_forces import (
    DT,
    PITCH_LENGTH,
    PITCH_WIDTH,
    POSITION_GROUPS,
    GameArrays,
    derive_causal_velocities,
    derive_velocities,
)
from .defensive_forces_phase2 import (
    PHASE2_FORCE_NAMES,
    Phase2Samples,
    PossessionResult,
    classify_defensive_state,
    defending_goal_sides,
    phase2_force_features,
    pitch_control_grid,
    to_display_point,
)
from .marking_network import aggregate_marking_snapshots, compute_marking_snapshot


def choose_key_shot(
    events: pd.DataFrame,
    anchor_frame: int | None = None,
) -> pd.Series:
    """Choose an explicit shot frame, then a goal, then the first shot."""
    shots = events[events["Type"].astype(str).str.upper().eq("SHOT")]
    if shots.empty:
        raise ValueError("Metrica sample has no SHOT event for key sequence")
    if anchor_frame is not None:
        selected = shots[
            pd.to_numeric(shots["Start Frame"], errors="coerce").eq(anchor_frame)
        ]
        if selected.empty:
            raise ValueError(f"Metrica shot frame {anchor_frame} is unavailable")
        return selected.iloc[0]
    goals = shots[shots["Subtype"].astype(str).str.upper().str.contains("GOAL", na=False)]
    return (goals if not goals.empty else shots).iloc[0]


def list_shot_anchors(events: pd.DataFrame) -> list[dict[str, Any]]:
    """Return every documented shot as a stable replay-anchor option."""
    shots = events[events["Type"].astype(str).str.upper().eq("SHOT")]
    return [
        {
            "anchor_frame": int(row["Start Frame"]),
            "period": int(row["Period"]),
            "timestamp": float(row["Start Time [s]"]),
            "team": str(row.get("Team") or ""),
            "player": None if pd.isna(row.get("From")) else str(row.get("From")),
            "subtype": None if pd.isna(row.get("Subtype")) else str(row.get("Subtype")),
            "is_goal": "GOAL" in str(row.get("Subtype") or "").upper(),
        }
        for _, row in shots.sort_values(
            ["Period", "Start Frame"], kind="stable"
        ).iterrows()
    ]


def build_key_sequence(
    game: GameArrays,
    events: pd.DataFrame,
    groups: Mapping[str, str],
    possession: PossessionResult,
    phase2_model: Mapping[str, Any],
    horizon_samples: Phase2Samples,
    *,
    before_seconds: float = 8.0,
    display_fps: float = 10.0,
    anchor_frame: int | None = None,
    dataset_id: str = "metrica-sample-game-3",
    force_scales: Mapping[str, float] | None = None,
    control_cell_metres: float = 2.0,
) -> dict[str, Any]:
    """Build observed players, ball, control field and force vectors per frame."""
    shot = choose_key_shot(events, anchor_frame)
    shot_frame = int(shot["Start Frame"])
    shot_index_candidates = np.where(
        (game.period == int(shot["Period"])) & (game.frame == shot_frame)
    )[0]
    if not shot_index_candidates.size:
        raise ValueError(f"Shot frame {shot_frame} is absent from tracking")
    shot_index = int(shot_index_candidates[0])
    dt = 1.0 / game.fps
    start_index = max(0, shot_index - int(round(before_seconds / dt)))
    count = max(2, int(round((shot_index - start_index) * dt * display_fps)) + 1)
    indices = np.unique(np.linspace(start_index, shot_index, count).round().astype(int))
    velocity = derive_velocities(game.xy, fps=game.fps)
    marking_config = MarkingNetworkConfig()
    marking_velocity = derive_causal_velocities(
        game.xy,
        game.timestamp,
        game.period,
        history_seconds=marking_config.velocity_history_seconds,
        max_speed=marking_config.max_player_speed,
    )
    goals = defending_goal_sides(game, groups)
    last_change = _last_change_indices(possession.team)
    horizon_frames = int(horizon_samples.horizon_frames)
    horizon_duration = horizon_samples.duration_seconds
    state_coefficients = phase2_model.get("state_coefficients") or {}
    group_coefficients = phase2_model.get("group_coefficients") or {}

    frames: list[dict[str, Any]] = []
    selected_defender: str | None = None
    for output_index, frame_index_value in enumerate(indices):
        frame_index = int(frame_index_value)
        possessing = possession.team[frame_index]
        defending = "Away" if possessing == "Home" else "Home" if possessing == "Away" else None
        own_goal_x = (
            goals.get((defending, int(game.period[frame_index])))
            if defending else None
        )
        state = (
            classify_defensive_state(
                game.ball[frame_index],
                own_goal_x,
                frame_index,
                last_change[frame_index],
                max(1, int(round(3.0 * game.fps))),
            )
            if defending and own_goal_x is not None and np.isfinite(game.ball[frame_index]).all()
            else "unknown"
        )
        players: list[dict[str, Any]] = []
        metre_players: list[dict[str, Any]] = []
        for player_index, player_id in enumerate(game.player_ids):
            point = game.xy[frame_index, player_index]
            if not np.isfinite(point).all():
                continue
            team = game.teams[player_index]
            player = {
                "id": player_id,
                "name": player_id,
                "team": team,
                "position_group": groups.get(player_id),
                "x": to_display_point(point)[0],
                "y": to_display_point(point)[1],
                "x_m": round(float(point[0]), 4),
                "y_m": round(float(point[1]), 4),
                "observed": True,
                "imputed": False,
            }
            players.append(player)
            metre_players.append(player)

        force_rows: list[dict[str, Any]] = []
        if defending and own_goal_x is not None and np.isfinite(game.ball[frame_index]).all():
            team_mask = game.team_mask(defending)
            opponent_mask = ~team_mask
            candidates = []
            for player_index, player_id in enumerate(game.player_ids):
                group = groups.get(player_id)
                point = game.xy[frame_index, player_index]
                if game.teams[player_index] != defending or group not in POSITION_GROUPS or not np.isfinite(point).all():
                    continue
                result = phase2_force_features(
                    point,
                    velocity[frame_index, player_index],
                    group,
                    game.xy[frame_index, team_mask],
                    game.xy[frame_index, opponent_mask],
                    game.ball[frame_index],
                    own_goal_x,
                    force_scales,
                )
                if result is None:
                    continue
                features, details = result
                coefficient_values = state_coefficients.get(f"{group}|{state}") or group_coefficients.get(group)
                if coefficient_values is None:
                    continue
                coefficients = np.asarray(coefficient_values, dtype=float)
                components = features * coefficients[:, None]
                total = np.sum(components, axis=0)
                error = None
                actual_end = None
                model_end = None
                target_index = frame_index + horizon_frames
                if (
                    target_index < len(game.frame)
                    and game.period[target_index] == game.period[frame_index]
                    and np.isfinite(game.xy[target_index, player_index]).all()
                ):
                    actual_end_m = game.xy[target_index, player_index]
                    model_end_m = point + (
                        velocity[frame_index, player_index] + total
                    ) * horizon_duration
                    error = float(np.linalg.norm(model_end_m - actual_end_m))
                    actual_end = to_display_point(actual_end_m)
                    model_end = to_display_point(model_end_m)
                row = {
                    "player_id": player_id,
                    "position_group": group,
                    "start": to_display_point(point),
                    "total": _display_vector(total),
                    "components": {
                        name: _display_vector(vector)
                        for name, vector in zip(PHASE2_FORCE_NAMES, components)
                    },
                    "coefficients": {
                        name: round(float(value), 8)
                        for name, value in zip(PHASE2_FORCE_NAMES, coefficients)
                    },
                    "top_opponent_indices": details["top_opponent_indices"],
                    "prediction_error_metres": round(error, 4) if error is not None else None,
                    "actual_end": actual_end,
                    "model_end": model_end,
                }
                force_rows.append(row)
                if error is not None:
                    candidates.append(
                        (
                            float(np.linalg.norm(point - game.ball[frame_index])),
                            player_id,
                        )
                    )
            if selected_defender is None and candidates:
                selected_defender = min(candidates, key=lambda item: (item[0], item[1]))[1]

        ball_observed = bool(np.isfinite(game.ball[frame_index]).all())
        control = pitch_control_grid(
            metre_players,
            cell_metres=control_cell_metres,
        )
        marking = compute_marking_snapshot(
            game,
            marking_velocity,
            frame_index,
            str(possessing) if possessing in {"Home", "Away"} else None,
            marking_config,
        )
        event_rows = events[
            (events["Period"] == int(game.period[frame_index]))
            & (events["Start Frame"] == int(game.frame[frame_index]))
        ]
        event = None
        if not event_rows.empty:
            item = event_rows.iloc[0]
            event = {
                "type": str(item.get("Type") or ""),
                "subtype": None if pd.isna(item.get("Subtype")) else str(item.get("Subtype")),
                "team": str(item.get("Team") or ""),
                "player": None if pd.isna(item.get("From")) else str(item.get("From")),
            }
        frames.append(
            {
                "index": output_index,
                "frame_id": str(int(game.frame[frame_index])),
                "source_frame_index": frame_index,
                "period": int(game.period[frame_index]),
                "timestamp": round(float(game.timestamp[frame_index]), 4),
                "is_observed": True,
                "is_interpolated": False,
                "players": players,
                "ball": {
                    "observed": ball_observed,
                    "location": to_display_point(game.ball[frame_index]) if ball_observed else None,
                },
                "pitch_control": {
                    "grid_x": control["grid_x"],
                    "grid_y": control["grid_y"],
                    "cell_metres": control["cell_metres"],
                    "advantage": control["advantage"],
                },
                "defending_team": defending,
                "possession_team": str(possessing) if possessing in {"Home", "Away"} else None,
                "possession_source": str(possession.source[frame_index]),
                "defensive_state": state,
                "forces": force_rows,
                "marking_network": marking,
                "event": event,
            }
        )

    window_events = events[
        (events["Period"] == int(shot["Period"]))
        & (events["Start Frame"] >= int(game.frame[start_index]))
        & (events["Start Frame"] <= shot_frame)
    ]
    marking_aggregate = aggregate_marking_snapshots(
        [frame["marking_network"] for frame in frames],
        maximum_switch_gap_seconds=marking_config.maximum_switch_gap_seconds,
    )
    return {
        "schema_version": 2,
        "data_mode": "continuous_tracking",
        "dataset_id": dataset_id,
        "source": "Metrica Sports Sample Data",
        "source_scope": "three anonymous Metrica sample games only",
        "native_pitch_metres": {"length": PITCH_LENGTH, "width": PITCH_WIDTH},
        "display_pitch": {"length": 120, "width": 80},
        "model_fps": game.fps,
        "display_fps": display_fps,
        "frame_count": len(frames),
        "selected_defender_id": selected_defender,
        "anchor_event": {
            "type": "SHOT",
            "subtype": None if pd.isna(shot.get("Subtype")) else str(shot.get("Subtype")),
            "team": str(shot.get("Team") or ""),
            "player": None if pd.isna(shot.get("From")) else str(shot.get("From")),
            "frame_id": str(shot_frame),
            "timestamp": float(shot["Start Time [s]"]),
        },
        "shot_anchors": list_shot_anchors(events),
        "events": [
            {
                "frame_id": str(int(row["Start Frame"])),
                "timestamp": float(row["Start Time [s]"]),
                "type": str(row["Type"]),
                "subtype": None if pd.isna(row.get("Subtype")) else str(row.get("Subtype")),
                "team": str(row["Team"]),
                "player": None if pd.isna(row.get("From")) else str(row.get("From")),
            }
            for _, row in window_events.iterrows()
        ],
        "marking_network": {
            "model_name": "proximity_direction_bipartite_proxy_v1",
            "parameters": marking_config.to_dict(),
            "provenance": {
                "positions": "Metrica continuous tracking",
                "velocities": "causal trailing-window fit using current and past positions only",
                "identity": "provider-stable anonymous shirt-number channels",
            },
            **marking_aggregate,
        },
        "frames": frames,
        "limitations": [
            "All player and ball positions shown as observed come from Metrica tracking; missing ball frames are not interpolated.",
            "Player identities are anonymous shirt-number channels.",
            "Force arrows are fitted model components, not measured physical forces.",
            "Marking-network edges are threshold-based spatial-behavioural proxies, not observed assignments, intent, or causal proof.",
            "Low-speed pairs are excluded because movement-direction alignment is not identifiable.",
            "The 2 x 2 metre grid is computational resolution, not an influence radius.",
        ],
    }


def plot_key_sequence_frame(payload: Mapping[str, Any], path: str | Path) -> Path:
    """Render one representative frame with control, players and total forces."""
    frames = payload.get("frames") or []
    if not frames:
        raise ValueError("Key sequence has no frames")
    frame = frames[len(frames) // 2]
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(12, 8), dpi=150)
    _draw_pitch(ax)
    control = frame["pitch_control"]
    field = np.asarray(control["advantage"], dtype=float)
    ax.imshow(field, extent=(0, 120, 80, 0), cmap="coolwarm", vmin=-1, vmax=1, alpha=0.62, interpolation="bilinear")
    for player in frame["players"]:
        color = "#1f77b4" if player["team"] == "Home" else "#d62728"
        ax.scatter(player["x"], player["y"], s=52, color=color, edgecolor="white", linewidth=0.8, zorder=5)
    selected = payload.get("selected_defender_id")
    for force in frame["forces"]:
        if force["player_id"] != selected:
            continue
        x, y = force["start"]
        dx, dy = force["total"]
        ax.arrow(x, y, dx * 8, dy * 8, color="#f4c542", width=0.12, head_width=1.4, length_includes_head=True, zorder=7)
        ax.text(x + 1, y - 1, str(selected), color="white", fontsize=8, zorder=8)
    ball = frame.get("ball") or {}
    if ball.get("observed"):
        ax.scatter(*ball["location"], s=28, color="white", edgecolor="black", zorder=8)
    ax.set_title(
        f"Defensive Interaction Phase 2 | {frame['defensive_state']} | t={frame['timestamp']:.2f}s\n"
        "Observed Metrica positions; arrows are model-derived components"
    )
    ax.set_xlim(0, 120)
    ax.set_ylim(80, 0)
    ax.axis("off")
    fig.tight_layout()
    fig.savefig(destination, bbox_inches="tight")
    plt.close(fig)
    return destination


def _last_change_indices(possession: np.ndarray) -> list[int | None]:
    previous = None
    last = None
    output = []
    for index, value in enumerate(possession):
        if value in {"Home", "Away"}:
            if previous is not None and value != previous:
                last = index
            previous = value
        output.append(last)
    return output


def _display_vector(vector: np.ndarray) -> list[float]:
    return [
        round(float(vector[0]) * 120.0 / PITCH_LENGTH, 5),
        round(float(vector[1]) * 80.0 / PITCH_WIDTH, 5),
    ]


def _draw_pitch(ax) -> None:
    ax.set_facecolor("#173d33")
    ax.add_patch(Rectangle((0, 0), 120, 80, fill=False, edgecolor="white", linewidth=1.2))
    ax.plot([60, 60], [0, 80], color="white", linewidth=1)
    ax.add_patch(plt.Circle((60, 40), 10, fill=False, edgecolor="white", linewidth=1))
    ax.add_patch(Rectangle((0, 18), 18, 44, fill=False, edgecolor="white", linewidth=1))
    ax.add_patch(Rectangle((102, 18), 18, 44, fill=False, edgecolor="white", linewidth=1))
    ax.add_patch(Arc((12, 40), 18, 20, theta1=270, theta2=90, edgecolor="white"))
    ax.add_patch(Arc((108, 40), 18, 20, theta1=90, theta2=270, edgecolor="white"))
