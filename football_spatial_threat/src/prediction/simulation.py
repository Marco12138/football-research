"""Monte Carlo advancement simulation."""

from __future__ import annotations

import numpy as np

from .config import ModelConfig


def run_monte_carlo(
    lambda_france: float,
    lambda_spain: float,
    france_elo: float,
    spain_elo: float,
    config: ModelConfig,
) -> dict[str, object]:
    """Simulate 90 minutes, extra time and penalties with a fixed seed."""
    rng = np.random.default_rng(config.random_seed)
    france_90 = rng.poisson(lambda_france, size=config.monte_carlo_runs)
    spain_90 = rng.poisson(lambda_spain, size=config.monte_carlo_runs)
    france_win_90 = france_90 > spain_90
    spain_win_90 = spain_90 > france_90
    draw_90 = france_90 == spain_90

    france_advance = france_win_90.copy()
    spain_advance = spain_win_90.copy()
    extra_time_count = int(draw_90.sum())
    penalty_count = 0
    france_penalty_prior = _penalty_prior(france_elo, spain_elo, config)

    if extra_time_count:
        france_extra = rng.poisson(lambda_france * config.extra_time_goal_scale, size=extra_time_count)
        spain_extra = rng.poisson(lambda_spain * config.extra_time_goal_scale, size=extra_time_count)
        draw_indices = np.flatnonzero(draw_90)
        france_after_extra = france_extra > spain_extra
        spain_after_extra = spain_extra > france_extra
        still_draw = france_extra == spain_extra
        france_advance[draw_indices[france_after_extra]] = True
        spain_advance[draw_indices[spain_after_extra]] = True
        penalty_count = int(still_draw.sum())
        if penalty_count:
            penalty_indices = draw_indices[still_draw]
            france_penalty_wins = rng.random(penalty_count) < france_penalty_prior
            france_advance[penalty_indices[france_penalty_wins]] = True
            spain_advance[penalty_indices[~france_penalty_wins]] = True

    score_counts: dict[str, int] = {}
    for f_goals, s_goals in zip(france_90, spain_90):
        score = f"{int(f_goals)}-{int(s_goals)}"
        score_counts[score] = score_counts.get(score, 0) + 1
    top_simulated_scores = [
        {"score": score, "probability": count / config.monte_carlo_runs}
        for score, count in sorted(score_counts.items(), key=lambda item: item[1], reverse=True)[:10]
    ]
    return {
        "runs": config.monte_carlo_runs,
        "random_seed": config.random_seed,
        "france_win_90_mc": float(france_win_90.mean()),
        "draw_90_mc": float(draw_90.mean()),
        "spain_win_90_mc": float(spain_win_90.mean()),
        "extra_time_probability": float(draw_90.mean()),
        "penalty_probability": float(penalty_count / config.monte_carlo_runs),
        "france_advance_probability": float(france_advance.mean()),
        "spain_advance_probability": float(spain_advance.mean()),
        "penalty_prior_france": france_penalty_prior,
        "penalty_prior_spain": 1.0 - france_penalty_prior,
        "top_simulated_scores": top_simulated_scores,
    }


def _penalty_prior(france_elo: float, spain_elo: float, config: ModelConfig) -> float:
    elo_edge = np.clip((france_elo - spain_elo) / config.penalty_elo_divisor, -config.penalty_elo_cap, config.penalty_elo_cap)
    return float(0.5 + elo_edge)


def market_implied_probabilities(decimal_odds: dict[str, float]) -> dict[str, float]:
    """Convert decimal odds into overround-normalized implied probabilities."""
    raw = {key: 1.0 / value for key, value in decimal_odds.items()}
    total = sum(raw.values())
    return {key: value / total for key, value in raw.items()}


def compare_with_prior(model: dict[str, float], prior: dict[str, float]) -> list[dict[str, float | str]]:
    """Return model-minus-prior differences for user supplied priors."""
    rows = []
    for key, prior_value in prior.items():
        if key in model:
            rows.append(
                {
                    "metric": key,
                    "model_probability": float(model[key]),
                    "manual_prior_probability": float(prior_value),
                    "difference_model_minus_prior": float(model[key] - prior_value),
                }
            )
    return rows

