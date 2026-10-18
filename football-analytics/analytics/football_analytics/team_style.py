"""Event-only team style, outcome separation and chronological evidence audit."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict, dataclass
import hashlib
import json
import math
from typing import Any

import numpy as np

VERSION = "leverkusen-style-v1a"
TEAM = "Bayer Leverkusen"
SOURCE_COMMIT = "4b73468fc5b0f1950f9f66fada70ad3a4f9327cb"
ON_BALL = {"Pass", "Carry", "Shot", "Dribble"}
OPEN_PLAY = {"Regular Play", "From Counter"}


@dataclass(frozen=True)
class StyleConfig:
    """Frozen exploratory definitions in StatsBomb coordinate units, not metres."""
    development_matches: int = 22
    final_third_x: float = 80.0
    forward_delta: float = 5.0
    followup_seconds: float = 5.0
    evidence_per_outcome: int = 4
    bootstrap_draws: int = 2000
    seed: int = 20261018


# Each metric carries an explicit exposure denominator; no composite score.
METRICS = {
    "forward_pass_pct": ("style", "向前传球占比", "forward", "located_passes", 100, "%"),
    "passes_per_possession": ("style", "每回合传球数", "passes", "possessions", 1, "次/回合"),
    "wide_entry_pct": ("style", "三区进入中边路占比", "wide_entries", "entries", 100, "%"),
    "high_pressure_pct": ("style", "高位压力占比", "high_pressures", "located_pressures", 100, "%"),
    "defensive_height": ("style", "防守动作平均纵向位置", "defensive_x", "located_defensive", 1, "坐标单位"),
    "pressures_per_100_opp_passes": ("style", "每100次对手传球的压力事件", "pressures", "opponent_passes", 100, "次"),
    "shots_per_100_possessions": ("efficiency", "每100回合射门", "shots", "possessions", 100, "次"),
    "xg_per_100_possessions": ("efficiency", "每100回合已知xG", "xg", "possessions", 100, "xG"),
    "xg_per_shot": ("efficiency", "有xG射门的平均xG", "xg", "known_xg_shots", 1, "xG/射门"),
    "completed_pass_pct": ("efficiency", "传球成功率", "completed", "passes", 100, "%"),
    "shots_conceded_per_100_opp_possessions": ("efficiency", "每100对手回合被射门", "opponent_shots", "opponent_possessions", 100, "次"),
    "xg_conceded_per_100_opp_possessions": ("efficiency", "每100对手回合被创造xG", "opponent_xg", "opponent_possessions", 100, "xG"),
}


def digest(value: Any) -> str:
    """Hash canonical JSON to bind protocol, inputs and results."""
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False).encode()).hexdigest()


def finite(value: Any) -> float | None:
    """Keep missing or invalid numeric observations explicitly unavailable."""
    try:
        number = float(value)
        return number if math.isfinite(number) else None
    except (ValueError, TypeError):
        return None


def point(value: Any) -> list[float] | None:
    """Accept only valid 120 by 80 event coordinates without clipping."""
    if not isinstance(value, list) or len(value) < 2:
        return None
    x, y = finite(value[0]), finite(value[1])
    return [x, y] if x is not None and y is not None and 0 <= x <= 120 and 0 <= y <= 80 else None


def native_seconds(event: dict) -> float | None:
    """Parse provider period-relative fractional timestamp, never cross halftime."""
    try:
        h, m, s = map(float, event["timestamp"].split(":"))
        return h * 3600 + m * 60 + s if 0 <= m < 60 and 0 <= s < 60 else None
    except (KeyError, ValueError, AttributeError):
        return None


def normalize(raw: list[dict], match: dict, reference_team: str = TEAM) -> tuple[list[dict], dict]:
    """Add strictly pre-event score and dismissal context to provider event data.

    Goal and dismissal updates happen after emitting the current event. Own Goal
    Against is counted once; the paired Own Goal For record is not counted twice.
    """
    home = match["home_team"]["home_team_name"]
    away = match["away_team"]["away_team_name"]
    if reference_team not in {home, away}:
        raise ValueError("Match does not contain Bayer Leverkusen")
    score = {home: 0, away: 0}
    dismissed: dict[str, set] = {home: set(), away: set()}
    rows, seen = [], set()
    quality = {"events": len(raw), "missing_locations": 0, "missing_timestamps": 0,
               "unknown_teams": 0, "duplicate_event_ids": 0, "nonmonotone_timestamps": 0,
               "missing_shot_xg": 0, "unknown_dismissal_identity": 0}
    previous: dict[int, float] = {}
    for e in sorted(raw, key=lambda e: e["index"]):
        eid = e["id"]
        if eid in seen:
            quality["duplicate_event_ids"] += 1
            raise ValueError("Duplicate event UUID: " + eid)
        seen.add(eid)
        typ, team = e.get("type", {}).get("name"), e.get("team", {}).get("name")
        if team not in score:
            quality["unknown_teams"] += 1
            continue
        opponent = away if team == home else home
        our_opponent = away if home == reference_team else home
        period, seconds = e.get("period"), native_seconds(e)
        if seconds is None:
            quality["missing_timestamps"] += 1
        elif period in previous and seconds < previous[period]:
            quality["nonmonotone_timestamps"] += 1
        if seconds is not None:
            previous[period] = seconds
        start = point(e.get("location"))
        action = e.get(str(typ).lower(), {})
        end = point(action.get("end_location"))
        if start is None:
            quality["missing_locations"] += 1
        xg = finite(e.get("shot", {}).get("statsbomb_xg"))
        if typ == "Shot" and xg is None:
            quality["missing_shot_xg"] += 1
        difference = score[reference_team] - score[our_opponent]
        number_diff = len(dismissed[our_opponent]) - len(dismissed[reference_team])
        row = {"event_id": eid, "index": e["index"], "period": period, "seconds": seconds,
               "timestamp": e.get("timestamp"), "minute": e.get("minute"), "second": e.get("second"),
               "type": typ, "team": team, "player": e.get("player", {}).get("name"),
               "player_id": e.get("player", {}).get("id"), "start": start, "end": end,
               "recipient": e.get("pass", {}).get("recipient", {}).get("name"),
               "outcome": action.get("outcome", {}).get("name"), "xg": xg,
               "possession_id": e.get("possession"), "possession_team": e.get("possession_team", {}).get("name"),
               "pattern": e.get("play_pattern", {}).get("name"),
               "state": "leading" if difference > 0 else "trailing" if difference < 0 else "drawing",
               "numbers": "advantage" if number_diff > 0 else "disadvantage" if number_diff < 0 else "equal",
               "score_before": [score[home], score[away]],
               "tackle": typ == "Duel" and e.get("duel", {}).get("type", {}).get("name") == "Tackle"}
        rows.append(row)
        if typ == "Shot" and row["outcome"] == "Goal":
            score[team] += 1
        elif typ == "Own Goal Against":
            score[opponent] += 1
        card = (e.get("foul_committed", {}).get("card") or e.get("bad_behaviour", {}).get("card") or {}).get("name")
        if card in {"Red Card", "Second Yellow"}:
            pid = row["player_id"]
            if pid is None:
                quality["unknown_dismissal_identity"] += 1
            else:
                dismissed[team].add(pid)
    quality["reconstructed_score"] = [score[home], score[away]]
    quality["score_matches_metadata"] = quality["reconstructed_score"] == [match["home_score"], match["away_score"]]
    return rows, quality


def contexts(row: dict, venue: str) -> list[str]:
    """Return independent one-variable strata, not sparse joint subgroup searches."""
    phase = "open_play" if row["pattern"] in OPEN_PLAY else "restart_origin" if row["pattern"] else "unknown"
    return ["all", "score:" + row["state"], "venue:" + venue, "period:" + str(row["period"]),
            "numbers:" + row["numbers"], "phase:" + phase]


def is_entry(row: dict, config: StyleConfig) -> bool:
    """Count only completed passes or carries with valid crossing coordinates."""
    return bool(row["start"] and row["end"] and row["type"] in {"Pass", "Carry"}
                and (row["type"] != "Pass" or row["outcome"] is None)
                and row["start"][0] < config.final_third_x <= row["end"][0])


def analyze_match(raw: list[dict], match: dict, split: str, config: StyleConfig) -> dict:
    """Compute every match with identical denominators and keep negative outcomes."""
    rows, quality = normalize(raw, match)
    venue = "home" if match["home_team"]["home_team_name"] == TEAM else "away"
    counts: dict[str, dict] = defaultdict(lambda: defaultdict(float))
    possessions: dict[tuple, list] = defaultdict(list)
    opponent_possessions: dict[tuple, list] = defaultdict(list)
    for r in rows:
        if r["period"] not in {1, 2}:
            continue
        if r["team"] == TEAM and r["possession_team"] == TEAM and r["type"] in ON_BALL:
            if r["possession_id"] is not None:
                possessions[(r["period"], r["possession_id"])].append(r)
        if r["team"] != TEAM and r["possession_team"] == r["team"] and r["type"] in ON_BALL:
            if r["possession_id"] is not None:
                opponent_possessions[(r["period"], r["possession_id"], r["team"])].append(r)
        for context in contexts(r, venue):
            c = counts[context]
            if r["team"] != TEAM:
                c["opponent_passes"] += r["type"] == "Pass"
                if r["type"] == "Shot":
                    c["opponent_shots"] += 1
                    if r["xg"] is not None:
                        c["opponent_xg"] += r["xg"]
                continue
            c["events"] += 1
            if r["type"] == "Pass":
                c["passes"] += 1
                c["completed"] += r["outcome"] is None
                if r["start"] and r["end"]:
                    c["located_passes"] += 1
                    c["forward"] += r["end"][0] - r["start"][0] >= config.forward_delta
            if is_entry(r, config):
                c["entries"] += 1
                c["wide_entries"] += r["end"][1] < 80/3 or r["end"][1] > 160/3
            if r["type"] == "Shot":
                c["shots"] += 1
                if r["xg"] is not None:
                    c["xg"] += r["xg"]
                    c["known_xg_shots"] += 1
            if r["type"] == "Pressure":
                c["pressures"] += 1
                if r["start"]:
                    c["located_pressures"] += 1
                    c["high_pressures"] += r["start"][0] >= config.final_third_x
            if r["type"] in {"Pressure", "Interception"} or r["tackle"]:
                if r["start"]:
                    c["defensive_x"] += r["start"][0]
                    c["located_defensive"] += 1
    for chain in opponent_possessions.values():
        for context in contexts(chain[0], venue):
            counts[context]["opponent_possessions"] += 1
    episodes = []
    for (period, pid), chain in possessions.items():
        first = chain[0]
        for context in contexts(first, venue):
            counts[context]["possessions"] += 1
        entries = [r for r in chain if is_entry(r, config)]
        episodes.append({"case_id": f'{match["match_id"]}-p{period}-{pid}', "kind": "possession",
            "anchor_id": first["event_id"], "index": first["index"], "end_index": chain[-1]["index"],
            "period": period, "seconds": first["seconds"], "state": first["state"], "numbers": first["numbers"],
            "pattern": first["pattern"], "passes": sum(r["type"] == "Pass" for r in chain),
            "failed_passes": sum(r["type"] == "Pass" and r["outcome"] is not None for r in chain),
            "shots": sum(r["type"] == "Shot" for r in chain), "xg": sum(r["xg"] or 0 for r in chain),
            "wide_entries": sum(r["end"][1] < 80/3 or r["end"][1] > 160/3 for r in entries),
            "entries": len(entries), "player": first["player"], "minute": first["minute"], "second": first["second"],
            "result": "shot" if any(r["type"] == "Shot" for r in chain) else "no_shot"})
    for r in rows:
        if not (r["team"] == TEAM and r["type"] == "Pressure" and r["start"]
                and r["start"][0] >= config.final_third_x and r["seconds"] is not None):
            continue
        following = [e for e in rows if e["period"] == r["period"] and e["index"] > r["index"]
                     and e["seconds"] is not None and 0 <= e["seconds"] - r["seconds"] <= config.followup_seconds]
        regained = any(e["team"] == TEAM and e["possession_team"] == TEAM and e["type"] in ON_BALL for e in following)
        period_end = max((e["seconds"] for e in rows if e["period"] == r["period"] and e["seconds"] is not None), default=0)
        complete = period_end >= r["seconds"] + config.followup_seconds
        result = "own_action" if regained else "no_own_action" if complete else "incomplete"
        episodes.append({"case_id": f'{match["match_id"]}-pressure-{r["index"]}', "kind": "pressure",
            "anchor_id": r["event_id"], "index": r["index"], "end_index": following[-1]["index"] if following else r["index"],
            "period": r["period"], "seconds": r["seconds"], "state": r["state"], "numbers": r["numbers"],
            "pattern": r["pattern"], "player": r["player"], "minute": r["minute"], "second": r["second"], "result": result})
    info = {"match_id": match["match_id"], "date": match["match_date"], "split": split,
            "home": match["home_team"]["home_team_name"], "away": match["away_team"]["away_team_name"],
            "score": [match["home_score"], match["away_score"]], "venue": venue}
    return {"match": info, "counts": dict(counts), "episodes": episodes, "events": rows, "quality": quality}


def metric_rows(matches: list[dict]) -> list[dict]:
    """Return auditable long-format numerator and denominator rows."""
    result = []
    for m in matches:
        for context, c in m["counts"].items():
            for key, (kind, label, num, den, scale, unit) in METRICS.items():
                n, d = c.get(num, 0), c.get(den, 0)
                result.append(m["match"] | {"context": context, "metric": key, "kind": kind, "label": label,
                    "numerator": n, "denominator": d, "scale": scale, "unit": unit,
                    "value": n/d*scale if d else None, "status": "available" if d else "no_exposure"})
    return result


def stability(rows: list[dict], config: StyleConfig) -> list[dict]:
    """Bootstrap whole matches; intervals describe period change, not causal validity."""
    results, rng = [], np.random.default_rng(config.seed)
    for key, (kind, label, _, _, scale, unit) in METRICS.items():
        groups = [[r for r in rows if r["metric"] == key and r["context"] == "all" and r["split"] == split]
                  for split in ("development", "temporal_holdout")]
        arrays = [np.array([[r["numerator"], r["denominator"]] for r in g]) for g in groups]
        values = [float(a[:, 0].sum()/a[:, 1].sum()*scale) if a[:, 1].sum() else None for a in arrays]
        draws = []
        for a in arrays:
            sample = a[rng.integers(0, len(a), size=(config.bootstrap_draws, len(a)))].sum(axis=1)
            draws.append(np.divide(sample[:, 0]*scale, sample[:, 1], out=np.full(config.bootstrap_draws, np.nan), where=sample[:, 1] != 0))
        delta = draws[1] - draws[0]
        valid = delta[np.isfinite(delta)]
        results.append({"metric": key, "kind": kind, "label": label, "unit": unit,
            "development": values[0], "temporal_holdout": values[1],
            "change": values[1]-values[0] if None not in values else None,
            "change_interval": np.quantile(valid, [.025, .975]).tolist() if len(valid) else None,
            "development_matches": len(groups[0]), "holdout_matches": len(groups[1]),
            "equal_match_means": [float(np.mean([r["value"] for r in g if r["value"] is not None])) for g in groups],
            "status": "descriptive_only", "independent_unit": "match"})
    return results


def prior_profiles(rows: list[dict], ordered_ids: list[int]) -> list[dict]:
    """Build each match's reference from earlier matches only, including no future outcomes."""
    out = []
    for key in METRICS:
        lookup = {r["match_id"]: r for r in rows if r["metric"] == key and r["context"] == "all"}
        n, d, prior = 0., 0., []
        for mid in ordered_ids:
            r = lookup[mid]
            out.append({"match_id": mid, "metric": key, "prior_match_count": len(prior),
                        "prior_value": n/d*r["scale"] if d else None, "observed_value": r["value"],
                        "prior_ids_sha256": digest(prior)})
            n += r["numerator"]; d += r["denominator"]; prior.append(mid)
    return out


