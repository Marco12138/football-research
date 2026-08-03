"""Tracking-geometry position-group inference for anonymous roster samples.

Metrica Sample Games 1 and 2 ship continuous 25 Hz tracking for anonymized
teams without any roster position metadata. To keep those matches inside the
source-layered calibration library, broad position groups are inferred from
observed tracking geometry only:

- the goalkeeper is the player with the smallest median distance to the
  nearest goal line, per team and period, accepted only when clearly closer
  to the goal line than every teammate;
- each team's frames are oriented so the team defends the left goal (using
  its goalkeeper's side), which normalizes the half-time side switch;
- outfield players are ranked by oriented median x into defensive, middle,
  and attacking lines, and wide versus central roles are separated by the
  oriented median lateral offset from the pitch centre line.

The result is a tactical-role heuristic, never a real identity or a
provider-documented position. Consumers must label it as
``tracking_inferred`` provenance.
"""

from __future__ import annotations

from collections import defaultdict

import numpy as np

from ..tracking.models import TrackingSequence


PITCH_LENGTH = 120.0
PITCH_WIDTH = 80.0
GOAL_LINE_GOALKEEPER_RADIUS = 25.0
GOALKEEPER_MIN_MARGIN = 4.0
WIDE_CHANNEL_OFFSET = 12.0


def infer_position_groups_from_tracking(
    sequence: TrackingSequence,
) -> dict[str, str]:
    """Infer broad position groups from detected tracking geometry only."""
    observations: dict[str, list[tuple[int, float, float]]] = defaultdict(list)
    teams: dict[str, str] = {}
    for frame in sequence.frames:
        if not frame.is_observed:
            continue
        for player in frame.players:
            if (
                not player.position_valid
                or player.is_provider_extrapolated is True
                or player.player_id is None
            ):
                continue
            player_id = str(player.player_id)
            teams[player_id] = str(player.team_name or player.team_id or "")
            observations[player_id].append(
                (int(frame.period), float(player.x), float(player.y))
            )
    output: dict[str, str] = {}
    for team in sorted(set(teams.values())):
        members = [
            player_id for player_id, name in teams.items() if name == team
        ]
        output.update(_infer_team_groups(members, observations))
    return output


def _infer_team_groups(
    members: list[str],
    observations: dict[str, list[tuple[int, float, float]]],
) -> dict[str, str]:
    """Infer groups for one team from per-period oriented geometry."""
    goal_line_distance: dict[str, float] = {}
    for player_id in members:
        points = observations[player_id]
        distances = [min(x, PITCH_LENGTH - x) for _, x, _ in points]
        goal_line_distance[player_id] = float(np.median(distances))
    ranked_by_goal = sorted(
        members,
        key=lambda player_id: (goal_line_distance[player_id], player_id),
    )
    goalkeeper = ranked_by_goal[0]
    challenger_distance = (
        goal_line_distance[ranked_by_goal[1]]
        if len(ranked_by_goal) > 1
        else float("inf")
    )
    if (
        goal_line_distance[goalkeeper] > GOAL_LINE_GOALKEEPER_RADIUS
        or challenger_distance - goal_line_distance[goalkeeper]
        < GOALKEEPER_MIN_MARGIN
    ):
        # No clearly identifiable goalkeeper means the clip does not support
        # an honest geometric role inference for this team.
        return {}
    keeper_points = observations[goalkeeper]
    keeper_side_by_period = {
        period: float(np.median([x for p, x, _ in keeper_points if p == period]))
        for period in {p for p, _, _ in keeper_points}
    }

    oriented: dict[str, list[tuple[float, float]]] = {}
    for player_id in members:
        points: list[tuple[float, float]] = []
        for period, x, y in observations[player_id]:
            keeper_x = keeper_side_by_period.get(period)
            if keeper_x is not None and keeper_x > PITCH_LENGTH / 2:
                points.append((PITCH_LENGTH - x, PITCH_WIDTH - y))
            else:
                points.append((x, y))
        oriented[player_id] = points

    outfield = [player_id for player_id in members if player_id != goalkeeper]
    median_x = {
        player_id: float(np.median([x for x, _ in oriented[player_id]]))
        for player_id in outfield
    }
    median_width = {
        player_id: float(
            np.median([abs(y - PITCH_WIDTH / 2) for _, y in oriented[player_id]])
        )
        for player_id in outfield
    }
    ranked = sorted(outfield, key=lambda player_id: (median_x[player_id], player_id))
    lines = _line_assignments(ranked)
    groups: dict[str, str] = {goalkeeper: "goalkeeper"}
    for player_id, line in lines.items():
        wide = median_width[player_id] >= WIDE_CHANNEL_OFFSET
        if line == "defense":
            groups[player_id] = "fullback" if wide else "center_back"
        elif line == "attack":
            groups[player_id] = "winger" if wide else "forward"
        else:
            groups[player_id] = "midfielder"
    return groups


def _line_assignments(ranked: list[str]) -> dict[str, str]:
    """Split ranked outfield players into defense/midfield/attack lines."""
    count = len(ranked)
    if count == 0:
        return {}
    defense_count = max(2, round(count * 0.4))
    attack_count = max(1, round(count * 0.2))
    if defense_count + attack_count >= count:
        defense_count = max(1, count - attack_count - 1)
    assignments: dict[str, str] = {}
    for index, player_id in enumerate(ranked):
        if index < defense_count:
            assignments[player_id] = "defense"
        elif index >= count - attack_count:
            assignments[player_id] = "attack"
        else:
            assignments[player_id] = "midfield"
    return assignments
