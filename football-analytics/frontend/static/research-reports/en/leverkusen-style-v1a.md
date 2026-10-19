# Leverkusen 2023/24: style and efficiency profile

> English translation of a frozen historical report, not a new experiment or a change to its gate. Dates, pending reviews, and pass/fail statements describe the original run. No new validation, model fitting, or private review records are included.
> [Original Chinese report](https://football-research-neon.vercel.app/api/football/research/reports/leverkusen-style-v1a?lang=zh-CN). Source SHA-256: `f0d2c2441b726b0cfa9319a088e1ae898898c119a9bdc1fc7b2dd03b5ea2c1a3`. Translation release: `2026-10-19`.

Data: StatsBomb Open Data.

Pinned source: `4b73468fc5b0f1950f9f66fada70ad3a4f9327cb`; run: `20261018-leverkusen-style-v1a`.
The first 22 matches establish the profile; the last 12 provide an exploratory temporal holdout. No predictive model is trained.

|Metric|First 22 matches|Last 12 matches|Later minus earlier|
|---|---:|---:|---:|
|Forward-pass share (%)|42.9455|43.0800|+0.1346|
|Passes per possession chain (passes/chain)|8.6318|8.7367|+0.1049|
|Wide share of final-third entries (%)|78.2993|83.0619|+4.7626|
|High-pressure-event share (%)|31.7465|38.4139|+6.6673|
|Mean longitudinal defensive-action location (coordinate units)|60.9841|64.8276|+3.8435|
|Pressure events per 100 opponent passes (events)|31.5496|32.8316|+1.2819|
|Shots per 100 chains (shots)|21.3508|24.0375|+2.6867|
|Known xG per 100 chains (xG)|2.4782|2.8299|+0.3516|
|Mean xG among shots with xG (xG/shot)|0.1161|0.1177|+0.0017|
|Pass completion (%)|87.8218|88.5303|+0.7084|
|Shots conceded per 100 opponent chains (shots)|11.1636|12.3223|+1.1587|
|xG conceded per 100 opponent chains (xG)|1.0664|1.1556|+0.0892|

## Data boundaries and counterexamples

- Style and efficiency are described separately; no composite score is computed.
- Event data lack continuous off-ball movement. Formation fluidity is unavailable.
- Opponent strength is not adjusted here. Home/away and score-state stratification do not remove all confounding.
- Temporal holdout remains exploration of historical data, not new confirmatory evidence.
- Possession duration is absent; possession-chain counts are not official possession percentage.
- Open-play/restart provenance uses the supplier's play_pattern, not per-action set-piece adjudication.
- In score-state strata, chain counts belong to origin state, while events belong to pre-event state. Chains spanning states can make stratified ratios differ from a strictly matched-cohort estimate.

All 4424 possession/pressure evidence entries are retained. Examples rotate across matches in fixed chronological order, retaining both episodes with and without the target outcome.

Intervals are whole-match-resampled 95% percentile intervals for the difference between the two periods, not proof of an effect; see `stability.csv`.

Personal practice and human reviews were neither read nor published. Next, review clips and definitions; do not upgrade models automatically.
