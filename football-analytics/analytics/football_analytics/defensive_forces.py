"""Defensive movement gravity/repulsion force decomposition (Metrica-only, phase 1).

Phase 1 of the gravity/repulsion defensive-movement model mandated by the
project's academic guidance. Methodological discipline: all samples, priors,
and conclusions live strictly inside the Metrica Sports sample-data source
layer (Sample Games 1/2/3). No SkillCorner or StatsBomb data is mixed in.

Model summary
-------------
For a defending player at frame ``t`` the target is the velocity change over
the next ``horizon`` frames (0.4 s at 25 fps). The predicted velocity change
is a linear combination of interpretable 2D force terms::

    dv = c_damp * (-v)
       + c_ball * g(d_ball) * u_ball
       + c_opp  * g(d_opp)  * u_nearest_opponent
       + c_mate * g(d_mate) * u_away_from_nearest_teammate
       + c_cover* g(d_cover)* u_goal_side_cover_point
       + c_goal * g(d_goal) * u_ball_goal_anchor

with ``g(d) = 1 / (1 + d / scale)`` per term. Coefficients are fitted per
position group with ridge regression and are read as tactical language
(e.g. a large ``c_opp`` for center backs means tight marking).

Defensive phases are inferred from tracking only (reproducible rule):
possession belongs to the team of the nearest player to the ball when the
ball is observed and within ``POSSESSION_RADIUS`` metres; possession is held
across ball gaps for up to ``POSSESSION_HOLD_FRAMES`` frames; frames without
a decided possession are excluded.

Validation rolls the fitted model forward for 1 s against ground truth with
the environment (ball, opponents, teammates) taken from the true frames and
the defender's own state simulated; predicted speed is clamped to the
position group's Metrica-source calibration speed (``effective_speed.p75``
from ``var/calibration_library.json``, the highest published quantile).

Reaction lag: following physics-based movement models (Spearman's
reaction-time constraint), force features are read from the environment
``ENV_LAG_FRAMES`` frames (0.8 s) before the response window. A lag sweep on
the training games shows the explained velocity-change variance rising
monotonically with lag up to ~0.8 s, consistent with the Metrica-layer
calibrated reaction-time medians (~1.2-1.8 s).
"""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .interaction_field.position_inference import _infer_team_groups

# Metrica publishes normalized positions for a 105 x 68 metre pitch.  The
# project's 120 x 80 convention is a display/API coordinate system only.
PITCH_LENGTH = 105.0
PITCH_WIDTH = 68.0
DISPLAY_PITCH_LENGTH = 120.0
DISPLAY_PITCH_WIDTH = 80.0

FPS = 25.0
DT = 1.0 / FPS
HORIZON_FRAMES = 10  # 0.4 s target horizon
ROLLOUT_FRAMES = 25  # 1 s validation horizon
ENV_LAG_FRAMES = 20  # 0.8 s reaction lag for force features
POSSESSION_RADIUS = 2.5
POSSESSION_HOLD_FRAMES = 50  # hold possession across <=2 s ball gaps
SMOOTH_WINDOW = 15  # moving-average window for velocity derivation

# Per-term distance decay scales (metres) for g(d) = 1 / (1 + d / scale).
FORCE_SCALES = {
    "ball": 10.0,
    "opponent": 5.0,
    "teammate": 3.0,
    "cover": 10.0,
    "goal": 10.0,
}
FORCE_NAMES = ["damping", "ball", "opponent", "teammate", "cover", "goal"]
GOAL_ANCHOR_FRACTION = 0.35

POSITION_GROUPS = [
    "center_back",
    "fullback",
    "midfielder",
    "winger",
    "forward",
]


