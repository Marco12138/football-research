"""Source-separated league context and transparent feature-level event evidence."""
from __future__ import annotations

from collections import Counter, defaultdict
import csv
from dataclasses import asdict, dataclass
from datetime import datetime
import io
from typing import Any

import numpy as np

from . import team_style as ts

VERSION = "team-context-v2"
RUN = "20261018-leverkusen-context-v2"
LEAGUE_URL = "https://football-data.co.uk/mmz4281/2324/D1.csv"
TEAM_MAP = {"Leverkusen": ts.TEAM, "Dortmund": "Borussia Dortmund", "Stuttgart": "VfB Stuttgart",
    "FC Koln": "FC Köln", "Darmstadt": "Darmstadt 98", "Ein Frankfurt": "Eintracht Frankfurt",
    "Heidenheim": "FC Heidenheim", "Mainz": "FSV Mainz 05", "M'gladbach": "Borussia Mönchengladbach"}
LEAGUE_METRICS = {
    "shots_per_match": ("每场射门", "shots", "games", 1, "次/场"),
    "shots_against_per_match": ("每场被射门", "shots_against", "games", 1, "次/场"),
    "on_target_pct": ("射正占射门比例", "on_target", "shots", 100, "%"),
    "goals_per_100_shots": ("每100次射门进球", "goals", "shots", 100, "球"),
}
COHORT_FIELDS = {k: (v[2], v[3]) for k, v in ts.METRICS.items()} | {
    "passes_per_possession": ("poss_passes", "possessions"),
    "shots_per_100_possessions": ("poss_shots", "possessions"),
    "xg_per_100_possessions": ("poss_xg", "possessions"),
    "shots_conceded_per_100_opp_possessions": ("opp_poss_shots", "opponent_possessions"),
    "xg_conceded_per_100_opp_possessions": ("opp_poss_xg", "opponent_possessions"),
}
FEATURE_ROLES = {
    "forward_pass_pct": ("向前传球", "横传或回传"),
    "passes_per_possession": ("至少5次传球", "少于5次传球"),
    "wide_entry_pct": ("边路进入三区", "中路进入三区"),
    "high_pressure_pct": ("高位压力", "中低位压力"),
    "defensive_height": ("前场防守动作", "中后场防守动作"),
    "pressures_per_100_opp_passes": ("对手回合内有压力事件", "没有记录到压力事件"),
    "shots_per_100_possessions": ("回合形成射门", "回合没有射门"),
    "xg_per_100_possessions": ("回合产生已知xG", "无射门回合"),
    "xg_per_shot": ("射门xG不低于0.1", "射门xG低于0.1"),
    "completed_pass_pct": ("成功传球", "失败传球"),
    "shots_conceded_per_100_opp_possessions": ("对手形成射门", "对手未形成射门"),
    "xg_conceded_per_100_opp_possessions": ("对手回合xG不低于0.1", "对手回合xG低于0.1"),
}


@dataclass(frozen=True)
class ContextConfig:
    """Prespecified descriptive settings; none selected on new outcome values."""
    prior_games: int = 4
    prior_ppg: float = 1.5
    minimum_history: int = 5
    lower_ppg: float = 1.1
    higher_ppg: float = 1.8
    minimum_cell_matches: int = 2
    bootstrap_draws: int = 1000
    seed: int = 20261019
    reference_before: str = "2024-02-23"
    examples_per_cell: int = 2
    action_context_seconds: float = 4.0
    example_xg_boundary: float = 0.1