def evidence(matches: list[dict], config: StyleConfig) -> tuple[dict, list[dict]]:
    """Freeze one training-only threshold and select both outcomes without cherry-picking."""
    training = [e["passes"] for m in matches if m["match"]["split"] == "development"
                for e in m["episodes"] if e["kind"] == "possession"]
    threshold = max(3, math.ceil(float(np.median(training))))
    chosen = []
    for split in ("development", "temporal_holdout"):
        for theme in ("long_sequence", "wide_entry", "high_pressure"):
            outcomes = ("own_action", "no_own_action") if theme == "high_pressure" else ("shot", "no_shot")
            for outcome in outcomes:
                buckets = []
                for m in matches:
                    if m["match"]["split"] != split:
                        continue
                    eligible = [e for e in m["episodes"] if e["result"] == outcome and (
                        (theme == "long_sequence" and e.get("passes", 0) >= threshold)
                        or (theme == "wide_entry" and e.get("wide_entries", 0) > 0)
                        or (theme == "high_pressure" and e["kind"] == "pressure"))]
                    buckets.append([(m["match"] | e | {"theme": theme, "evidence_role": "counterexample" if outcome.startswith("no_") else "supporting_example"}) for e in eligible])
                selected = []
                while len(selected) < config.evidence_per_outcome and any(buckets):
                    for bucket in buckets:
                        if bucket and len(selected) < config.evidence_per_outcome:
                            selected.append(bucket.pop(0))
                chosen.extend(selected)
    return {"long_sequence_pass_threshold": threshold, "fitted_on": "first_22_matches_only",
            "config": asdict(config)}, chosen


def clip(package: dict, case_id: str) -> dict:
    """Expose native event points only; no invented tracking, speed or ball flight."""
    case = next((e for e in package["episodes"] if e["case_id"] == case_id), None)
    if case is None:
        raise KeyError(case_id)
    events = [e for e in package["events"] if e["period"] == case["period"] and case["index"] <= e["index"] <= case["end_index"]]
    return {"match": package["match"], "case": case, "events": events,
            "data_mode": "event_sequence", "coordinate_frame": "acting_team_attacks_right",
            "limitations": ["离散事件坐标，不是球或球员连续追踪。", "无同步比赛视频；不能据此还原无球跑动。",
                            "对手事件展示时旋转180度，统一为勒沃库森进攻向右。", "结果是回顾性证据，不是起点预测。"]}
