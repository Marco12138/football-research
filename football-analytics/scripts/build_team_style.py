"""Download pinned public events and build an immutable 34-match style report."""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import sys
import time

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"analytics"))
from football_analytics import team_style as ts


def sha(path: Path) -> str:
    """Hash exact bytes, including compressed public evidence."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save_json(path: Path, value: object) -> None:
    """Write reproducible JSON with no non-standard NaN values."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)+"\n")


def download(cache: Path, relative: str) -> Path:
    """Cache validated JSON from an immutable official commit with bounded retries."""
    path = cache/relative
    if path.exists():
        if not isinstance(json.loads(path.read_text()), list):
            raise ValueError("Invalid cached list: " + relative)
        return path
    url = f"https://raw.githubusercontent.com/statsbomb/open-data/{ts.SOURCE_COMMIT}/data/{relative}"
    error = None
    for attempt in range(3):
        try:
            response = requests.get(url, timeout=60)
            response.raise_for_status()
            if not isinstance(response.json(), list):
                raise ValueError("Expected a JSON list: " + url)
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary = path.with_suffix(".partial")
            temporary.write_bytes(response.content); temporary.replace(path)
            return path
        except (requests.RequestException, ValueError) as exc:
            error = exc
            time.sleep(attempt+1)
    raise RuntimeError(f"Download failed after retries: {url}: {error}")


def save_csv(path: Path, rows: list[dict]) -> None:
    """Keep all rows and missing statuses in UTF-8 CSV for independent inspection."""
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=keys); writer.writeheader()
        for row in rows:
            writer.writerow({k: json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v for k, v in row.items()})


