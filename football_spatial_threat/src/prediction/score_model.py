"""Poisson score model for a neutral international knockout match."""

from __future__ import annotations

from dataclasses import asdict
from math import exp, factorial

import numpy as np
import pandas as pd

from .config import MatchConfig, ModelConfig


def compute_internal_elo(results: pd.DataFrame, cutoff) -> dict[str, float]:
    """Compute a simple pre-match Elo table from historical completed matches."""
    completed = results.loc[
        results["home_score"].notna() & results["away_score"].notna() & (results["date"] < cutoff)
    ].sort_values("date")
    ratings: dict[str, float] = {}
    for _, row in completed.iterrows():
        home = str(row["home_team"])
        away = str(row["away_team"])
        home_rating = ratings.get(home, 1500.0)
        away_rating = ratings.get(away, 1500.0)
        neutral = str(row.get("neutral", "")).upper() == "TRUE"
        home_advantage = 0.0 if neutral else 60.0
        expected_home = 1.0 / (10 ** (-(home_rating + home_advantage - away_rating) / 400.0) + 1.0)
        home_score = float(row["home_score"])
        away_score = float(row["away_score"])
        actual_home = 1.0 if home_score > away_score else 0.5 if home_score == away_score else 0.0
        goal_diff = abs(home_score - away_score)
        goal_multiplier = 1.0 if goal_diff <= 1 else 1.5 if goal_diff == 2 else (11.0 + goal_diff) / 8.0
        k_value = _elo_k_value(str(row.get("tournament", "")))
        change = k_value * goal_multiplier * (actual_home - expected_home)
        ratings[home] = home_rating + change
        ratings[away] = away_rating - change
    return ratings


def fit_base_poisson_model(
    results_window: pd.DataFrame,
    all_results: pd.DataFrame,
    match: MatchConfig,
    config: ModelConfig,
) -> dict[str, object]:
    """Estimate base expected goals and score probabilities."""
    ratings = compute_internal_elo(all_results, match.kickoff_utc)
    team_rows = _to_team_match_rows(results_window, ratings, config)
    if team_rows.empty:
        raise ValueError("No completed prematch rows are available for the configured data window.")
    global_goal_rate = float(np.average(team_rows["goals_for"], weights=team_rows["time_weight"]))
    mean_opponent_elo = float(team_rows["opponent_elo"].mean())

    home_profile = _team_profile(team_rows, match.home_team, match, config, global_goal_rate, mean_opponent_elo)
    away_profile = _team_profile(team_rows, match.away_team, match, config, global_goal_rate, mean_opponent_elo)
    lambda_home = _lambda_for_match(home_profile, away_profile, ratings, match.home_team, match.away_team, config, global_goal_rate)
    lambda_away = _lambda_for_match(away_profile, home_profile, ratings, match.away_team, match.home_team, config, global_goal_rate)
    matrix = score_probability_matrix(lambda_home, lambda_away, config.score_matrix_max_goals)
    outcome_probs = outcome_probabilities(lambda_home, lambda_away, config.outcome_max_goals)
    return {
        "lambda_france_base": lambda_home,
        "lambda_spain_base": lambda_away,
        "score_probability_matrix_0_to_5": matrix,
        "outcome_probabilities": outcome_probs,
        "team_profiles": {match.home_team: home_profile, match.away_team: away_profile},
        "internal_elo": {match.home_team: ratings.get(match.home_team), match.away_team: ratings.get(match.away_team)},
        "global_goal_rate": global_goal_rate,
        "model_parameters": asdict(config),
    }


def score_probability_matrix(lambda_home: float, lambda_away: float, max_goals: int) -> list[list[float]]:
    """Return independent Poisson probabilities for scores from 0 to max_goals."""
    home_probs = np.array([_poisson_pmf(goals, lambda_home) for goals in range(max_goals + 1)])
    away_probs = np.array([_poisson_pmf(goals, lambda_away) for goals in range(max_goals + 1)])
    return np.outer(home_probs, away_probs).tolist()


