"""Deterministic and explainable key-moment research-card scoring."""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd

from ..config import KeyMomentScoreConfig


REASON_LABELS = {
    "goal": "进球事件",
    "shot": "形成射门",
    "shot_xg": "数据源 xG 反映机会质量",
    "turnover_leading_to_shot": "对手失误后15秒内形成射门",
    "progressive_pass": "传球明显向球门推进",
    "final_third_entry": "传球进入进攻三区",
    "possession_ends_in_shot": "该控球链最终形成射门",
    "set_piece": "定位球机会",
    "interaction_field_change": "可观测场面控制力变化明显",
}


def build_key_moment_research_cards(
    events: pd.DataFrame,
    turnover_shots: list[dict[str, Any]],
    progressive_event_ids: set[str],
    final_third_entry_event_ids: set[str],
    interaction_changes: dict[str, float] | None = None,
    config: KeyMomentScoreConfig | None = None,
) -> list[dict[str, Any]]:
    """Score unique event-backed moments and return a stable ranked list."""
    config = config or KeyMomentScoreConfig()
    config.validate()
    interaction_changes = interaction_changes or {}
    turnover_by_shot = {
        str(row.get("shot_event_id")): row
        for row in turnover_shots
        if row.get("shot_event_id")
    }
    shot_possessions = _shot_possession_index(events)
    candidates = _candidate_events(
        events,
        progressive_event_ids,
        final_third_entry_event_ids,
        set(turnover_by_shot),
    )
    cards = [
        _score_event(
            event,
            turnover_by_shot.get(str(event.get("event_id"))),
            progressive_event_ids,
            final_third_entry_event_ids,
            shot_possessions,
            interaction_changes,
            config,
        )
        for _, event in candidates.iterrows()
    ]
    return sorted(
        cards,
        key=lambda item: (
            -item["importance_score"],
            item["elapsed_seconds"],
            item["event_id"],
        ),
    )


def interaction_changes_from_animation(
    animation: dict[str, Any],
) -> dict[str, float]:
    """Measure mean absolute scalar-field change between observed snapshots."""
    if not animation.get("available"):
        return {}
    changes: dict[str, float] = {}
    previous_by_period: dict[int | None, np.ndarray] = {}
    for frame in animation.get("frames", []):
        event_id = str(frame.get("event_id") or "")
        field = np.asarray(frame.get("advantage_field") or [], dtype=float)
        if not event_id or field.size == 0:
            continue
        period = _optional_int(frame.get("period"))
        previous = previous_by_period.get(period)
        if previous is not None and previous.shape == field.shape:
            changes[event_id] = round(float(np.mean(np.abs(field - previous))), 5)
        previous_by_period[period] = field
    return changes


