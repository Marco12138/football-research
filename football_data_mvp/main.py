"""Run the single-match football data MVP."""

from __future__ import annotations

from src.config import DATA_PROCESSED_DIR, DATA_RAW_DIR, FIGURE_DIR, TABLE_DIR, DEFAULT_CONFIG
from src.data_loader import (
    download_default_statsbomb_360,
    download_default_statsbomb_events,
    get_event_freeze_frame,
    load_event_data,
    load_statsbomb_raw_events,
    load_three_sixty,
    summarize_selected_pass_360,
    validate_three_sixty_event_links,
)
from src.metrics import save_basic_metric_tables
from src.pressure_metrics import (
    build_completed_pass_pressure_dataset,
    build_pass_pressure_comparison,
    summarize_pressure_validation,
)
from src.preprocess import extract_passes, extract_shots, filter_match, preprocess_events, standardize_coordinates, summarize_events, summarize_match
from src.threshold_sensitivity import (
    build_threshold_stability_analysis,
    summarize_best_thresholds,
)
from src.visualizations import (
    plot_360_pass_frame,
    plot_heatmap,
    plot_pass_map,
    plot_pass_pressure_comparison,
    plot_pressure_validation_dashboard,
    plot_pressure_threshold_sensitivity,
    plot_pass_success_map,
)