def outcome_probabilities(lambda_home: float, lambda_away: float, max_goals: int) -> dict[str, float]:
    """Calculate 90-minute outcome and common totals probabilities."""
    matrix = np.array(score_probability_matrix(lambda_home, lambda_away, max_goals))
    home_win = float(np.tril(matrix, -1).sum())
    draw = float(np.trace(matrix))
    away_win = float(np.triu(matrix, 1).sum())
    tail = max(0.0, 1.0 - home_win - draw - away_win)
    total_probs = {}
    for i in range(max_goals + 1):
        for j in range(max_goals + 1):
            total_probs[(i, j)] = matrix[i, j]
    over_2_5 = float(sum(prob for (i, j), prob in total_probs.items() if i + j >= 3))
    btts = float(sum(prob for (i, j), prob in total_probs.items() if i >= 1 and j >= 1))
    return {
        "france_win_90": home_win,
        "draw_90": draw,
        "spain_win_90": away_win,
        "tail_probability_above_grid": tail,
        "over_2_5": over_2_5,
        "under_2_5": 1.0 - over_2_5,
        "both_teams_to_score": btts,
    }


def top_scores(matrix: list[list[float]], limit: int = 5) -> list[dict[str, float | str]]:
    """Return the most likely scorelines from a score matrix."""
    rows = []
    for home_goals, row in enumerate(matrix):
        for away_goals, probability in enumerate(row):
            rows.append(
                {
                    "score": f"{home_goals}-{away_goals}",
                    "france_goals": home_goals,
                    "spain_goals": away_goals,
                    "probability": float(probability),
                }
            )
    return sorted(rows, key=lambda item: item["probability"], reverse=True)[:limit]


def _to_team_match_rows(results: pd.DataFrame, ratings: dict[str, float], config: ModelConfig) -> pd.DataFrame:
    rows = []
    for _, row in results.iterrows():
        days_since = (results["date"].max() - row["date"]).days
        base = {
            "date": row["date"],
            "tournament": row["tournament"],
            "neutral": bool(row["neutral"]),
            "is_knockout": _is_knockout(row),
            "competition_weight": _competition_weight(str(row["tournament"])),
            "days_since": max(days_since, 0),
        }
        rows.append(
            {
                **base,
                "team": row["home_team"],
                "opponent": row["away_team"],
                "goals_for": float(row["home_score"]),
                "goals_against": float(row["away_score"]),
                "opponent_elo": ratings.get(str(row["away_team"]), 1500.0),
            }
        )
        rows.append(
            {
                **base,
                "team": row["away_team"],
                "opponent": row["home_team"],
                "goals_for": float(row["away_score"]),
                "goals_against": float(row["home_score"]),
                "opponent_elo": ratings.get(str(row["home_team"]), 1500.0),
            }
        )
    team_rows = pd.DataFrame(rows)
    team_rows["time_weight"] = np.exp(-config.decay_rate * team_rows["days_since"]) * team_rows["competition_weight"]
    return team_rows


