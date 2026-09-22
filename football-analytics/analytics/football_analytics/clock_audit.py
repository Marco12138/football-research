"""Read-only time semantics and denominator diagnostics; no model fitting or repair."""

from __future__ import annotations

from collections import Counter
from bisect import bisect_left, bisect_right
import hashlib
import json
from typing import Any, Iterable, Mapping

import numpy as np

TIME_TOLERANCE = .10000001
NUMERIC_TOLERANCE = 1e-6
HORIZONS = (.2, .4, 1., 2., 3.)
MATCH_IDS = ("1886347", "1899585", "1925299", "1953632", "1996435", "2006229", "2011166", "2013725", "2015213", "2017461")


def integer(value: Any) -> int | None:
    """Accept finite integral identifiers without truncating fractional values."""
    try:
        number = float(value)
        return int(number) if np.isfinite(number) and number.is_integer() else None
    except (ValueError, TypeError, OverflowError):
        return None


def seconds(value: Any) -> float | None:
    """Parse native clock strings without inferring offsets or period resets."""
    if not isinstance(value, str):
        return None
    try:
        parts = [float(p) for p in value.split(":")]
        if len(parts) not in (2, 3) or not np.isfinite(parts).all() or any(p < 0 for p in parts):
            return None
        if parts[-1] >= 60 or (len(parts) == 3 and parts[-2] >= 60):
            return None
        return float(sum(v*60**i for i, v in enumerate(reversed(parts))))
    except ValueError:
        return None


def frame_lookup(frames: Iterable[Mapping[str, Any]]) -> dict[tuple[int, int], list[dict]]:
    """Keep duplicate keys observable instead of silently taking the last record."""
    lookup: dict[tuple[int, int], list[dict]] = {}
    for row in frames:
        period, frame = integer(row.get("period")), integer(row.get("frame"))
        if period is not None and frame is not None:
            lookup.setdefault((period, frame), []).append(dict(row))
    return lookup


def resolve_frame(lookup: Mapping, period: Any, frame: Any) -> tuple[dict | None, str]:
    """Resolve one unique same-period frame, retaining missing/ambiguous failures."""
    p, f = integer(period), integer(frame)
    if p is None or f is None:
        return None, "invalid_key"
    matches = lookup.get((p, f), [])
    if len(matches) != 1:
        return None, "duplicate_frame" if matches else "missing_same_period_frame"
    return matches[0], "ok"


def event_clock_check(event: Mapping, lookup: Mapping) -> dict:
    """Compare engagement and physical onset clocks separately, never choosing a repair."""
    output = {"event_id": str(event.get("event_id")), "period": integer(event.get("period")),
              "event_subtype": str(event.get("event_subtype") or "unknown"),
              "event_time_start": str(event.get("time_start")), "event_time_end": str(event.get("time_end"))}
    for key, frame_key, time_key in (("engagement", "frame_start", "time_start"),
                                     ("physical", "frame_physical_start", "time_start"),
                                     ("end", "frame_end", "time_end")):
        row, reason = resolve_frame(lookup, event.get("period"), event.get(frame_key))
        clock = seconds(event.get(time_key)); native = None if row is None else row.get("seconds")
        delta = float(native-clock) if native is not None and clock is not None else None
        output.update({frame_key: integer(event.get(frame_key)), f"{key}_time": native,
                       f"{key}_delta_seconds": delta, f"{key}_matches": abs(delta) <= TIME_TOLERANCE if delta is not None else None,
                       f"{key}_status": reason if reason != "ok" else ("ok" if delta is not None else "invalid_time")})
    if output["engagement_matches"] is True:
        category = "engagement_start_matches"
    elif output["engagement_matches"] is None:
        category = "unavailable"
    elif output["physical_matches"] is True:
        category = "physical_start_only"
    else:
        category = "neither_start_matches"
    return output | {"classification": category, "automatic_correction": False}