def main() -> None:
    """Read data, preprocess a single match, save tables, and generate figures."""
    DATA_RAW_DIR.mkdir(parents=True, exist_ok=True)
    DATA_PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    FIGURE_DIR.mkdir(parents=True, exist_ok=True)
    TABLE_DIR.mkdir(parents=True, exist_ok=True)

    events_path = download_default_statsbomb_events(DATA_RAW_DIR / f"statsbomb_events_{DEFAULT_CONFIG.match_id}.json")
    three_sixty_path = download_default_statsbomb_360(
        DATA_RAW_DIR / f"statsbomb_three_sixty_{DEFAULT_CONFIG.match_id}.json"
    )
    raw_events = load_statsbomb_raw_events(events_path)
    three_sixty = load_three_sixty(three_sixty_path)
    link_summary = validate_three_sixty_event_links(raw_events, three_sixty)
    selected_event, selected_frame = get_event_freeze_frame(
        raw_events,
        three_sixty,
        DEFAULT_CONFIG.selected_pass_event_id,
    )
    comparison_cases = [
        get_event_freeze_frame(raw_events, three_sixty, event_id)
        for event_id in DEFAULT_CONFIG.comparison_pass_event_ids
    ]
    pressure_comparison = build_pass_pressure_comparison(
        raw_events,
        three_sixty,
        DEFAULT_CONFIG.comparison_pass_event_ids,
    )
    all_pass_pressure = build_completed_pass_pressure_dataset(
        raw_events,
        three_sixty,
    )
    pressure_validation = summarize_pressure_validation(all_pass_pressure)
    threshold_stability = build_threshold_stability_analysis(all_pass_pressure)
    threshold_recommendations = summarize_best_thresholds(threshold_stability)
    selected_pressure = pressure_comparison.loc[
        pressure_comparison["event_id"].eq(DEFAULT_CONFIG.selected_pass_event_id)
    ].iloc[0].to_dict()
    events = load_event_data(events_path, provider="statsbomb")
    clean_events = preprocess_events(events, match_id=DEFAULT_CONFIG.match_id)
    clean_events_path = DATA_PROCESSED_DIR / "clean_events.csv"
    clean_events.to_csv(clean_events_path, index=False)

    events = standardize_coordinates(events)
    match_events = filter_match(events, DEFAULT_CONFIG.match_id)
    passes = extract_passes(match_events)
    shots = extract_shots(match_events)

    match_summary = summarize_match(match_events)
    event_summary = summarize_events(match_events)
    match_summary_path = TABLE_DIR / "match_summary.csv"
    event_summary_path = TABLE_DIR / "event_summary_by_player.csv"
    match_summary.to_csv(match_summary_path, index=False)
    event_summary.to_csv(event_summary_path, index=False)
    metric_paths = save_basic_metric_tables(clean_events, TABLE_DIR)

    pass_map_path = plot_pass_map(passes, FIGURE_DIR / "pass_map.png", team=DEFAULT_CONFIG.team_for_plots)
    heatmap_path = plot_heatmap(passes, FIGURE_DIR / "heatmap.png", team=DEFAULT_CONFIG.team_for_plots)
    pass_success_map_path = plot_pass_success_map(clean_events, FIGURE_DIR / "pass_success_map.png", team=DEFAULT_CONFIG.team_for_plots)
    player_positions_path = plot_360_pass_frame(
        selected_event,
        selected_frame,
        FIGURE_DIR / f"player_positions_360_{DEFAULT_CONFIG.match_id}.png",
        pressure_metrics=selected_pressure,
    )
    selected_pass_path = TABLE_DIR / "selected_pass_360.csv"
    summarize_selected_pass_360(
        selected_event,
        selected_frame,
        pressure_metrics=selected_pressure,
    ).to_csv(selected_pass_path, index=False)
    pressure_comparison_path = TABLE_DIR / "pass_pressure_comparison.csv"
    pressure_comparison.to_csv(pressure_comparison_path, index=False)
    pressure_comparison_figure_path = plot_pass_pressure_comparison(
        comparison_cases,
        pressure_comparison,
        FIGURE_DIR / f"pass_pressure_comparison_{DEFAULT_CONFIG.match_id}.png",
    )
    all_pass_pressure_path = TABLE_DIR / "all_completed_pass_pressure_360.csv"
    all_pass_pressure.to_csv(all_pass_pressure_path, index=False)
    pressure_validation_path = TABLE_DIR / "pressure_validation_summary.csv"
    pressure_validation.to_csv(pressure_validation_path, index=False)
    pressure_validation_figure_path = plot_pressure_validation_dashboard(
        all_pass_pressure,
        pressure_validation,
        FIGURE_DIR / f"pass_pressure_validation_{DEFAULT_CONFIG.match_id}.png",
    )
    threshold_stability_path = TABLE_DIR / "pressure_threshold_sensitivity.csv"
    threshold_stability.to_csv(threshold_stability_path, index=False)
    threshold_recommendations_path = (
        TABLE_DIR / "pressure_threshold_recommendations.csv"
    )
    threshold_recommendations.to_csv(threshold_recommendations_path, index=False)
    threshold_figure_path = plot_pressure_threshold_sensitivity(
        threshold_stability,
        threshold_recommendations,
        FIGURE_DIR / f"pass_pressure_threshold_sensitivity_{DEFAULT_CONFIG.match_id}.png",
    )

    print("Football data MVP complete")
    print(f"Data file: {events_path}")
    print(f"Clean events: {clean_events_path}")
    print(f"Match events: {len(match_events)}")
    print(f"Clean core events: {len(clean_events)}")
    print(f"Passes: {len(passes)}")
    print(f"Shots: {len(shots)}")
    print(f"Match summary: {match_summary_path}")
    print(f"Event summary: {event_summary_path}")
    print(f"Team pass success: {metric_paths['team_pass_success']}")
    print(f"Player pass success: {metric_paths['player_pass_success']}")
    print(f"Player touch summary: {metric_paths['player_touch_summary']}")
    print(f"Pass map: {pass_map_path}")
    print(f"Heatmap: {heatmap_path}")
    print(f"Pass success map: {pass_success_map_path}")
    print(
        "StatsBomb 360 links: "
        f"{link_summary['matched_count']}/{link_summary['three_sixty_count']} matched"
    )
    print(f"Selected 360 pass: {selected_pass_path}")
    print(f"360 player positions: {player_positions_path}")
    print(f"Pass pressure comparison: {pressure_comparison_path}")
    print(f"Pass pressure figure: {pressure_comparison_figure_path}")
    print(f"All completed-pass pressure data: {all_pass_pressure_path}")
    print(f"Pressure validation summary: {pressure_validation_path}")
    print(f"Pressure validation figure: {pressure_validation_figure_path}")
    print(f"Pressure threshold sensitivity: {threshold_stability_path}")
    print(f"Pressure threshold recommendations: {threshold_recommendations_path}")
    print(f"Pressure threshold figure: {threshold_figure_path}")


if __name__ == "__main__":
    main()
