"""Persistent, provenance-aware priors for player movement calibration."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any, Iterable

import numpy as np


SCHEMA_VERSION = 2
POSITION_GROUPS = (
    "goalkeeper",
    "center_back",
    "fullback",
    "midfielder",
    "winger",
    "forward",
)


def calibration_samples(
    analysis_id: str,
    revision: int,
    calibrations: dict[str, Any],
) -> list[dict[str, Any]]:
    """Serialize stable-ID, position-group tracking calibrations."""
    rows: list[dict[str, Any]] = []
    for player_id, calibration in sorted(calibrations.items()):
        group = getattr(calibration, "position_group", None)
        if group not in POSITION_GROUPS:
            continue
        rows.append(
            {
                "analysis_id": analysis_id,
                "revision": int(revision),
                "player_id": str(player_id),
                "position_name": getattr(calibration, "position_name", None),
                "position_group": group,
                "effective_speed": float(calibration.effective_speed),
                "reaction_time": float(calibration.reaction_time),
                "speed_sample_count": int(calibration.speed_sample_count),
                "reaction_sample_count": int(calibration.reaction_sample_count),
                "detected_sample_count": int(calibration.detected_sample_count),
                "extrapolated_sample_count": int(
                    calibration.extrapolated_sample_count
                ),
                "downgraded_reason": calibration.downgraded_reason,
                "calibration_source": str(calibration.source),
            }
        )
    return rows


def aggregate_calibration_samples(
    samples: Iterable[dict[str, Any]],
) -> dict[str, Any]:
    """Aggregate per-player revision samples by broad position group."""
    rows = list(samples)
    groups: dict[str, Any] = {}
    for group in POSITION_GROUPS:
        selected = [row for row in rows if row.get("position_group") == group]
        if not selected:
            continue
        speed_values = [
            float(row["effective_speed"])
            for row in selected
            if _positive_number(row.get("effective_speed"))
            and int(row.get("speed_sample_count") or 0) > 0
        ]
        reaction_values = [
            float(row["reaction_time"])
            for row in selected
            if _non_negative_number(row.get("reaction_time"))
            and int(row.get("reaction_sample_count") or 0) > 0
        ]
        groups[group] = {
            "sample_count": len(selected),
            "detected_only": True,
            "effective_speed": {
                **_distribution(speed_values),
                "detected_only": True,
            },
            "reaction_time": {
                **_distribution(reaction_values),
                "detected_only": True,
            },
        }
    return groups


def build_library(
    source_revisions: Iterable[dict[str, Any]],
    *,
    limitations: Iterable[str] = (),
) -> dict[str, Any]:
    """Build a complete library payload from revision-level samples."""
    sources = sorted(
        [dict(item) for item in source_revisions],
        key=lambda item: (str(item["analysis_id"]), int(item["revision"])),
    )
    samples = [
        dict(sample)
        for source in sources
        for sample in source.get("samples", [])
    ]
    source_ids = sorted({str(item["analysis_id"]) for item in sources})
    rebuilt_at = datetime.now(timezone.utc).isoformat()
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": rebuilt_at,
        "rebuilt_at": rebuilt_at,
        "detected_only": True,
        "source_analysis_ids": source_ids,
        "source_revision_count": len(sources),
        "source_revisions": sources,
        "samples": samples,
        "groups": aggregate_calibration_samples(samples),
        "limitations": list(
            dict.fromkeys(
                [
                    "Speed and reaction-time distributions use detected provider positions only; provider-extrapolated observations are excluded.",
                ]
                + [str(item) for item in limitations]
            )
        ),
    }


def update_library(
    path: Path,
    source_revision: dict[str, Any],
) -> dict[str, Any]:
    """Append one unseen revision and atomically refresh distributions."""
    current, warnings = load_library(path)
    sources = list(current.get("source_revisions", [])) if current else []
    key = _source_key(source_revision)
    if key not in {_source_key(item) for item in sources}:
        sources.append(dict(source_revision))
    limitations = list(current.get("limitations", [])) if current else []
    limitations.extend(warnings)
    payload = build_library(sources, limitations=limitations)
    write_library(path, payload)
    return payload


def load_library(path: Path) -> tuple[dict[str, Any] | None, list[str]]:
    """Load a valid library, returning an explicit graceful-degradation note."""
    if not path.exists():
        return None, [
            "Calibration library is unavailable; unblended match or position parameters are used."
        ]
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None, [
            "Calibration library is invalid; unblended match or position parameters are used."
        ]
    if (
        isinstance(payload, dict)
        and payload.get("schema_version") == 1
        and isinstance(payload.get("groups"), dict)
        and isinstance(payload.get("source_revisions"), list)
    ):
        return payload, [
            "Legacy calibration library may include provider-extrapolated positions; rebuild is required for detected-only provenance."
        ]
    if (
        not isinstance(payload, dict)
        or payload.get("schema_version") != SCHEMA_VERSION
        or payload.get("detected_only") is not True
        or not isinstance(payload.get("groups"), dict)
        or not isinstance(payload.get("source_revisions"), list)
    ):
        return None, [
            "Calibration library schema is unsupported; unblended match or position parameters are used."
        ]
    return payload, []


def write_library(path: Path, payload: dict[str, Any]) -> None:
    """Write the library atomically without exposing raw tracking data."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    temporary.replace(path)


