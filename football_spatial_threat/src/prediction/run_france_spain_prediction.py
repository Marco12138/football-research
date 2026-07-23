"""Run the France vs Spain 2026 World Cup semi-final prematch prediction."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from .config import MATCH_CONFIG, MODEL_CONFIG, SOURCE_CONFIG
from .data_sources import build_source_manifest, config_as_report_dict, fetch_results_csv, filter_completed_prematch_results
from .report import enrich_top_scores, write_json, write_markdown_report, write_summary_csv
from .score_model import fit_base_poisson_model, outcome_probabilities, score_probability_matrix
from .simulation import compare_with_prior, market_implied_probabilities, run_monte_carlo
from .spatial_scenarios import adjusted_lambdas, derive_tactical_adjustments, run_spatial_scenarios
from .visualization import plot_outcome_probabilities, plot_score_matrix, plot_tactical_comparison, plot_threat_grid


PROJECT_ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = PROJECT_ROOT / "data" / "raw" / "prematch_prediction"
PREDICTION_DIR = PROJECT_ROOT / "outputs" / "predictions"
REPORT_DIR = PROJECT_ROOT / "outputs" / "reports"
FIGURE_DIR = PROJECT_ROOT / "outputs" / "figures"


MANUAL_PRIOR = {
    "france_win_90": 0.39,
    "draw_90": 0.31,
    "spain_win_90": 0.30,
    "france_advance_probability": 0.55,
    "spain_advance_probability": 0.45,
}


def main() -> None:
    """Execute the full prematch prediction pipeline and write artifacts."""
    generated_at = datetime.now(timezone.utc)
    _assert_prematch_run(generated_at)

    results, results_metadata = fetch_results_csv(SOURCE_CONFIG, RAW_DIR / "international_results.csv")
    prematch_results, guard = filter_completed_prematch_results(results, MATCH_CONFIG)
    sources = build_source_manifest(SOURCE_CONFIG, results_metadata, guard)

    base = fit_base_poisson_model(prematch_results, results, MATCH_CONFIG, MODEL_CONFIG)
    spatial = run_spatial_scenarios()
    tactical_adjustments = derive_tactical_adjustments(spatial, MODEL_CONFIG)
    lambdas = adjusted_lambdas(
        float(base["lambda_france_base"]),
        float(base["lambda_spain_base"]),
        tactical_adjustments,
    )
    adjusted_matrix = score_probability_matrix(
        lambdas["lambda_france_adjusted"],
        lambdas["lambda_spain_adjusted"],
        MODEL_CONFIG.score_matrix_max_goals,
    )
    adjusted_outcomes = outcome_probabilities(
        lambdas["lambda_france_adjusted"],
        lambdas["lambda_spain_adjusted"],
        MODEL_CONFIG.outcome_max_goals,
    )
    simulation = run_monte_carlo(
        lambdas["lambda_france_adjusted"],
        lambdas["lambda_spain_adjusted"],
        float(base["internal_elo"][MATCH_CONFIG.home_team]),
        float(base["internal_elo"][MATCH_CONFIG.away_team]),
        MODEL_CONFIG,
    )
    final_prediction = {
        **lambdas,
        "score_probability_matrix_0_to_5": adjusted_matrix,
        "outcome_probabilities": adjusted_outcomes,
        "simulation": simulation,
    }
    enrich_top_scores(final_prediction)

    market_comparison = _market_comparison(final_prediction)
    prior_comparison = compare_with_prior(
        {
            "france_win_90": adjusted_outcomes["france_win_90"],
            "draw_90": adjusted_outcomes["draw_90"],
            "spain_win_90": adjusted_outcomes["spain_win_90"],
            "france_advance_probability": simulation["france_advance_probability"],
            "spain_advance_probability": simulation["spain_advance_probability"],
        },
        MANUAL_PRIOR,
    )

    figure_paths = {
        "score_probability_matrix": str(plot_score_matrix(adjusted_matrix, FIGURE_DIR / "score_probability_matrix.png")),
        "outcome_probabilities": str(
            plot_outcome_probabilities(adjusted_outcomes, simulation, FIGURE_DIR / "outcome_probabilities.png")
        ),
        "spain_possession_threat": str(
            plot_threat_grid(
                spatial["scenario_grids"]["spain_possession"],
                FIGURE_DIR / "spain_possession_threat.png",
                "Spain possession threat scenario",
            )
        ),
        "france_transition_threat": str(
            plot_threat_grid(
                spatial["scenario_grids"]["france_transition"],
                FIGURE_DIR / "france_transition_threat.png",
                "France transition threat scenario",
            )
        ),
        "tactical_matchup_comparison": str(
            plot_tactical_comparison(tactical_adjustments, FIGURE_DIR / "tactical_matchup_comparison.png")
        ),
    }

    payload = {
        "run_metadata": {
            "generated_at_utc": generated_at.isoformat(),
            "prediction_cutoff_utc": generated_at.isoformat(),
            "prematch_guard": "Run is allowed only before kickoff_utc; results dated on kickoff day are excluded.",
            "market_calibration_enabled": MODEL_CONFIG.market_calibration_enabled,
        },
        "match": config_as_report_dict(MATCH_CONFIG, SOURCE_CONFIG),
        "sources": sources,
        "missing_data": _missing_data_notes(),
        "base_model": base,
        "spatial_scenarios": {
            "scenario_metrics": spatial["scenario_metrics"],
            "spatial_model_parameters": spatial["spatial_model_parameters"],
            "data_status": spatial["data_status"],
        },
        "tactical_adjustments": tactical_adjustments,
        "final_prediction": final_prediction,
        "market_comparison": market_comparison,
        "manual_prior": MANUAL_PRIOR,
        "manual_prior_comparison": prior_comparison,
        "figures": figure_paths,
        "post_match_review_record": {
            "fields_to_fill_after_match": [
                "actual_90_score",
                "extra_time_score",
                "penalty_score",
                "official_starting_xi",
                "xg_by_team",
                "shots_by_team",
                "set_piece_xg",
                "pressure_success",
                "tracking_or_360_source",
                "calibration_error_notes",
            ]
        },
    }

    json_path = write_json(payload, PREDICTION_DIR / "france_spain_prediction.json")
    csv_path = write_summary_csv(payload, PREDICTION_DIR / "france_spain_prediction.csv")
    report_path = write_markdown_report(payload, REPORT_DIR / "france_spain_prematch_report.md")
    print(f"Prediction JSON: {json_path}")
    print(f"Prediction CSV: {csv_path}")
    print(f"Report: {report_path}")
    for name, path in figure_paths.items():
        print(f"Figure {name}: {path}")
    _print_console_summary(payload)


def _assert_prematch_run(generated_at: datetime) -> None:
    latest_allowed = MATCH_CONFIG.kickoff_utc
    if generated_at >= latest_allowed:
        raise RuntimeError(
            f"Prediction run blocked: generated_at_utc={generated_at.isoformat()} is not before "
            f"kickoff_utc={MATCH_CONFIG.kickoff_utc.isoformat()}."
        )


def _market_comparison(final_prediction: dict[str, object]) -> list[dict[str, float | str | None]]:
    market_90 = market_implied_probabilities(SOURCE_CONFIG.market_decimal_odds_90)
    market_advance = market_implied_probabilities(SOURCE_CONFIG.market_decimal_odds_advance)
    model_values = {
        "France 90 win": final_prediction["outcome_probabilities"]["france_win_90"],
        "Draw 90": final_prediction["outcome_probabilities"]["draw_90"],
        "Spain 90 win": final_prediction["outcome_probabilities"]["spain_win_90"],
        "France advance": final_prediction["simulation"]["france_advance_probability"],
        "Spain advance": final_prediction["simulation"]["spain_advance_probability"],
    }
    market_values = {
        "France 90 win": market_90["France"],
        "Draw 90": market_90["Draw"],
        "Spain 90 win": market_90["Spain"],
        "France advance": market_advance["France"],
        "Spain advance": market_advance["Spain"],
    }
    return [
        {
            "metric": metric,
            "model_probability": float(model_value),
            "market_implied_probability": float(market_values[metric]),
            "difference": float(model_value - market_values[metric]),
        }
        for metric, model_value in model_values.items()
    ]


def _missing_data_notes() -> list[str]:
    return [
        "No public structured pre-kickoff feed with complete xG, shot locations, pressures, progressive passes and box entries for all 2026 matches was ingested.",
        "No legal full tracking feed or SkillCorner-style dataset was available; spatial outputs are labelled scenario simulation.",
        "StatsBomb 360 for the target match cannot exist before kickoff; historical StatsBomb 360 is not used as if it were France-Spain 2026 tracking.",
        "Official final starting lineups were not available as structured input at model runtime; lineup adjustment is set to 0.",
        "Reliable penalty-taker and goalkeeper penalty datasets were not available; penalty simulation uses a near-50/50 Elo-capped prior.",
        "Public market odds are included only as an external comparison and are not model inputs while calibration_with_market=false.",
    ]


def _print_console_summary(payload: dict[str, object]) -> None:
    final = payload["final_prediction"]
    tactical = payload["tactical_adjustments"]
    print("\nKey results")
    print(f"France base xG/lambda: {final['lambda_france_base']:.3f}")
    print(f"Spain base xG/lambda: {final['lambda_spain_base']:.3f}")
    print(f"France tactical adjustment: {tactical['france']['total_tactical_adjustment']:.3%}")
    print(f"Spain tactical adjustment: {tactical['spain']['total_tactical_adjustment']:.3%}")
    print(f"France 90 win: {final['outcome_probabilities']['france_win_90']:.3%}")
    print(f"Draw 90: {final['outcome_probabilities']['draw_90']:.3%}")
    print(f"Spain 90 win: {final['outcome_probabilities']['spain_win_90']:.3%}")
    print(f"France advance: {final['simulation']['france_advance_probability']:.3%}")
    print(f"Spain advance: {final['simulation']['spain_advance_probability']:.3%}")
    print("Top scores:")
    for score in final["top_scores"]:
        print(f"  {score['score']}: {score['probability']:.3%}")


if __name__ == "__main__":
    main()