def read_league(raw: bytes) -> list[dict]:
    """Validate the full league and retain only declared non-betting fields."""
    rows, seen = [], set()
    for r in csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))):
        if not r.get("Date"):
            continue
        date = datetime.strptime(r["Date"], "%d/%m/%Y").date().isoformat()
        home, away = (TEAM_MAP.get(r[k], r[k]) for k in ("HomeTeam", "AwayTeam"))
        key = (date, home, away)
        if key in seen or home == away:
            raise ValueError("Duplicate or invalid league match")
        seen.add(key)
        values = {k: int(r[k]) for k in ("FTHG", "FTAG", "HS", "AS", "HST", "AST")}
        if any(v < 0 for v in values.values()) or values["HST"] > values["HS"] or values["AST"] > values["AS"]:
            raise ValueError("Invalid count or missing required league observation")
        rows.append({"date": date, "home": home, "away": away, "score": [values["FTHG"], values["FTAG"]],
                     "shots": [values["HS"], values["AS"]], "on_target": [values["HST"], values["AST"]]})
    rows.sort(key=lambda r: (r["date"], r["home"], r["away"]))
    counts = Counter(t for r in rows for t in (r["home"], r["away"]))
    if len(rows) != 306 or len(counts) != 18 or set(counts.values()) != {34}:
        raise ValueError("Expected a complete 306-match, 18-team, 34-game league")
    return rows


def prior_strength(matches: list[dict], config: ContextConfig) -> list[dict]:
    """Use earlier dates only; same-day scores never affect one another's inputs."""
    records = []
    for m in matches:
        for team in (m["home"], m["away"]):
            prior = [p for p in matches if p["date"] < m["date"] and team in {p["home"], p["away"]}]
            points = 0
            for p in prior:
                side = int(p["away"] == team)
                a, b = p["score"][side], p["score"][1-side]
                points += 3 if a > b else 1 if a == b else 0
            shrunk = (points+config.prior_games*config.prior_ppg)/(len(prior)+config.prior_games)
            tier = "unknown" if len(prior) < config.minimum_history else "lower" if shrunk < config.lower_ppg else "higher" if shrunk >= config.higher_ppg else "middle"
            records.append({"date": m["date"], "team": team, "opponent": m["away"] if team == m["home"] else m["home"],
                "prior_games": len(prior), "prior_points": points, "raw_ppg": points/len(prior) if prior else None,
                "shrunk_ppg": shrunk, "tier": tier, "latest_input_date": max((p["date"] for p in prior), default=None),
                "prior_input_hash": ts.digest(prior)})
    return records


def league_sides(matches: list[dict], strengths: list[dict]) -> list[dict]:
    """Keep paired home/away rows under one match resampling ID."""
    lookup = {(r["date"], r["team"]): r for r in strengths}
    rows = []
    for index, m in enumerate(matches):
        for side, team in enumerate((m["home"], m["away"])):
            opp = m["away"] if side == 0 else m["home"]
            strength = lookup[m["date"], opp]
            rows.append({"match_unit": index, "team": team, "opponent": opp, "date": m["date"],
                "venue": "home" if side == 0 else "away", "tier": strength["tier"],
                "cell": ("home" if side == 0 else "away")+":"+strength["tier"],
                "games": 1, "shots": m["shots"][side], "shots_against": m["shots"][1-side],
                "on_target": m["on_target"][side], "goals": m["score"][side]})
    return rows


def tensor(rows: list[dict], units: list[Any], cells: list[str], numerator: str, denominator: str) -> np.ndarray:
    """Aggregate exposure and outcome into matched unit by stratum arrays."""
    out = np.zeros((len(units), len(cells), 2))
    ui, ci = {v:i for i,v in enumerate(units)}, {v:i for i,v in enumerate(cells)}
    for r in rows:
        if r["match_unit"] in ui and r["cell"] in ci:
            out[ui[r["match_unit"]], ci[r["cell"]]] += [r.get(numerator, 0), r.get(denominator, 0)]
    return out