def phase_checks(phases: list[dict], frames: list[dict]) -> list[dict]:
    """Audit native phase boundaries and inclusive overlaps without changing assignments."""
    lookup = frame_lookup(frames)
    owners: dict[tuple[int, int], list[tuple[int | None, int, int]]] = {}
    native_by_period: dict[int, list[int]] = {}
    for period, frame in lookup:
        native_by_period.setdefault(period, []).append(frame)
    for values in native_by_period.values():
        values.sort()
    output = []
    for ordinal, phase in enumerate(phases):
        p = integer(phase.get("period")); start = integer(phase.get("frame_start")); end = integer(phase.get("frame_end"))
        team = integer(phase.get("team_in_possession_id")); issues = []
        a, sa = resolve_frame(lookup, p, start); b, sb = resolve_frame(lookup, p, end)
        if sa != "ok": issues.append("start_"+sa)
        if sb != "ok": issues.append("end_"+sb)
        if team is None: issues.append("missing_team")
        if start is not None and end is not None and end < start: issues.append("reversed_interval")
        conflicts = overlaps = boundary = 0
        if p is not None and start is not None and end is not None and end >= start:
            values = native_by_period.get(p, [])
            for f in values[bisect_left(values, start):bisect_right(values, end)]:
                for previous_team, previous_start, previous_end in owners.get((p, f), []):
                    overlaps += 1
                    if team != previous_team:
                        if f == start == previous_end or f == end == previous_start: boundary += 1
                        else: conflicts += 1
                owners.setdefault((p, f), []).append((team, start, end))
        if conflicts: issues.append("conflicting_team_interval")
        deltas = {}
        for side, row in (("start", a), ("end", b)):
            t = seconds(phase.get("time_"+side)); native = row.get("seconds") if row else None
            deltas[side+"_delta_seconds"] = native-t if native is not None and t is not None else None
        output.append({"phase_index": str(phase.get("index", ordinal)), "period": p, "frame_start": start,
                       "frame_end": end, "team_id": team, "status": "issues" if issues else "ok",
                       "issues": ";".join(issues), "overlap_rows": overlaps, "conflicting_interior_rows": conflicts,
                       "shared_team_change_boundary_rows": boundary,
                       "legacy_missing_end_collapse": sa == "ok" and (sb != "ok" or (end is not None and start is not None and end < start)),
                       **deltas})
    return output


def timestamp_quality(frames: list[dict], label: str) -> list[dict]:
    """Describe actual spacing and index-offset horizons with explicit denominators."""
    output = []
    for period in (1, 2):
        group = [r for r in frames if integer(r.get("period")) == period]
        t = np.array([r["seconds"] if r.get("seconds") is not None else np.nan for r in group])
        f = [integer(r.get("frame")) for r in group]
        dt = np.diff(t); finite = dt[np.isfinite(dt)]
        for h in HORIZONS:
            step = int(round(h*10))
            spans = t[step:]-t[:-step] if len(t) > step else np.array([])
            valid = spans[np.isfinite(spans)]
            output.append({"sequence": label, "period": period, "frames": len(group),
                           "invalid_timestamps": int(np.sum(~np.isfinite(t))),
                           "duplicate_frame_keys": sum(c-1 for c in Counter(f).values() if c > 1),
                           "nonincreasing_time_steps": int(np.sum(finite <= 0)),
                           "nonnative_time_steps": int(np.sum(np.abs(finite-.1) > NUMERIC_TOLERANCE)),
                           "maximum_step_seconds": float(np.max(finite)) if len(finite) else None,
                           "horizon_seconds": h, "comparable_index_pairs": len(valid),
                           "incorrect_duration_pairs": int(np.sum(np.abs(valid-h) > NUMERIC_TOLERANCE)),
                           "maximum_horizon_error_seconds": float(np.max(np.abs(valid-h))) if len(valid) else None,
                           "status": "ok" if len(valid) else "insufficient"})
    return output


