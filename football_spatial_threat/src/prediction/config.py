"""Configuration for the France vs Spain prematch prediction run."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone


UTC = timezone.utc


@dataclass(frozen=True)
class MatchConfig:
    """Match metadata and hard data-cutoff guardrails."""

    home_team: str = "France"
    away_team: str = "Spain"
    competition: str = "2026 FIFA World Cup"
    round_name: str = "Semi-final"
    venue: str = "Dallas Stadium"
    city: str = "Dallas"
    kickoff_utc: datetime = datetime(2026, 7, 14, 19, 0, tzinfo=UTC)
    data_start: datetime = datetime(2023, 7, 14, 0, 0, tzinfo=UTC)
    min_prediction_lead_minutes: int = 1


@dataclass(frozen=True)
class ModelConfig:
    """Model parameters that must be reported for reproducibility."""

    decay_rate: float = 0.0022
    recent5_weight: float = 0.23
    recent15_weight: float = 0.15
    adjusted_recent_weight: float = 0.62
    opponent_strength_exponent: float = 0.35
    elo_scale: float = 1200.0
    knockout_low_risk_factor: float = 0.91
    neutral_ground_factor: float = 1.0
    min_lambda: float = 0.25
    max_lambda: float = 3.50
    score_matrix_max_goals: int = 5
    outcome_max_goals: int = 10
    tactical_adjustment_cap: float = 0.15
    monte_carlo_runs: int = 50_000
    random_seed: int = 20260714
    extra_time_goal_scale: float = 0.286
    penalty_elo_cap: float = 0.015
    penalty_elo_divisor: float = 10_000.0
    market_calibration_enabled: bool = False


@dataclass(frozen=True)
class SourceConfig:
    """External source locations and manually recorded market snapshot."""

    results_csv_url: str = "https://raw.githubusercontent.com/martj42/international_results/master/results.csv"
    results_source_name: str = "martj42/international_results results.csv"
    fifa_match_centre_url: str = (
        "https://www.fifa.com/en/match-centre/match/17/285023/289290/400021541"
        "?date=2026-07-14&gender=2"
    )
    world_football_elo_url: str = "https://eloratings.net/"
    ap_preview_url: str = "https://apnews.com/article/world-cup-semifinals-france-spain-1fcbd397cb402688024b706f222b1b93"
    fourfourtwo_scores_url: str = "https://www.fourfourtwo.com/competition/all-of-the-world-cup-scores-so-far-at-the-2026-tournament"
    team_news_url: str = "https://www.barcablaugranes.com/world-cup-2026/126534/france-spain-world-cup-2026-team-news-preview-lineups-prediction"
    market_odds_url: str = "https://www.thesun.ie/sport/17288125/irish-tv-channel-spain-france-stream-time-odds/"
    external_elo_snapshot: dict[str, int] = field(default_factory=lambda: {"Spain": 2190, "France": 2163})
    market_decimal_odds_90: dict[str, float] = field(
        default_factory=lambda: {"France": 2.30, "Draw": 3.00, "Spain": 3.20}
    )
    market_decimal_odds_advance: dict[str, float] = field(default_factory=lambda: {"France": 1.6667, "Spain": 2.10})


MATCH_CONFIG = MatchConfig()
MODEL_CONFIG = ModelConfig()
SOURCE_CONFIG = SourceConfig()