@dataclass
class GameArrays:
    """Dense per-frame arrays for one tracking match in normalized metre space."""

    game_id: str
    frame: np.ndarray  # (N,) int frame numbers
    period: np.ndarray  # (N,) int
    timestamp: np.ndarray  # (N,) float seconds
    player_ids: list[str]  # (P,) e.g. "Home-11"
    teams: list[str]  # (P,) "Home"/"Away"
    xy: np.ndarray  # (N, P, 2) metres, NaN when absent
    ball: np.ndarray  # (N, 2) metres, NaN when absent
    fps: float = FPS
    observed_mask: np.ndarray | None = None  # (N, P), provider-observed positions

    def team_mask(self, team: str) -> np.ndarray:
        return np.array([t == team for t in self.teams])


# ---------------------------------------------------------------------------
# Loading
# ---------------------------------------------------------------------------


def _csv_prefix(root: Path) -> str:
    return "2" if root.name == "sample-game-2" else "1"


def load_csv_game_arrays(root: Path) -> GameArrays:
    """Vectorized load of one wide-CSV Metrica sample game (Games 1/2)."""
    prefix = f"Sample_Game_{_csv_prefix(root)}"
    per_team: list[tuple[str, dict[str, np.ndarray], np.ndarray, np.ndarray, np.ndarray]] = []
    ball: np.ndarray | None = None
    for team in ("Home", "Away"):
        path = root / f"{prefix}_RawTrackingData_{team}_Team.csv"
        with path.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.reader(handle)
            next(reader)
            id_row = next(reader)
            label_row = next(reader)
        raw = pd.read_csv(path, skiprows=3, header=None, low_memory=False)
        frame = raw.iloc[:, 1].to_numpy(dtype=np.int64)
        period = raw.iloc[:, 0].to_numpy(dtype=np.int64)
        timestamp = raw.iloc[:, 2].to_numpy(dtype=float)
        cols: dict[str, np.ndarray] = {}
        for c in range(3, raw.shape[1], 2):
            label = str(label_row[c] or "").strip()
            if label.lower() == "ball":
                key = "ball"
            else:
                pid = str(id_row[c] or "").strip()
                if not pid:
                    continue
                key = f"{team}-{pid}"
            cols[key] = raw.iloc[:, c : c + 2].to_numpy(dtype=float) * np.array(
                [PITCH_LENGTH, PITCH_WIDTH]
            )
        if team == "Home":
            ball = cols.pop("ball")
        else:
            cols.pop("ball", None)
        per_team.append((team, cols, frame, period, timestamp))
    return _stack_game_arrays(root.name, per_team, ball)


