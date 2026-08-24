"""End-to-end orchestration for one analysis revision."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .config import InteractionFieldConfig, SegmentFilter
from .event_value import analyze_event_value
from .filters import filter_events, segment_label
from .ingestion.statsbomb import load_statsbomb_bundle
from .interaction_field import (
    compute_interaction_animation,
    compute_interaction_field,
)
from .metrics import (
    calculate_basic_metrics,
    interaction_changes_from_animation,
)
from .reporting import build_rule_summary, write_markdown_report
from .visualization import create_visualizations


def run_analysis(
    events_path: str | Path,
    output_dir: str | Path,
    matches_path: str | Path | None = None,
    lineups_path: str | Path | None = None,
    three_sixty_path: str | Path | None = None,
    match_id: int | None = None,
    segment: SegmentFilter | None = None,
    field_config: InteractionFieldConfig | None = None,
    provenance: dict[str, Any] | None = None,
    event_value_model_path: str | Path | None = None,
) -> dict[str, Any]:
    """Run ingestion, filtering, metrics, Interaction Field, charts, and report."""
    segment = segment or SegmentFilter()
    field_config = field_config or InteractionFieldConfig()
    segment.validate()
    field_config.validate()
    output = Path(output_dir)
    figures_dir = output / "figures"
    output.mkdir(parents=True, exist_ok=True)

    bundle = load_statsbomb_bundle(
        events_path=events_path,
        matches_path=matches_path,
        lineups_path=lineups_path,
        three_sixty_path=three_sixty_path,
        match_id=match_id,
        provenance=provenance,
    )
    selected_events = filter_events(bundle.events, segment)
    if selected_events.empty:
        raise ValueError("No events remain after applying the requested segment filter.")

    interaction_preview = compute_interaction_animation(
        selected_events,
        bundle.three_sixty,
        bundle.match,
        field_config,
    )
    interaction_changes = interaction_changes_from_animation(
        interaction_preview
    )
    metrics = calculate_basic_metrics(
        selected_events,
        bundle.match,
        interaction_changes=interaction_changes,
    )
    event_value: dict[str, Any] = {
        "available": False,
        "reason": "No validated event-value artifact is configured.",
        "limitations": [
            "Event xT is unavailable without a versioned model artifact."
        ],
    }
    action_values = None
    if event_value_model_path is not None and Path(event_value_model_path).exists():
        event_value, action_values = analyze_event_value(
            selected_events,
            event_value_model_path,
            match_id=bundle.match.match_id,
        )
        if action_values is not None and not action_values.empty:
            action_values.to_csv(
                output / "action_values.csv", index=False, lineterminator="\n"
            )
    interaction_field = compute_interaction_field(
        selected_events,
        bundle.three_sixty,
        bundle.match,
        field_config,
    )
    label = segment_label(segment)
    visualizations = create_visualizations(
        selected_events,
        metrics,
        interaction_field,
        bundle.match,
        label,
        figures_dir,
    )
    for chart in visualizations:
        chart["relative_path"] = f"figures/{chart['filename']}"

    limitations = list(dict.fromkeys(
        bundle.quality_issues
        + interaction_field.get("limitations", [])
        + event_value.get("limitations", [])
        + [
            "Touch counts are event-based proxies rather than optical tracking touches.",
            "This revision describes one selected interval and does not establish long-term player ability.",
            "The rule-based summary does not use a generative AI model.",
        ]
    ))
    result: dict[str, Any] = {
        "match": bundle.match.to_dict(),
        "segment": {**segment.to_dict(), "label": label},
        "data_source": bundle.source_label,
        "provenance": bundle.provenance,
        "data_quality": {
            "event_rows": int(len(bundle.events)),
            "selected_event_rows": int(len(selected_events)),
            "located_event_rows": int(
                selected_events["location_x"].notna().sum()
            ),
            "linked_360_rows": int(
                selected_events["event_id"].isin(bundle.three_sixty).sum()
            ),
            "issues": bundle.quality_issues,
        },
        "capabilities": {
            **bundle.capabilities,
            "event_value": bool(event_value.get("available")),
        },
        "players": _player_list(bundle),
        "metrics": metrics,
        "visualizations": visualizations,
        "interaction_field": interaction_field,
        "event_value": event_value,
        "summary": [],
        "limitations": limitations,
    }
    result["summary"] = build_rule_summary(metrics, interaction_field)
    report_path = write_markdown_report(result, output / "report.md")
    result["report_path"] = report_path.name
    (output / "result.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return result


def _player_list(bundle) -> list[dict[str, Any]]:
    """Return lineup players or a clearly labeled event-derived fallback."""
    if bundle.lineups:
        players: list[dict[str, Any]] = []
        for team in bundle.lineups:
            team_name = team.get("team_name") or "Unknown"
            for row in team.get("lineup", []):
                players.append(
                    {
                        "team": team_name,
                        "player_id": row.get("player_id"),
                        "player_name": row.get("player_name"),
                        "source": "lineups",
                    }
                )
        return players
    fallback = (
        bundle.events[["team", "player_id", "player"]]
        .dropna(subset=["player"])
        .drop_duplicates()
    )
    return [
        {
            "team": row["team"],
            "player_id": row["player_id"],
            "player_name": row["player"],
            "source": "event_actor_fallback",
        }
        for _, row in fallback.iterrows()
    ]