def _team_profile(
    team_rows: pd.DataFrame,
    team: str,
    match: MatchConfig,
    config: ModelConfig,
    global_goal_rate: float,
    mean_opponent_elo: float,
) -> dict[str, object]:
    rows = team_rows.loc[team_rows["team"].eq(team)].sort_values("date").copy()
    if rows.empty:
        raise ValueError(f"No rows found for {team} in the prematch data window.")
    rows["time_weight"] = np.exp(-config.decay_rate * (match.kickoff_utc - rows["date"]).dt.days) * rows[
        "competition_weight"
    ]
    attack_adjuster = (rows["opponent_elo"] / mean_opponent_elo).pow(config.opponent_strength_exponent)
    defense_adjuster = (mean_opponent_elo / rows["opponent_elo"]).pow(config.opponent_strength_exponent)
    adjusted_gf = rows["goals_for"] * attack_adjuster
    adjusted_ga = rows["goals_against"] * defense_adjuster
    last5 = rows.tail(5)
    last15 = rows.tail(15)
    weighted_gf = float(np.average(adjusted_gf, weights=rows["time_weight"]))
    weighted_ga = float(np.average(adjusted_ga, weights=rows["time_weight"]))
    last5_gf = float(last5["goals_for"].mean())
    last5_ga = float(last5["goals_against"].mean())
    last15_gf = float(last15["goals_for"].mean())
    last15_ga = float(last15["goals_against"].mean())
    attack_index = _blend_index(weighted_gf, last5_gf, last15_gf, global_goal_rate, config)
    defense_concede_index = _blend_index(weighted_ga, last5_ga, last15_ga, global_goal_rate, config)
    return {
        "matches_used": int(len(rows)),
        "date_range": [rows["date"].min().date().isoformat(), rows["date"].max().date().isoformat()],
        "weighted_goals_for": weighted_gf,
        "weighted_goals_against": weighted_ga,
        "last5_goals_for_per_match": last5_gf,
        "last5_goals_against_per_match": last5_ga,
        "last15_goals_for_per_match": last15_gf,
        "last15_goals_against_per_match": last15_ga,
        "attack_index": float(np.clip(attack_index, 0.55, 1.75)),
        "defense_concede_index": float(np.clip(defense_concede_index, 0.45, 1.65)),
        "recent_matches": [
            {
                "date": row["date"].date().isoformat(),
                "team": row["team"],
                "opponent": row["opponent"],
                "goals_for": int(row["goals_for"]),
                "goals_against": int(row["goals_against"]),
                "tournament": row["tournament"],
            }
            for _, row in rows.tail(8).iterrows()
        ],
    }


def _lambda_for_match(
    attack_profile: dict[str, object],
    defense_profile: dict[str, object],
    ratings: dict[str, float],
    team: str,
    opponent: str,
    config: ModelConfig,
    global_goal_rate: float,
) -> float:
    elo_diff = ratings.get(team, 1500.0) - ratings.get(opponent, 1500.0)
    elo_multiplier = exp(elo_diff / config.elo_scale)
    value = (
        global_goal_rate
        * float(attack_profile["attack_index"])
        * float(defense_profile["defense_concede_index"])
        * elo_multiplier
        * config.knockout_low_risk_factor
        * config.neutral_ground_factor
    )
    return float(np.clip(value, config.min_lambda, config.max_lambda))


def _blend_index(weighted_value: float, last5_value: float, last15_value: float, baseline: float, config: ModelConfig) -> float:
    blended = (
        config.adjusted_recent_weight * weighted_value
        + config.recent5_weight * last5_value
        + config.recent15_weight * last15_value
    )
    return blended / max(baseline, 1e-9)


def _poisson_pmf(k: int, lam: float) -> float:
    return float(exp(-lam) * lam**k / factorial(k))


def _competition_weight(tournament: str) -> float:
    tournament_lower = tournament.lower()
    if "fifa world cup" in tournament_lower:
        return 1.35
    if "uefa euro" in tournament_lower:
        return 1.25
    if "nations league" in tournament_lower:
        return 1.15
    if "qualification" in tournament_lower or "qualifier" in tournament_lower:
        return 1.10
    if "friendly" in tournament_lower:
        return 0.85
    return 1.0


def _elo_k_value(tournament: str) -> float:
    tournament_lower = tournament.lower()
    if "fifa world cup" in tournament_lower:
        return 50.0
    if "uefa euro" in tournament_lower:
        return 45.0
    if "qualification" in tournament_lower or "qualifier" in tournament_lower:
        return 35.0
    if "friendly" in tournament_lower:
        return 20.0
    return 30.0


def _is_knockout(row: pd.Series) -> bool:
    tournament = str(row.get("tournament", "")).lower()
    return "world cup" in tournament and pd.Timestamp(row["date"]).date().isoformat() >= "2026-07-01"