def load_epts_game_arrays(root: Path) -> GameArrays:
    """Vectorized load of the EPTS FIFA sample (Game 3)."""
    from .providers.metrica_epts import epts_paths, parse_epts_metadata

    files = epts_paths(root)
    metadata = parse_epts_metadata(files["metadata"])
    fps = float(metadata["frame_rate"] or 25.0)
    players = metadata["players"]
    specs = metadata["specifications"]
    halves = metadata["halves"]

    # Resolve slots to stable player ids first.
    slot_ids: list[list[str | None]] = []
    for spec in specs:
        ids: list[str | None] = []
        for kind, player_id in spec["slots"]:
            if kind == "ball":
                ids.append("ball")
                continue
            info = players.get(player_id or "")
            if info is None:
                ids.append(None)
                continue
            shirt = str(info.get("shirt_number") or "").strip()
            label = f"Player{shirt}" if shirt else str(player_id)
            ids.append(f"{info['team_name']}-{label}")
        slot_ids.append(ids)

    frames: list[int] = []
    rows: list[list[float]] = []
    ball_rows: list[tuple[float, float]] = []
    with files["tracking"].open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            frame_text, _, payload = line.partition(":")
            try:
                frame_number = int(frame_text)
            except ValueError:
                continue
            spec_index = _spec_index_for(specs, frame_number)
            if spec_index is None:
                continue
            period = _period_for_halves(halves, frame_number)
            if period is None:
                continue
            segments = payload.split(":")
            values = segments[0].split(";") if segments and segments[0] else []
            ids = slot_ids[spec_index]
            frames.append(frame_number)
            row: list[float] = []
            for slot_index, pid in enumerate(ids):
                if pid in (None, "ball"):
                    continue
                if slot_index < len(values):
                    x_text, _, y_text = values[slot_index].partition(",")
                    try:
                        row.extend(
                            [
                                float(x_text) * PITCH_LENGTH,
                                float(y_text) * PITCH_WIDTH,
                            ]
                        )
                        continue
                    except ValueError:
                        pass
                row.extend([np.nan, np.nan])
            rows.append(row)
            bx = by = np.nan
            if len(segments) > 1 and segments[1]:
                x_text, _, y_text = segments[1].split(";")[0].partition(",")
                try:
                    bx, by = (
                        float(x_text) * PITCH_LENGTH,
                        float(y_text) * PITCH_WIDTH,
                    )
                except ValueError:
                    pass
            ball_rows.append((bx, by))

    # Deduplicate player order from the union of slot layouts.
    ordered_ids: list[str] = []
    for ids in slot_ids:
        for pid in ids:
            if pid in (None, "ball"):
                continue
            if pid not in ordered_ids:
                ordered_ids.append(pid)
    index_of = {pid: i for i, pid in enumerate(ordered_ids)}

    n = len(frames)
    p = len(ordered_ids)
    xy = np.full((n, p, 2), np.nan)
    # rows were stored per-slot layout of their spec; rebuild by spec segments.
    # Simpler: re-derive using row position -> the layout used when appended.
    # We stored rows aligned to each spec's own layout, so remap per spec.
    # To keep that mapping we need the spec index per row; recompute cheaply.
    frame_arr = np.array(frames, dtype=np.int64)
    spec_of_row = np.array(
        [_spec_index_for(specs, int(f)) for f in frame_arr], dtype=int
    )
    for spec_index in set(spec_of_row.tolist()):
        ids = [pid for pid in slot_ids[spec_index] if pid not in (None, "ball")]
        cols = [index_of[pid] for pid in ids]
        mask = spec_of_row == spec_index
        block = np.array([rows[i] for i in np.where(mask)[0]], dtype=float)
        block = block.reshape(mask.sum(), len(ids), 2)
        xy[np.where(mask)[0][:, None], np.array(cols)[None, :], :] = block

    period = np.array(
        [_period_for_halves(halves, int(f)) for f in frame_arr], dtype=np.int64
    )
    teams = [pid.split("-", 1)[0] for pid in ordered_ids]
    return GameArrays(
        game_id=root.name,
        frame=frame_arr,
        period=period,
        timestamp=frame_arr / fps,
        player_ids=ordered_ids,
        teams=teams,
        xy=xy,
        ball=np.array(ball_rows, dtype=float),
        fps=fps,
    )


def load_game_arrays(root: Path) -> GameArrays:
    """Dispatch on the sample-game format."""
    if root.name == "sample-game-3" or (root / "Sample_Game_3_metadata.xml").exists():
        return load_epts_game_arrays(root)
    return load_csv_game_arrays(root)


def _stack_game_arrays(game_id, per_team, ball) -> GameArrays:
    home_team, home_cols, frame, period, timestamp = per_team[0]
    away_team, away_cols, _, _, _ = per_team[1]
    player_ids = list(home_cols) + list(away_cols)
    teams = [home_team] * len(home_cols) + [away_team] * len(away_cols)
    xy = np.stack([home_cols[k] for k in home_cols] + [away_cols[k] for k in away_cols], axis=1)
    return GameArrays(
        game_id=game_id,
        frame=frame,
        period=period,
        timestamp=timestamp,
        player_ids=player_ids,
        teams=teams,
        xy=xy,
        ball=ball,
        fps=FPS,
    )


def _spec_index_for(specs: list[dict[str, Any]], frame_number: int) -> int | None:
    for i, spec in enumerate(specs):
        if spec["start_frame"] <= frame_number <= spec["end_frame"]:
            return i
    return None