def state_checks(game: Any, possession: Any, goals: Mapping) -> list[dict]:
    """Compare the existing turnover row window with elapsed time, preserving its inputs."""
    from .defensive_forces_phase2 import _last_possession_changes, classify_defensive_state
    change = _last_possession_changes(possession.team)
    result: dict[tuple, Counter] = {}
    previous_known: str | None = None; previous_period: int | None = None; unknown_since = False
    for i, team in enumerate(possession.team):
        period = int(game.period[i]); same_period = period == previous_period
        if not same_period: previous_known = None; unknown_since = False
        current_after_unknown = bool(team in ("Home", "Away") and unknown_since and previous_known is not None)
        if team in ("Home", "Away"):
            previous_known = team; unknown_since = False
        else:
            unknown_since = True
        previous_period = period
        if team not in ("Home", "Away") or not np.isfinite(game.ball[i]).all(): continue
        defending = "Away" if team == "Home" else "Home"; goal = goals.get((defending, period))
        if goal is None: continue
        old = classify_defensive_state(game.ball[i], goal, i, change[i], int(round(3*game.fps)))
        counter = result.setdefault((period, old, str(possession.source[i])), Counter())
        counter["frames"] += 1; counter["known_after_unknown"] += current_after_unknown
        outside = bool(game.ball[i, 0] < 0 or game.ball[i, 0] > 105 or game.ball[i, 1] < 0 or game.ball[i, 1] > 68)
        counter["outside_pitch_ball_frames"] += outside
        counter["outside_pitch_distance_fallback"] += outside and possession.source[i] == "distance_fallback"
        last = change[i]
        if last is None: continue
        if game.period[last] != period:
            counter["turnover_from_previous_period"] += 1
            counter["active_transition_from_previous_period"] += old == "defensive_transition"
            continue
        elapsed = game.timestamp[i]-game.timestamp[last]
        if not np.isfinite(elapsed) or elapsed < 0:
            counter["invalid_elapsed"] += 1
            continue
        counter["same_period_turnover_comparable"] += 1
        by_time = elapsed <= 3+NUMERIC_TOLERANCE
        counter["row_elapsed_disagreement"] += bool((old == "defensive_transition") != by_time)
    names = ("frames", "known_after_unknown", "turnover_from_previous_period", "active_transition_from_previous_period",
             "invalid_elapsed", "same_period_turnover_comparable", "row_elapsed_disagreement",
             "outside_pitch_ball_frames", "outside_pitch_distance_fallback")
    return [{"period": p, "state": s, "possession_source": src, **{k: int(count[k]) for k in names}}
            for (p, s, src), count in sorted(result.items())]


def digest_arrays(values: Mapping[str, Any]) -> str:
    """Hash numerical arrays and categorical metadata without float rounding."""
    h = hashlib.sha256()
    for name, value in sorted(values.items()):
        h.update(name.encode())
        if isinstance(value, np.ndarray) and value.dtype.kind != "O":
            h.update(str(value.shape).encode()); h.update(str(value.dtype).encode()); h.update(value.tobytes())
        else:
            obj = value.tolist() if isinstance(value, np.ndarray) else value
            h.update(json.dumps(obj, sort_keys=True, ensure_ascii=False, default=str).encode())
    return h.hexdigest()


def offball_denominators(rows: list[dict]) -> list[dict]:
    """Decompose same-pair persistence, without interpreting eligibility loss as an error."""
    output = []
    for mid in sorted({r["match_id"] for r in rows}):
        group = [r for r in rows if r["match_id"] == mid]
        n, v, s = (sum(int(r[k]) for r in group) for k in ("frames", "valid_frames", "same_frames"))
        if not 0 <= s <= v <= n: raise ValueError("Invalid persistence denominators")
        output.append({"source": "Metrica", "match_id": mid, "case_count": len(group), "total_frames": n,
                       "eligible_frames": v, "same_frames": s, "same_over_all": s/n if n else None,
                       "eligible_over_all": v/n if n else None, "same_over_eligible": s/v if v else None,
                       "status": "ok" if n and v else "insufficient"})
    return output


def inner_grid_envelope(rows: list[dict]) -> tuple[list[dict], list[dict]]:
    """Describe already observed inner-validation profiles, not outer-test upper bounds."""
    envelope, profile = [], []
    for key in sorted({(r["outer_test"], r["inner_validation"]) for r in rows}):
        group = sorted([r for r in rows if (r["outer_test"], r["inner_validation"]) == key], key=lambda r: float(r["lambda"]))
        fixed = next(float(r["mse_m2"]) for r in group if float(r["lambda"]) == .62)
        if not np.isfinite(fixed) or fixed <= 0: raise ValueError("Invalid reference MSE")
        for row in group:
            loss = float(row["mse_m2"])
            if not np.isfinite(loss) or loss < 0: raise ValueError("Invalid inner MSE")
            profile.append(row | {"gain_percent": 100*(1-np.sqrt(loss/fixed))})
        best = min(group, key=lambda r: (float(r["mse_m2"]), float(r["lambda"])))
        envelope.append({"source": "Metrica", "outer_test": key[0], "inner_validation": key[1],
                         "inner_train": best["inner_train"], "best_lambda": float(best["lambda"]),
                         "gain_percent": 100*(1-np.sqrt(float(best["mse_m2"])/fixed)),
                         "scope": "observed_inner_validation_grid_not_outer_upper_bound"})
    return envelope, profile