def compare(a: np.ndarray, b: np.ndarray, reference: np.ndarray, scale: float, config: ContextConfig,
            paired: bool = False, bootstrap: bool = True) -> dict:
    """Direct standardization on common support with whole-match uncertainty."""
    aa, bb = a.sum(axis=0), b.sum(axis=0)
    valid = ((a[:, :, 1] > 0).sum(axis=0) >= config.minimum_cell_matches) & ((b[:, :, 1] > 0).sum(axis=0) >= config.minimum_cell_matches) & (reference > 0)
    def raw(x: np.ndarray) -> float | None:
        """Return a ratio of totals, not a mean of percentages."""
        return float(scale*x[..., 0].sum()/x[..., 1].sum()) if x[..., 1].sum() else None
    result = {"raw_a": raw(aa), "raw_b": raw(bb), "common_cells": np.flatnonzero(valid).tolist(),
        "reference_coverage": float(reference[valid].sum()/reference.sum()) if reference.sum() else 0.,
        "exposure_coverage_a": float(aa[valid, 1].sum()/aa[:, 1].sum()) if aa[:, 1].sum() else 0.,
        "exposure_coverage_b": float(bb[valid, 1].sum()/bb[:, 1].sum()) if bb[:, 1].sum() else 0.,
        "common_raw_a": raw(aa[valid]), "common_raw_b": raw(bb[valid]), "standardized_a": None,
        "standardized_b": None, "difference": None, "interval": None, "valid_bootstrap": 0, "status": "insufficient"}
    if not valid.any():
        return result
    weights = reference[valid]/reference[valid].sum()
    def standardized(x: np.ndarray) -> np.ndarray:
        """Mark resamples missing a supported stratum as unavailable, not zero."""
        den = x[..., valid, 1]
        values = np.divide(x[..., valid, 0]*scale, den, out=np.full_like(den, np.nan), where=den > 0)
        return (values*weights).sum(axis=-1)
    va, vb = float(standardized(aa)), float(standardized(bb))
    result.update(standardized_a=va, standardized_b=vb, difference=va-vb, status="descriptive_common_support")
    if bootstrap:
        rng = np.random.default_rng(config.seed)
        ia = rng.integers(0, len(a), size=(config.bootstrap_draws, len(a)))
        ib = ia if paired else rng.integers(0, len(b), size=(config.bootstrap_draws, len(b)))
        delta = standardized(a[ia].sum(axis=1))-standardized(b[ib].sum(axis=1))
        ok = delta[np.isfinite(delta)]
        result["valid_bootstrap"] = len(ok)
        result["interval"] = np.quantile(ok, [.025, .975]).tolist() if len(ok) else None
    return result


def league_comparison(matches: list[dict], strengths: list[dict], config: ContextConfig) -> list[dict]:
    """Compare each team with the other teams using one supplier and fixed weights."""
    sides = league_sides(matches, strengths)
    cells = sorted({r["cell"] for r in sides})
    units = list(range(len(matches)))
    results = []
    for team in sorted({r["team"] for r in sides}):
        for metric, (label, num, den, scale, unit) in LEAGUE_METRICS.items():
            a = tensor([r for r in sides if r["team"] == team], units, cells, num, den)
            b = tensor([r for r in sides if r["team"] != team], units, cells, num, den)
            ref = tensor([r for r in sides if r["team"] != ts.TEAM and r["date"] < config.reference_before], units, cells, num, den)[:, :, 1].sum(axis=0)
            results.append({"team": team, "metric": metric, "label": label, "unit": unit,
                "source": "Football-Data.co.uk", "matches": int((a[:, :, 1].sum(axis=1) > 0).sum()),
                "cells": cells, **compare(a, b, ref, scale, config, paired=True, bootstrap=team == ts.TEAM)})
    return results


def possession_groups(package: dict, own: bool) -> list[list[dict]]:
    """Use stable provider possession IDs without joining across halves."""
    groups: dict[tuple, list] = defaultdict(list)
    for e in package["events"]:
        if (e["team"] == ts.TEAM) != own or e["team"] != e["possession_team"] or e["type"] not in ts.ON_BALL or e["possession_id"] is None or e["period"] not in {1, 2}:
            continue
        groups[e["period"], e["possession_id"], e["team"]].append(e)
    return list(groups.values())