def _period_for_halves(halves: list[tuple], frame_number: int) -> int | None:
    for period, start, end in halves:
        if int(start) <= frame_number <= int(end):
            return int(period)
    return None


# ---------------------------------------------------------------------------
# Possession and defensive phases
# ---------------------------------------------------------------------------


def infer_possession(
    game: GameArrays,
    radius: float = POSSESSION_RADIUS,
    hold_frames: int = POSSESSION_HOLD_FRAMES,
) -> np.ndarray:
    """Reproducible possession rule from tracking geometry only.

    Returns an (N,) object array with "Home"/"Away"/None per frame. The rule:
    the team of the nearest on-pitch player to an observed ball within
    ``radius`` metres owns possession; possession is then held across ball
    gaps or loose-ball frames for at most ``hold_frames`` frames.
    """
    n = game.frame.shape[0]
    ball_ok = ~np.isnan(game.ball[:, 0])
    diff = game.xy - game.ball[:, None, :]
    dist = np.linalg.norm(diff, axis=2)
    dist[np.isnan(dist)] = np.inf
    nearest = dist.argmin(axis=1)
    nearest_dist = dist[np.arange(n), nearest]

    possession: list[str | None] = [None] * n
    current: str | None = None
    last_decision = -hold_frames - 1
    for i in range(n):
        if ball_ok[i] and nearest_dist[i] <= radius:
            current = game.teams[nearest[i]]
            last_decision = i
        elif i - last_decision > hold_frames:
            current = None
        possession[i] = current
    return np.array(possession, dtype=object)


# ---------------------------------------------------------------------------
# Position groups (reuse the project's tracking-inference algorithm)
# ---------------------------------------------------------------------------


def infer_position_groups(game: GameArrays, subsample: int = 25) -> dict[str, str]:
    """Infer position groups with the project's geometric heuristic.

    Provenance: ``tracking_inferred`` (Metrica publishes no positions).
    """
    observations: dict[str, list[tuple[int, float, float]]] = {}
    for p, pid in enumerate(game.player_ids):
        points: list[tuple[int, float, float]] = []
        for i in range(0, game.frame.shape[0], subsample):
            x, y = game.xy[i, p]
            if not np.isnan(x):
                points.append(
                    (
                        int(game.period[i]),
                        float(x) * DISPLAY_PITCH_LENGTH / PITCH_LENGTH,
                        float(y) * DISPLAY_PITCH_WIDTH / PITCH_WIDTH,
                    )
                )
        if points:
            observations[pid] = points
    groups: dict[str, str] = {}
    for team in sorted(set(game.teams)):
        members = [
            pid
            for pid, t in zip(game.player_ids, game.teams)
            if t == team and pid in observations
        ]
        groups.update(_infer_team_groups(members, observations))
    return groups


# ---------------------------------------------------------------------------
# Orientation and kinematics
# ---------------------------------------------------------------------------


def orient_game(
    game: GameArrays, groups: dict[str, str]
) -> tuple[np.ndarray, np.ndarray]:
    """Return metre-space xy/ball with the active defender oriented left."""
    xy = game.xy.copy()
    ball = game.ball.copy()
    n = game.frame.shape[0]
    flip = np.zeros(n, dtype=bool)
    for team in set(game.teams):
        keepers = [
            p
            for p, pid in enumerate(game.player_ids)
            if game.teams[p] == team and groups.get(pid) == "goalkeeper"
        ]
        if not keepers:
            continue
        kx = game.xy[:, keepers[0], 0]
        for period in (1, 2):
            mask = (game.period == period) & ~np.isnan(kx)
            if mask.any() and np.nanmedian(kx[mask]) > PITCH_LENGTH / 2:
                flip |= game.period == period
    if flip.any():
        xy[flip, :, 0] = PITCH_LENGTH - xy[flip, :, 0]
        xy[flip, :, 1] = PITCH_WIDTH - xy[flip, :, 1]
        ball[flip, 0] = PITCH_LENGTH - ball[flip, 0]
        ball[flip, 1] = PITCH_WIDTH - ball[flip, 1]
    return xy, ball