def blend_calibration_values(
    *,
    effective_speed: float,
    reaction_time: float,
    speed_sample_count: int,
    reaction_sample_count: int,
    position_group: str | None,
    prior_strength: float,
    library: dict[str, Any] | None,
) -> dict[str, Any]:
    """Blend match estimates with one library group using equivalent samples."""
    group = (library or {}).get("groups", {}).get(position_group or "")
    speed_prior = _median(group, "effective_speed")
    reaction_prior = _median(group, "reaction_time")
    speed_n = max(int(speed_sample_count), 0)
    reaction_n = max(int(reaction_sample_count), 0)
    k = max(float(prior_strength), 0.0)
    blended_speed = _weighted_value(
        float(effective_speed), speed_n, speed_prior, k
    )
    blended_reaction = _weighted_value(
        float(reaction_time), reaction_n, reaction_prior, k
    )
    used = bool(
        k > 0
        and group
        and (speed_prior is not None or reaction_prior is not None)
    )
    return {
        "effective_speed": blended_speed,
        "reaction_time": blended_reaction,
        "blend": {
            "match_samples": {
                "effective_speed": speed_n,
                "reaction_time": reaction_n,
            },
            "prior_samples": k if used else 0.0,
            "library_position_group": position_group if used else None,
            "library_used": used,
            "library_medians": {
                "effective_speed": speed_prior,
                "reaction_time": reaction_prior,
            },
        },
    }


def _distribution(values: list[float]) -> dict[str, Any]:
    """Return robust quartiles without inventing values for empty samples."""
    if not values:
        return {
            "median": None,
            "p25": None,
            "p75": None,
            "sample_count": 0,
        }
    array = np.asarray(values, dtype=float)
    return {
        "median": round(float(np.median(array)), 6),
        "p25": round(float(np.percentile(array, 25)), 6),
        "p75": round(float(np.percentile(array, 75)), 6),
        "sample_count": int(len(array)),
    }


def _weighted_value(
    match_value: float,
    match_samples: int,
    prior_value: float | None,
    prior_samples: float,
) -> float:
    """Apply the documented equivalent-sample weighted average."""
    if prior_value is None or prior_samples <= 0:
        return match_value
    denominator = float(match_samples) + float(prior_samples)
    if denominator <= 0:
        return match_value
    return (
        float(match_samples) * match_value
        + float(prior_samples) * float(prior_value)
    ) / denominator


def _median(group: Any, metric: str) -> float | None:
    """Read one nullable group median from a validated-or-test payload."""
    try:
        value = group[metric]["median"]
        return float(value) if value is not None else None
    except (KeyError, TypeError, ValueError):
        return None


def _source_key(source: dict[str, Any]) -> str:
    """Return the immutable revision identity used for incremental updates."""
    return f"{source.get('analysis_id')}:{int(source.get('revision') or 0)}"


def _positive_number(value: Any) -> bool:
    """Return whether a value is a finite positive number."""
    try:
        return bool(np.isfinite(float(value)) and float(value) > 0)
    except (TypeError, ValueError):
        return False


def _non_negative_number(value: Any) -> bool:
    """Return whether a value is finite and non-negative."""
    try:
        return bool(np.isfinite(float(value)) and float(value) >= 0)
    except (TypeError, ValueError):
        return False