def attach_scores_to_index(
    moments: list[dict[str, Any]],
    research_cards: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Add research-card score fields to the chronological replay index."""
    by_event = {card["event_id"]: card for card in research_cards}
    enriched: list[dict[str, Any]] = []
    score_fields = {
        "importance_score",
        "score_breakdown",
        "reason_codes",
        "reason_labels",
        "context_before_seconds",
        "context_after_seconds",
        "possession_id",
        "summary",
        "data_notes",
        "categories",
        "timestamp",
    }
    for moment in moments:
        card = by_event.get(str(moment.get("event_id") or ""))
        enriched.append(
            {
                **moment,
                **(
                    {
                        key: card[key]
                        for key in score_fields
                        if key in card
                    }
                    if card
                    else {}
                ),
            }
        )
    return enriched


def _candidate_events(
    events: pd.DataFrame,
    progressive_event_ids: set[str],
    final_third_entry_event_ids: set[str],
    turnover_shot_event_ids: set[str],
) -> pd.DataFrame:
    """Select events that have a transparent reason to enter research review."""
    event_ids = events["event_id"].fillna("").astype(str)
    set_piece = (
        events["event_type"].eq("Pass")
        & events["pass_type"].isin(["Corner", "Free Kick"])
    )
    mask = (
        events["event_type"].eq("Shot")
        | events["event_type"].eq("Own Goal For")
        | set_piece
        | event_ids.isin(progressive_event_ids)
        | event_ids.isin(final_third_entry_event_ids)
        | event_ids.isin(turnover_shot_event_ids)
    )
    return events.loc[mask].sort_values("index", kind="stable")


def _score_event(
    event: pd.Series,
    turnover_shot: dict[str, Any] | None,
    progressive_event_ids: set[str],
    final_third_entry_event_ids: set[str],
    shot_possessions: dict[tuple[Any, Any], list[float]],
    interaction_changes: dict[str, float],
    config: KeyMomentScoreConfig,
) -> dict[str, Any]:
    """Score one event using only observed or event-derived evidence."""
    event_id = str(event.get("event_id") or "")
    event_type = _optional_text(event.get("event_type")) or "Unknown"
    shot_outcome = _optional_text(event.get("shot_outcome"))
    pass_type = _optional_text(event.get("pass_type"))
    is_goal = (
        event_type == "Shot" and shot_outcome == "Goal"
    ) or event_type == "Own Goal For"
    is_shot = event_type == "Shot"
    is_progressive = event_id in progressive_event_ids
    is_entry = event_id in final_third_entry_event_ids
    is_set_piece = event_type == "Pass" and pass_type in {
        "Corner",
        "Free Kick",
    }
    score: dict[str, float] = {}
    reasons: list[str] = []
    notes: list[str] = []
    categories: list[str] = []

    if is_goal:
        _add_score(score, reasons, "goal", config.goal)
        categories.append("goal")
    if is_shot:
        _add_score(score, reasons, "shot", config.shot)
        if not is_goal:
            categories.append("shot")
        xg = _optional_float(event.get("shot_xg"))
        if xg is None:
            notes.append("xG 未计分：数据源未提供该射门的 xG。")
        else:
            _add_score(
                score,
                reasons,
                "shot_xg",
                xg * config.shot_xg_multiplier,
            )
    if turnover_shot is not None:
        _add_score(
            score,
            reasons,
            "turnover_leading_to_shot",
            config.turnover_leading_to_shot,
        )
        categories.append("turnover_shot")
    if is_progressive:
        _add_score(
            score,
            reasons,
            "progressive_pass",
            config.progressive_pass,
        )
        categories.append("progressive_pass")
    if is_entry:
        _add_score(
            score,
            reasons,
            "final_third_entry",
            config.final_third_entry,
        )
        categories.append("final_third_entry")
    if (
        not is_shot
        and _possession_has_later_shot(event, shot_possessions)
    ):
        _add_score(
            score,
            reasons,
            "possession_ends_in_shot",
            config.possession_ends_in_shot,
        )
    if is_set_piece:
        _add_score(score, reasons, "set_piece", config.set_piece)
        categories.append("set_piece")

    interaction_change = interaction_changes.get(event_id)
    if interaction_change is None:
        notes.append(
            "场面控制力变化未计分：缺少该事件前后的可比较观测帧。"
        )
    elif interaction_change >= config.interaction_change_threshold:
        points = min(
            config.interaction_change_max_score,
            interaction_change * config.interaction_change_multiplier,
        )
        _add_score(
            score,
            reasons,
            "interaction_field_change",
            points,
        )

    elapsed = _optional_float(event.get("elapsed_seconds")) or 0.0
    minute = _optional_int(event.get("minute")) or 0
    second = _optional_int(event.get("second")) or 0
    primary_category = _primary_category(categories)
    reason_labels = [_reason_label(code, event) for code in reasons]
    return {
        "moment_id": f"research:{event_id}",
        "event_id": event_id,
        "timestamp": _optional_text(event.get("timestamp")),
        "elapsed_seconds": elapsed,
        "clock": f"{minute:02d}:{second:02d}",
        "minute": minute,
        "second": second,
        "event_type": event_type,
        "team": _optional_text(event.get("team")),
        "player": _optional_text(event.get("player")),
        "importance_score": round(sum(score.values()), 2),
        "score_breakdown": score,
        "reason_codes": reasons,
        "reason_labels": reason_labels,
        "categories": list(dict.fromkeys(categories)),
        "category": primary_category,
        "category_label": _category_label(primary_category),
        "detail": _event_detail(event, turnover_shot),
        "context_before_seconds": config.context_before_seconds,
        "context_after_seconds": config.context_after_seconds,
        "possession_id": _optional_identifier(event.get("possession_id")),
        "summary": _summary(reason_labels),
        "data_notes": notes,
    }


def _shot_possession_index(
    events: pd.DataFrame,
) -> dict[tuple[Any, Any], list[float]]:
    """Index shot event positions by team and possession."""
    if "possession_id" not in events:
        return {}
    shots = events.loc[
        events["event_type"].eq("Shot")
        & events["possession_id"].notna()
    ]
    index: dict[tuple[Any, Any], list[float]] = {}
    for _, shot in shots.iterrows():
        key = (shot.get("team"), shot.get("possession_id"))
        position = _optional_float(shot.get("index"))
        if position is not None:
            index.setdefault(key, []).append(position)
    return index


def _possession_has_later_shot(
    event: pd.Series,
    shot_possessions: dict[tuple[Any, Any], list[float]],
) -> bool:
    """Return whether the same team-possession has a later shot."""
    possession = event.get("possession_id")
    event_index = _optional_float(event.get("index"))
    if possession is None or pd.isna(possession) or event_index is None:
        return False
    return any(
        shot_index > event_index
        for shot_index in shot_possessions.get(
            (event.get("team"), possession),
            [],
        )
    )


def _add_score(
    breakdown: dict[str, float],
    reasons: list[str],
    code: str,
    points: float,
) -> None:
    """Add one rounded positive score component and its reason code."""
    rounded = round(float(points), 2)
    if rounded <= 0:
        return
    breakdown[code] = rounded
    reasons.append(code)


def _reason_label(code: str, event: pd.Series) -> str:
    """Return a concise Chinese explanation for one score component."""
    if code == "shot_xg":
        xg = _optional_float(event.get("shot_xg"))
        return (
            f"数据源 xG {xg:.2f}"
            if xg is not None
            else REASON_LABELS[code]
        )
    return REASON_LABELS[code]


def _primary_category(categories: list[str]) -> str:
    """Choose a stable display category without losing secondary categories."""
    for category in (
        "goal",
        "turnover_shot",
        "shot",
        "set_piece",
        "final_third_entry",
        "progressive_pass",
    ):
        if category in categories:
            return category
    return "other"


def _category_label(category: str) -> str:
    """Return a coach-facing category label."""
    return {
        "goal": "进球",
        "turnover_shot": "失误导致射门",
        "shot": "射门",
        "set_piece": "定位球",
        "final_third_entry": "进入进攻三区",
        "progressive_pass": "渐进传球",
        "other": "关键事件",
    }[category]


def _event_detail(
    event: pd.Series,
    turnover_shot: dict[str, Any] | None,
) -> str:
    """Return an event-backed detail without inventing unavailable context."""
    if turnover_shot is not None:
        player = turnover_shot.get("turnover_player") or "未知球员"
        seconds = turnover_shot.get("seconds_to_shot")
        return f"{player}失误后{seconds:.1f}秒被对手射门"
    if event.get("event_type") == "Shot":
        return _optional_text(event.get("shot_outcome")) or "结果未知"
    if event.get("event_type") == "Own Goal For":
        return "对手乌龙球（数据源 Own Goal For）"
    if event.get("pass_type") == "Corner":
        return "角球"
    if event.get("pass_type") == "Free Kick":
        return "任意球"
    return "事件数据支持的推进动作"


def _summary(reason_labels: list[str]) -> str:
    """Build a short deterministic review recommendation."""
    selected = reason_labels[:4]
    return (
        f"建议优先回看：{'、'.join(selected)}。"
        if selected
        else "当前事件缺少足够证据形成推荐回看理由。"
    )


def _optional_float(value: Any) -> float | None:
    """Convert a finite provider value to float."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _optional_int(value: Any) -> int | None:
    """Convert a finite provider value to int."""
    number = _optional_float(value)
    return int(number) if number is not None else None


def _optional_text(value: Any) -> str | None:
    """Convert a non-missing provider value to text."""
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    text = str(value).strip()
    return text or None


def _optional_identifier(value: Any) -> int | str | None:
    """Return a JSON-safe possession identifier."""
    number = _optional_float(value)
    if number is not None and number.is_integer():
        return int(number)
    return _optional_text(value)