def derive_velocities(
    xy: np.ndarray,
    window: int = SMOOTH_WINDOW,
    *,
    fps: float = FPS,
) -> np.ndarray:
    """Smoothed central-difference velocities for an (N, P, 2) array."""
    kernel = np.ones(window) / window
    valid = ~np.isnan(xy)
    filled = np.where(valid, xy, 0.0)
    counts = np.apply_along_axis(
        lambda m: np.convolve(m, kernel, mode="same"), 0, valid.astype(float)
    )
    sums = np.apply_along_axis(
        lambda m: np.convolve(m, kernel, mode="same"), 0, filled
    )
    counts[counts == 0] = np.nan
    smoothed = sums / counts
    velocity = np.full_like(smoothed, np.nan)
    dt = 1.0 / float(fps)
    velocity[1:-1] = (smoothed[2:] - smoothed[:-2]) / (2 * dt)
    velocity[0] = (smoothed[1] - smoothed[0]) / dt
    velocity[-1] = (smoothed[-1] - smoothed[-2]) / dt
    return velocity


def derive_causal_velocities(
    xy: np.ndarray,
    timestamps: np.ndarray,
    periods: np.ndarray,
    *,
    history_seconds: float = 0.2,
    max_speed: float = 12.0,
    min_samples: int = 3,
) -> np.ndarray:
    """Fit trailing-window velocities without reading any future position.

    Each frame uses an ordinary least-squares slope over observed positions in
    ``[t-history_seconds, t]``. Time is centered within each period for
    numerical stability, duplicate/missing points receive zero weight, and the
    final velocity vector is clipped by magnitude rather than per component.
    """
    positions = np.asarray(xy, dtype=float)
    time = np.asarray(timestamps, dtype=float)
    period = np.asarray(periods)
    if positions.ndim != 3 or positions.shape[2] != 2:
        raise ValueError("xy must have shape (frames, players, 2)")
    if time.shape != (positions.shape[0],) or period.shape != time.shape:
        raise ValueError("timestamps and periods must match the frame axis")
    if history_seconds <= 0 or max_speed <= 0 or min_samples < 2:
        raise ValueError("Causal velocity settings must be positive")

    velocity = np.full_like(positions, np.nan, dtype=float)
    for period_value in np.unique(period):
        frame_indices = np.flatnonzero(period == period_value)
        if frame_indices.size < min_samples:
            continue
        period_time = time[frame_indices].astype(float)
        if np.any(~np.isfinite(period_time)) or np.any(np.diff(period_time) < 0):
            raise ValueError("Timestamps must be finite and ordered within periods")
        centered_time = period_time - period_time[0]
        starts = np.searchsorted(
            centered_time,
            centered_time - float(history_seconds) - 1e-12,
            side="left",
        )
        values = positions[frame_indices]
        valid = np.all(np.isfinite(values), axis=2)
        weight = valid.astype(float)
        t_column = centered_time[:, None]
        filled_x = np.where(valid, values[:, :, 0], 0.0)
        filled_y = np.where(valid, values[:, :, 1], 0.0)

        def window_sum(array: np.ndarray) -> np.ndarray:
            prefix = np.concatenate(
                [np.zeros((1, array.shape[1]), dtype=float), np.cumsum(array, axis=0)],
                axis=0,
            )
            ends = np.arange(array.shape[0]) + 1
            return prefix[ends] - prefix[starts]

        count = window_sum(weight)
        sum_t = window_sum(weight * t_column)
        sum_t2 = window_sum(weight * t_column**2)
        sum_x = window_sum(filled_x)
        sum_y = window_sum(filled_y)
        sum_tx = window_sum(filled_x * t_column)
        sum_ty = window_sum(filled_y * t_column)
        denominator = count * sum_t2 - sum_t**2
        eligible = (count >= min_samples) & (denominator > 1e-12)
        slope_x = np.full_like(denominator, np.nan)
        slope_y = np.full_like(denominator, np.nan)
        slope_x[eligible] = (
            count[eligible] * sum_tx[eligible]
            - sum_t[eligible] * sum_x[eligible]
        ) / denominator[eligible]
        slope_y[eligible] = (
            count[eligible] * sum_ty[eligible]
            - sum_t[eligible] * sum_y[eligible]
        ) / denominator[eligible]
        period_velocity = np.stack([slope_x, slope_y], axis=2)
        speed = np.linalg.norm(period_velocity, axis=2)
        scale = np.ones_like(speed)
        too_fast = np.isfinite(speed) & (speed > max_speed)
        scale[too_fast] = max_speed / speed[too_fast]
        period_velocity *= scale[:, :, None]
        velocity[frame_indices] = period_velocity
    return velocity