def build(run_id: str) -> Path:
    """Freeze configuration before analysis and package only derived read-only evidence."""
    config = ts.StyleConfig()
    output = ROOT/"outputs/team_style"/run_id
    if output.exists():
        raise FileExistsError("Append-only run already exists: " + str(output))
    output.mkdir(parents=True)
    protocol = ROOT/"docs/preregistration/2026-10-18-leverkusen-style-v1.md"
    shutil.copy2(protocol, output/"protocol.md")
    amendment = ROOT/"docs/preregistration/2026-10-18-leverkusen-style-v1a-addendum.md"
    shutil.copy2(amendment, output/"protocol_addendum.md")
    freeze = {"run_id": run_id, "version": ts.VERSION, "source_commit": ts.SOURCE_COMMIT,
              "started_at": datetime.now(timezone.utc).isoformat(), "protocol_sha256": sha(protocol),
              "protocol_addendum_sha256": sha(amendment),
              "config": ts.asdict(config), "code_hashes": {str(p.relative_to(ROOT)): sha(p) for p in [Path(__file__), ROOT/"analytics/football_analytics/team_style.py"]},
              "analysis_nature": "exploratory_historical_temporal_holdout", "prediction_training": False}
    save_json(output/"execution_freeze.json", freeze)
    cache = ROOT/"data/downloads/team_style"/ts.SOURCE_COMMIT
    path = download(cache, "matches/9/281.json")
    matches = sorted([m for m in json.loads(path.read_text()) if ts.TEAM in {m["home_team"]["home_team_name"], m["away_team"]["away_team_name"]}], key=lambda m: (m["match_date"], m["match_id"]))
    if len(matches) != 34:
        raise ValueError(f"Expected exactly 34 matches, got {len(matches)}")
    sources = {"matches/9/281.json": sha(path)}
    packages = []
    for i, match in enumerate(matches):
        mid = match["match_id"]
        p = download(cache, f"events/{mid}.json")
        sources[f"events/{mid}.json"] = sha(p)
        split = "development" if i < config.development_matches else "temporal_holdout"
        package = ts.analyze_match(json.loads(p.read_text()), match, split, config)
        if not package["quality"]["score_matches_metadata"]:
            raise ValueError(f"Reconstructed score mismatch in {mid}")
        packages.append(package)
        print(f"{i+1}/34 {mid} {len(package['events'])} events {len(package['episodes'])} episodes", flush=True)
    rows = ts.metric_rows(packages)
    thresholds, examples = ts.evidence(packages, config)
    stable = ts.stability(rows, config)
    priors = ts.prior_profiles(rows, [m["match_id"] for m in matches])
    compact = []
    (output/"matches").mkdir()
    episodes = []
    for package in packages:
        mid = package["match"]["match_id"]
        payload = json.dumps(package, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()
        (output/"matches"/f"{mid}.json.gz").write_bytes(gzip.compress(payload, mtime=0))
        compact.append(package["match"] | {"quality": package["quality"], "episode_count": len(package["episodes"])})
        episodes.extend(package["match"] | e for e in package["episodes"])
    summary = {"run_id": run_id, "version": ts.VERSION, "team": ts.TEAM, "season": "2023/24", "competition": "Bundesliga",
        "source": "StatsBomb Open Data", "source_commit": ts.SOURCE_COMMIT,
        "source_url": f"https://github.com/statsbomb/open-data/tree/{ts.SOURCE_COMMIT}",
        "matches": compact, "metrics": stable, "thresholds": thresholds, "examples": examples,
        "match_metrics": [r for r in rows if r["context"] == "all"], "strata": aggregate_strata(rows),
        "totals": {"matches": len(packages), "events": sum(len(p["events"]) for p in packages),
                   "possessions": sum(e["kind"] == "possession" for e in episodes), "pressure_clips": sum(e["kind"] == "pressure" for e in episodes)},
        "limitations": ["风格与效率分别描述，不计算综合评分。", "事件数据无连续无球跑动，阵型流动性当前不可用。",
            "未校正对手强弱；主客场、比分分层不能消除全部混杂。", "时间留出仍为历史数据探索，不是新确认性证据。",
            "没有控球时长，回合数不冒充官方控球率。", "运动战/重启来源由供应商play_pattern定义，不是逐动作定位球判定。",
            "比分分层中回合数归属起点状态，事件归属事件前状态；跨状态回合可能使分层比率不同于严格同队列估计。"]}
    save_json(output/"summary.json", summary)
    save_json(output/"sources.json", sources)
    for filename, values in [("match_metrics.csv", rows), ("stability.csv", stable), ("rolling_prior.csv", priors),
                             ("episodes.csv", episodes), ("data_quality.csv", compact), ("evidence_manifest.csv", examples)]:
        save_csv(output/filename, values)
    report = ["# 勒沃库森2023/24：风格与效率画像", "", "Data: StatsBomb Open Data", "", f"固定版本：`{ts.SOURCE_COMMIT}`；批次：`{run_id}`。",
              "前22场建立画像，后12场作探索性时间留出；不训练预测模型。", "", "|指标|前22场|后12场|后减前|", "|---|---:|---:|---:|"]
    for r in stable:
        report.append(f'|{r["label"]} ({r["unit"]})|{r["development"]:.4f}|{r["temporal_holdout"]:.4f}|{r["change"]:+.4f}|')
    report += ["", "## 数据边界与反例", *["- "+s for s in summary["limitations"]], "",
               f"全部{len(episodes)}条回合/压力证据保留。示例按固定时间顺序跨比赛轮转，形成结果与未形成结果均保留。",
               "区间为整场重采样的两阶段差值95%百分位区间，不是效果证明；详见stability.csv。",
               "个人练习与人工评价未读取、未发布。下阶段先复核片段与定义，不自动升级模型。"]
    (output/"report.md").write_text("\n".join(report)+"\n")
    hashes = {str(p.relative_to(output)): sha(p) for p in sorted(output.rglob("*")) if p.is_file()}
    save_json(output/"manifest.json", freeze | {"status": "completed", "completed_at": datetime.now(timezone.utc).isoformat(), "files": hashes, "totals": summary["totals"]})
    return output


def aggregate_strata(rows: list[dict]) -> list[dict]:
    """Aggregate exposures within declared contexts without averaging unequal rates."""
    groups: dict[tuple, list] = {}
    for r in rows:
        groups.setdefault((r["context"], r["metric"]), []).append(r)
    out = []
    for (context, metric), values in sorted(groups.items()):
        n, d = sum(r["numerator"] for r in values), sum(r["denominator"] for r in values)
        out.append({"context": context, "metric": metric, "numerator": n, "denominator": d,
                    "value": n/d*values[0]["scale"] if d else None, "matches": len(values),
                    "status": "available" if d else "no_exposure"})
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default="20261018-leverkusen-style-v1a")
    print(build(parser.parse_args().run_id))
