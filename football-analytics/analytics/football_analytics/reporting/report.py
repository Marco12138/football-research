"""Rule-based research summary and Markdown report writer."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def build_rule_summary(
    metrics: dict[str, Any],
    interaction_field: dict[str, Any],
) -> list[str]:
    """Create cautious, deterministic findings from available results."""
    findings: list[str] = []
    teams = metrics.get("teams", [])
    if len(teams) >= 2:
        first, second = teams[0], teams[1]
        first_rate = first.get("pass_completion_rate")
        second_rate = second.get("pass_completion_rate")
        if first_rate is not None and second_rate is not None:
            leader = first if first_rate >= second_rate else second
            other = second if leader is first else first
            difference = abs(first_rate - second_rate)
            findings.append(
                f"{leader['team']} recorded the higher pass completion rate "
                f"({leader['pass_completion_rate']:.1%}), {difference:.1%} above "
                f"{other['team']} in the selected interval."
            )
        shot_leader = first if first["shots"] >= second["shots"] else second
        findings.append(
            f"{shot_leader['team']} produced the larger shot count "
            f"({shot_leader['shots']}) in the selected interval."
        )

    if interaction_field.get("available"):
        summary = interaction_field["summary"]
        findings.append(
            "The experimental Interaction Field assigns "
            f"{summary['home_advantage_area_rate']:.1%} of grid cells to a clear "
            "home-team advantage and "
            f"{summary['away_advantage_area_rate']:.1%} to a clear away-team advantage."
        )
        findings.append(
            f"The field aggregates {interaction_field['frame_count_used']} "
            "event-time freeze frames; it should be interpreted as a sampled "
            "spatial tendency rather than continuous team control."
        )
    else:
        findings.append(
            "Interaction Field is unavailable because the selected data has no "
            "matching player-position frames."
        )
    return findings


def write_markdown_report(
    result: dict[str, Any],
    output_path: str | Path,
) -> Path:
    """Write a one-page research summary with figure links and limitations."""
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    match = result["match"]
    segment = result["segment"]
    metrics = result["metrics"]
    provenance = result.get("provenance") or {}
    report_title = (
        "# World Cup 2022 — Historical Proxy Report"
        if provenance.get("historical_proxy")
        else "# Football Interaction Analytics Report"
    )
    lines = [
        report_title,
        "",
        "## Match",
        "",
        f"- Match: {match['home_team']} vs {match['away_team']}",
        f"- Date: {match.get('match_date') or 'Unavailable'}",
        f"- Segment: {segment['label']}",
        f"- Source: {result['data_source']}",
        f"- Provider: {provenance.get('provider', 'Unavailable')}",
        f"- Source URL: {provenance.get('source_url', 'Unavailable')}",
        f"- License / terms: {provenance.get('license_or_terms', 'Unavailable')}",
        f"- Data level: {provenance.get('data_level', 'Unavailable')}",
        f"- Historical proxy: {str(bool(provenance.get('historical_proxy'))).lower()}",
        "",
        "## Core Metrics",
        "",
        f"- Events: {metrics['event_count']}",
        f"- Passes: {metrics['pass_count']}",
        f"- Completed passes: {metrics['completed_pass_count']}",
        f"- Shots: {metrics['shot_count']}",
        f"- Touch proxy events: {metrics['touch_proxy_count']}",
        "",
        "| Team | Passes | Completed | Completion | Shots | Goals |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for team in metrics["teams"]:
        completion = (
            "Unavailable"
            if team["pass_completion_rate"] is None
            else f"{team['pass_completion_rate']:.1%}"
        )
        lines.append(
            f"| {team['team']} | {team['passes']} | {team['completed_passes']} | "
            f"{completion} | {team['shots']} | {team['goals']} |"
        )

    lines.extend(["", "## Main Findings", ""])
    lines.extend(f"- {finding}" for finding in result["summary"])
    lines.extend(["", "## Figures", ""])
    for chart in result["visualizations"]:
        lines.extend(
            [
                f"### {chart['title']}",
                "",
                chart["description"],
                "",
                f"![{chart['title']}](figures/{chart['filename']})",
                "",
            ]
        )

    lines.extend(
        [
            "## Interaction Field Assumptions",
            "",
            "- The field is a scalar Gaussian influence model, not a physical flow simulation.",
            "- Home and away player influences are computed separately and subtracted through a normalized advantage ratio.",
            "- Full-match output averages a deterministic sample of no more than 200 event-time freeze frames.",
            "- Speed and direction parameters only act when those observations exist.",
            "",
            "## Data and Model Limitations",
            "",
        ]
    )
    lines.extend(f"- {item}" for item in result["limitations"])
    lines.extend(
        [
            "",
            "## Next Validation Questions",
            "",
            "- Does the field remain stable across different matches and frame samples?",
            "- Do direction-aware fields reduce false interpretations caused by nearby but inactive defenders?",
            "- Can interaction advantage add explanatory value beyond pass and shot location?",
            "",
            "Data: StatsBomb Open Data",
        ]
    )
    output.write_text("\n".join(lines), encoding="utf-8")
    return output