# ---------------------------------------------------------------------------
# Force features
# ---------------------------------------------------------------------------


def _unit(vec: np.ndarray) -> np.ndarray:
    norm = np.linalg.norm(vec)
    if norm < 1e-6:
        return np.zeros(2)
    return vec / norm


def _decay(dist: float, scale: float) -> float:
    return 1.0 / (1.0 + dist / scale)


def force_features(
    pos: np.ndarray,
    vel: np.ndarray,
    teammates_xy: np.ndarray,
    opponents_xy: np.ndarray,
    ball_xy: np.ndarray,
) -> np.ndarray | None:
    """Compute the 6-term force feature block (12 values) for one defender.

    Returns None when required context is missing. Order: for each term in
    FORCE_NAMES the (x, y) contribution vector with unit coefficient.
    """
    if np.isnan(pos).any() or np.isnan(vel).any() or np.isnan(ball_xy).any():
        return None
    own_goal = np.array([0.0, PITCH_WIDTH / 2])

    features: list[float] = []
    # damping
    features.extend((-vel).tolist())

    # ball attraction
    to_ball = ball_xy - pos
    d_ball = np.linalg.norm(to_ball)
    features.extend((_unit(to_ball) * _decay(d_ball, FORCE_SCALES["ball"])).tolist())

    # nearest opponent attraction (marking)
    opp = opponents_xy[~np.isnan(opponents_xy[:, 0])]
    if opp.size == 0:
        return None
    d_opp_all = np.linalg.norm(opp - pos, axis=1)
    nearest_opp = opp[int(d_opp_all.argmin())]
    to_opp = nearest_opp - pos
    features.extend(
        (_unit(to_opp) * _decay(float(d_opp_all.min()), FORCE_SCALES["opponent"])).tolist()
    )

    # nearest teammate repulsion (spacing); teammates include self
    mates = teammates_xy[~np.isnan(teammates_xy[:, 0])]
    if mates.size:
        d_mates_all = np.linalg.norm(mates - pos, axis=1)
        d_mates_all[d_mates_all <= 1e-3] = np.inf  # exclude self
        nearest_index = int(d_mates_all.argmin())
        if np.isfinite(d_mates_all[nearest_index]):
            away = pos - mates[nearest_index]
            features.extend(
                (
                    _unit(away)
                    * _decay(float(d_mates_all[nearest_index]), FORCE_SCALES["teammate"])
                ).tolist()
            )
        else:
            features.extend([0.0, 0.0])
    else:
        features.extend([0.0, 0.0])

    # goal-side cover of the opponent closest to our goal (danger space)
    d_goal_opp = np.linalg.norm(opp - own_goal, axis=1)
    danger_opp = opp[int(d_goal_opp.argmin())]
    cover_point = 0.5 * (own_goal + danger_opp)
    to_cover = cover_point - pos
    features.extend(
        (_unit(to_cover) * _decay(float(np.linalg.norm(to_cover)), FORCE_SCALES["cover"])).tolist()
    )

    # ball-goal anchor station point
    anchor = own_goal + GOAL_ANCHOR_FRACTION * (ball_xy - own_goal)
    to_anchor = anchor - pos
    features.extend(
        (_unit(to_anchor) * _decay(float(np.linalg.norm(to_anchor)), FORCE_SCALES["goal"])).tolist()
    )

    return np.array(features, dtype=float)


