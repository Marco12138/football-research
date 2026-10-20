"""Conservative source-admission checks, independent of style outcomes."""
from __future__ import annotations

from collections import Counter
from datetime import datetime
from typing import Any

RUN = "20261020-recent-source-readiness-v1"
SEASONS = ("2022/23", "2023/24", "2024/25", "2025/26")
BASELINE = "2023/24"


def schedule_coverage(pairs: list[tuple[str, str]], ids: list[str]) -> dict[str, Any]:
    """Check all 306 directed fixtures, not just the total row count."""
    counts = Counter(team for pair in pairs for team in pair)
    unique = Counter(pairs)
    complete = (len(pairs) == len(ids) == len(set(ids)) == 306
                and len(counts) == 18 and set(counts.values()) == {34}
                and len(unique) == 306 and all(a != b for a, b in pairs))
    return {"matches": len(pairs), "teams": len(counts),
            "matches_per_team": sorted(set(counts.values())), "complete_schedule": complete}


def rating_available_before(kickoff: str, published_at: str | None,
                            latest_input_at: str | None) -> dict[str, Any]:
    """Require aware timestamps and strict pre-kickoff availability and inputs."""
    try:
        times = [datetime.fromisoformat(s.replace("Z", "+00:00"))
                 for s in (kickoff, published_at, latest_input_at) if s is not None]
        if len(times) != 3 or any(t.utcoffset() is None for t in times):
            return {"eligible": False, "reason": "time_unknown_or_timezone_missing"}
        start, available, cutoff = times
        if cutoff > available:
            return {"eligible": False, "reason": "input_after_publication"}
        if available >= start or cutoff >= start:
            return {"eligible": False, "reason": "not_strictly_prematch"}
        return {"eligible": True, "reason": "strictly_prematch"}
    except (TypeError, ValueError):
        return {"eligible": False, "reason": "invalid_timestamp"}


def admission(candidate: dict[str, Any]) -> dict[str, Any]:
    """Unknown or failed evidence never silently becomes permission or coverage."""
    kind = candidate.get("kind")
    required = ["coverage_verified", "reuse_verified", "time_verified"]
    reasons = []
    if kind == "events":
        required += ["definitions_matched", "event_files_verified"]
        if candidate.get("season") not in SEASONS:
            reasons.append("outside_recent_completed_seasons")
        if candidate.get("season") == BASELINE:
            reasons.append("existing_baseline_not_second_season")
    elif kind == "rating":
        required += ["historical_feed_verified", "covers_baseline_and_candidate"]
    else:
        reasons.append("not_events_or_external_rating")
    reasons.extend(key for key in required if candidate.get(key) is not True)
    return {"admitted": not reasons, "missing_or_failed": reasons}