def event_cells(package: dict, tier: str) -> list[dict]:
    """Assign possession numerators and denominators to the same starting state."""
    counts: dict[str, Counter] = defaultdict(Counter)
    for e in package["events"]:
        if e["period"] not in {1, 2}:
            continue
        c = counts[e["state"]+":"+tier]
        if e["team"] != ts.TEAM:
            c["opponent_passes"] += int(e["type"] == "Pass")
            continue
        if e["type"] == "Pass":
            c["passes"] += 1; c["completed"] += e["outcome"] is None
            if e["start"] and e["end"]:
                c["located_passes"] += 1; c["forward"] += e["end"][0]-e["start"][0] >= 5
        if ts.is_entry(e, ts.StyleConfig()):
            c["entries"] += 1; c["wide_entries"] += e["end"][1] < 80/3 or e["end"][1] > 160/3
        if e["type"] == "Shot" and e["xg"] is not None:
            c["xg"] += e["xg"]; c["known_xg_shots"] += 1
        if e["type"] == "Pressure":
            c["pressures"] += 1
            if e["start"]:
                c["located_pressures"] += 1; c["high_pressures"] += e["start"][0] >= 80
        if (e["type"] in {"Pressure", "Interception"} or e["tackle"]) and e["start"]:
            c["defensive_x"] += e["start"][0]; c["located_defensive"] += 1
    for own in (True, False):
        for chain in possession_groups(package, own):
            c = counts[chain[0]["state"]+":"+tier]
            if own:
                c["possessions"] += 1
                c["poss_passes"] += sum(e["type"] == "Pass" for e in chain)
                c["poss_shots"] += sum(e["type"] == "Shot" for e in chain)
                c["poss_xg"] += sum(e["xg"] or 0 for e in chain)
            else:
                c["opponent_possessions"] += 1
                c["opp_poss_shots"] += sum(e["type"] == "Shot" for e in chain)
                c["opp_poss_xg"] += sum(e["xg"] or 0 for e in chain)
    return [{"match_unit": package["match"]["match_id"], "split": package["match"]["split"],
             "cell": cell, **dict(c)} for cell,c in sorted(counts.items())]


def context_comparison(packages: list[dict], opponent_context: dict[int, dict], config: ContextConfig) -> tuple[list[dict], list[dict]]:
    """Describe early/late differences on common score-strength support only."""
    rows = [r for p in packages for r in event_cells(p, opponent_context[p["match"]["match_id"]]["tier"])]
    cells = sorted({r["cell"] for r in rows})
    early = [p["match"]["match_id"] for p in packages if p["match"]["split"] == "development"]
    late = [p["match"]["match_id"] for p in packages if p["match"]["split"] == "temporal_holdout"]
    results = []
    for key, (_, label, _, _, scale, unit) in ts.METRICS.items():
        num, den = COHORT_FIELDS[key]
        a, b = tensor(rows, late, cells, num, den), tensor(rows, early, cells, num, den)
        results.append({"metric": key, "label": label, "unit": unit, "source": "StatsBomb",
            "cohort_version": "cohort-v2", "a": "last_12", "b": "first_22", "cells": cells,
            "league_event_comparator": "unavailable", **compare(a, b, b[:, :, 1].sum(axis=0), scale, config)})
    return results, rows