# ---------------------------------------------------------------------------
# Sample construction
# ---------------------------------------------------------------------------


def build_samples(
    game: GameArrays,
    groups: dict[str, str],
    possession: np.ndarray,
    horizon: int = HORIZON_FRAMES,
    env_lag: int = ENV_LAG_FRAMES,
    step: int = 5,
) -> dict[str, dict[str, np.ndarray]]:
    """Build per-position-group feature/target arrays for defensive frames.

    A frame contributes a sample for player p when: the frame index allows a
    horizon lookahead inside the same period, possession is decided and
    belongs to the opposing team, the player is an outfield defender with an
    inferred group, and the ball is observed. Force features are read from
    the environment ``env_lag`` frames earlier (reaction lag).
    """
    xy, ball = orient_game(game, groups)
    vel = derive_velocities(xy)
    n = game.frame.shape[0]
    out: dict[str, dict[str, list]] = {
        g: {"X": [], "y": [], "frame": [], "player": []} for g in POSITION_GROUPS
    }
    for i in range(env_lag, n - horizon, step):
        if game.period[i] != game.period[i + horizon]:
            continue
        if game.period[i] != game.period[i - env_lag]:
            continue
        poss = possession[i]
        if poss is None or np.isnan(ball[i - env_lag]).any():
            continue
        defending = "Away" if poss == "Home" else "Home"
        for p, pid in enumerate(game.player_ids):
            if game.teams[p] != defending:
                continue
            group = groups.get(pid)
            if group not in POSITION_GROUPS:
                continue  # excludes goalkeeper and uninferred players
            pos, v0, v1 = xy[i, p], vel[i, p], vel[i + horizon, p]
            if np.isnan(v0).any() or np.isnan(v1).any():
                continue
            team_mask = game.team_mask(defending)
            opp_mask = ~team_mask
            feats = force_features(
                pos,
                v0,
                xy[i - env_lag, team_mask],
                xy[i - env_lag, opp_mask],
                ball[i - env_lag],
            )
            if feats is None:
                continue
            out[group]["X"].append(feats)
            out[group]["y"].append(v1 - v0)
            out[group]["frame"].append(i)
            out[group]["player"].append(pid)
    return {
        g: {
            "X": np.array(d["X"]),
            "y": np.array(d["y"]),
            "frame": np.array(d["frame"]),
            "player": np.array(d["player"]),
        }
        for g, d in out.items()
    }


# ---------------------------------------------------------------------------
# Fitting
# ---------------------------------------------------------------------------


def fit_ridge(
    X: np.ndarray, y: np.ndarray, alpha: float = 1.0
) -> np.ndarray:
    """Ridge fit with stacked x/y rows; returns (6,) coefficients."""
    n = X.shape[0]
    if n == 0:
        return np.full(len(FORCE_NAMES), np.nan)
    x_block = X.reshape(n, len(FORCE_NAMES), 2)
    design = np.concatenate([x_block[:, :, 0], x_block[:, :, 1]], axis=0)
    target = np.concatenate([y[:, 0], y[:, 1]], axis=0)
    gram = design.T @ design + alpha * np.eye(design.shape[1])
    return np.linalg.solve(gram, design.T @ target)


def group_speed_caps(calibration_path: Path) -> dict[str, float]:
    """Read Metrica-source effective-speed p75 caps per position group."""
    library = json.loads(calibration_path.read_text(encoding="utf-8"))
    caps: dict[str, float] = {}
    for group in POSITION_GROUPS:
        entry = (
            library.get("groups", {})
            .get(group, {})
            .get("sources", {})
            .get("metrica", {})
            .get("effective_speed", {})
        )
        caps[group] = float(entry.get("p75") or np.nan)
    return caps