def feature_candidates(package: dict, config: ContextConfig) -> list[dict]:
    """Predeclare both sides of every feature, independent of numerical model fit."""
    rows, out = package["events"], []
    def add(metric: str, chain: list[dict], focus: list[dict], positive: bool, measurement: str, unit: bool = False) -> None:
        """Bind an example to exact event IDs and a reproducible retrospective slice."""
        first, last = chain[0], chain[-1]
        if not unit and first["seconds"] is not None:
            chain = [e for e in rows if e["period"] == first["period"] and e["seconds"] is not None
                     and first["seconds"]-config.action_context_seconds <= e["seconds"] <= first["seconds"]+config.action_context_seconds]
        if not chain:
            return
        role = "a" if positive else "b"
        out.append({"case_id": f'{package["match"]["match_id"]}-f-{metric}-{first["index"]}',
            "metric": metric, "role": role, "role_label": FEATURE_ROLES[metric][0 if positive else 1],
            "match": package["match"], "period": first["period"], "index": chain[0]["index"], "end_index": chain[-1]["index"],
            "anchor_id": first["event_id"], "focus_ids": [e["event_id"] for e in focus],
            "minute": first["minute"], "second": first["second"], "player": first["player"], "state": first["state"],
            "measurement": measurement, "event_count": len(chain), "selection": "chronological_round_robin",
            "limitation": "单片段仅说明该特征如何出现，不证明赛季独特性或因果效果。"})
    for e in rows:
        if e["team"] != ts.TEAM or e["period"] not in {1, 2}:
            continue
        if e["type"] == "Pass":
            add("completed_pass_pct", [e], [e], e["outcome"] is None, "结果："+(e["outcome"] or "Completed"))
            if e["start"] and e["end"]:
                dx = e["end"][0]-e["start"][0]
                add("forward_pass_pct", [e], [e], dx >= 5, f"纵向推进 {dx:+.1f} 坐标单位；"+(e["outcome"] or "Completed"))
        if ts.is_entry(e, ts.StyleConfig()):
            wide = e["end"][1] < 80/3 or e["end"][1] > 160/3
            add("wide_entry_pct", [e], [e], wide, f"终点 x={e['end'][0]:.1f}, y={e['end'][1]:.1f}；成功进入进攻三区")
        if e["type"] == "Pressure" and e["start"]:
            add("high_pressure_pct", [e], [e], e["start"][0] >= 80, f"压力事件 x={e['start'][0]:.1f}；高位边界80")
        if (e["type"] in {"Pressure", "Interception"} or e["tackle"]) and e["start"]:
            add("defensive_height", [e], [e], e["start"][0] >= 80, f"防守动作 x={e['start'][0]:.1f}；不是整队防线位置")
        if e["type"] == "Shot" and e["xg"] is not None:
            add("xg_per_shot", [e], [e], e["xg"] >= config.example_xg_boundary, f"供应商xG={e['xg']:.3f}；结果 {e['outcome'] or '未知'}")
    for own in (True, False):
        for chain in possession_groups(package, own):
            full = [e for e in rows if e["period"] == chain[0]["period"] and chain[0]["index"] <= e["index"] <= chain[-1]["index"]]
            shots = [e for e in chain if e["type"] == "Shot"]
            xg = sum(e["xg"] or 0 for e in shots)
            if own:
                passes = [e for e in chain if e["type"] == "Pass"]
                add("passes_per_possession", full, passes, len(passes) >= 5, f"本回合 {len(passes)} 次传球，{len(shots)} 次射门", True)
                add("shots_per_100_possessions", full, shots, bool(shots), f"本回合 {len(shots)} 次射门；展示整个回合而非百回合统计", True)
                if xg > 0 or not shots:
                    add("xg_per_100_possessions", full, shots, xg > 0, f"本回合已知xG合计 {xg:.3f}，{len(shots)} 次射门", True)
            else:
                pressures = [e for e in full if e["team"] == ts.TEAM and e["type"] == "Pressure"]
                add("pressures_per_100_opp_passes", full, pressures, bool(pressures), f"对手回合 {sum(e['type']=='Pass' for e in chain)} 次传球，{len(pressures)} 次本队Pressure", True)
                add("shots_conceded_per_100_opp_possessions", full, shots, bool(shots), f"对手回合 {len(shots)} 次射门；A类是防守不利结果", True)
                add("xg_conceded_per_100_opp_possessions", full, shots, xg >= config.example_xg_boundary, f"对手回合已知xG合计 {xg:.3f}；0.1仅为案例分组边界", True)
    return out


def select_examples(packages: list[dict], config: ContextConfig) -> tuple[list[dict], list[dict]]:
    """Choose chronological examples and retain candidate counts for all 48 cells."""
    candidates = [c for p in packages for c in feature_candidates(p, config)]
    examples, audit = [], []
    for key in ts.METRICS:
        for split in ("development", "temporal_holdout"):
            for role in ("a", "b"):
                eligible = [c for c in candidates if c["metric"] == key and c["role"] == role and c["match"]["split"] == split]
                eligible.sort(key=lambda c: (c["match"]["date"], c["match"]["match_id"], c["period"], c["index"]))
                chosen, used = [], set()
                for c in eligible:
                    if c["match"]["match_id"] not in used and len(chosen) < config.examples_per_cell:
                        chosen.append(c); used.add(c["match"]["match_id"])
                examples.extend(chosen)
                audit.append({"metric": key, "split": split, "role": role, "candidates": len(eligible), "selected": len(chosen),
                    "status": "complete" if len(chosen) == config.examples_per_cell else "insufficient"})
    return examples, audit