# ---------------------------------------------------------------------------
# Rollout validation
# ---------------------------------------------------------------------------


def rollout_positions(
    game: GameArrays,
    groups: dict[str, str],
    possession: np.ndarray,
    coefficients: dict[str, np.ndarray],
    caps: dict[str, float],
    horizon: int = HORIZON_FRAMES,
    rollout: int = ROLLOUT_FRAMES,
    env_lag: int = ENV_LAG_FRAMES,
    step: int = 25,
) -> dict[str, dict[str, Any]]:
    """Simulate 1 s of defensive movement against a ground-truth environment.

    The environment (ball, teammates, opponents) is taken from the true
    frames, read ``env_lag`` frames before each simulated step (reaction
    lag); only the defender's own position/velocity is simulated. Dead
    reckoning extrapolates the initial velocity. Returns per-group RMSEs.
    """
    xy, ball = orient_game(game, groups)
    vel = derive_velocities(xy)
    n = game.frame.shape[0]
    errors: dict[str, dict[str, list[float]]] = {
        g: {"model": [], "dead_reckoning": []} for g in POSITION_GROUPS
    }
    for i in range(env_lag, n - rollout, step):
        if game.period[i] != game.period[i + rollout]:
            continue
        if game.period[i] != game.period[i - env_lag]:
            continue
        poss = possession[i]
        if poss is None or np.isnan(ball[i - env_lag]).any():
            continue
        defending = "Away" if poss == "Home" else "Home"
        team_mask = game.team_mask(defending)
        opp_mask = ~team_mask
        for p, pid in enumerate(game.player_ids):
            if game.teams[p] != defending:
                continue
            group = groups.get(pid)
            if group not in POSITION_GROUPS:
                continue
            coef = coefficients.get(group)
            cap = caps.get(group, np.nan)
            if coef is None or np.isnan(coef).any():
                continue
            pos_true = xy[i + rollout, p]
            if np.isnan(pos_true).any() or np.isnan(vel[i, p]).any():
                continue
            # dead reckoning
            pred_dr = xy[i, p] + vel[i, p] * rollout * DT
            # model rollout: two 0.4 s force steps + one 0.2 s carry step
            pos = xy[i, p].copy()
            v = vel[i, p].copy()
            t_cursor = i
            for advance in (horizon, horizon, rollout - 2 * horizon):
                if advance <= 0:
                    continue
                env_t = max(t_cursor - env_lag, 0)
                feats = force_features(
                    pos, v, xy[env_t, team_mask], xy[env_t, opp_mask], ball[env_t]
                )
                if feats is not None:
                    dv = (feats.reshape(len(FORCE_NAMES), 2) * coef[:, None]).sum(axis=0)
                    v = v + dv
                speed = np.linalg.norm(v)
                if not np.isnan(cap) and speed > cap and speed > 1e-9:
                    v = v * (cap / speed)
                pos = pos + v * advance * DT
                t_cursor = min(t_cursor + advance, i + rollout)
            if np.isnan(pos).any():
                continue
            errors[group]["model"].append(float(np.linalg.norm(pos - pos_true)))
            errors[group]["dead_reckoning"].append(
                float(np.linalg.norm(pred_dr - pos_true))
            )
    summary: dict[str, dict[str, Any]] = {}
    for g, d in errors.items():
        model = np.array(d["model"])
        dr = np.array(d["dead_reckoning"])
        if model.size == 0:
            summary[g] = {"samples": 0}
            continue
        summary[g] = {
            "samples": int(model.size),
            "rmse_model": float(np.sqrt(np.mean(model**2))),
            "rmse_dead_reckoning": float(np.sqrt(np.mean(dr**2))),
            "mae_model": float(model.mean()),
            "mae_dead_reckoning": float(dr.mean()),
            "gate_pass": bool(np.sqrt(np.mean(model**2)) < np.sqrt(np.mean(dr**2))),
        }
    return summary
