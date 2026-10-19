# Historical Pitch Control v2 parameter sensitivity and independent evaluation gate

> English translation of a frozen historical report, not a new experiment or a change to its gate. Dates, pending reviews, and pass/fail statements describe the original run. No new validation, model fitting, or private review records are included.
> [Original Chinese report](https://football-research-neon.vercel.app/api/football/research/reports/pitch-control-tuning?lang=zh-CN). Source SHA-256: `7b53ba34ec4d02b0f89e4964763c47e5b5d56e18a28a53395faf5b35ff3029c0`. Translation release: `2026-10-19`.

- Generated: `2026-08-01T07:48:34.869001+00:00`
- Candidate count: `9`
- Best on tuning set: `lambda_1_8`
- Selected: `lambda_1_8`
- Independent-evaluation gate: `candidate_preserves_independent_performance`

## Tuning set

|Candidate|Parameter overrides|Independent events|v1|v2|Difference|
|---|---|---:|---:|---:|---:|
|`default`|`{}`|574|54.5%|61.7%|+7.1 percentage points|
|`lambda_1_2`|`{"lambda_": 1.2}`|574|54.5%|58.7%|+4.2 percentage points|
|`lambda_1_8`|`{"lambda_": 1.8}`|574|54.5%|64.3%|+9.8 percentage points|
|`prior_10`|`{"prior_strength": 10.0}`|574|54.5%|61.7%|+7.1 percentage points|
|`prior_40`|`{"prior_strength": 40.0}`|574|54.5%|61.7%|+7.1 percentage points|
|`reach_20`|`{"max_reach": 20.0}`|574|54.5%|62.9%|+8.4 percentage points|
|`reach_30`|`{"max_reach": 30.0}`|574|54.5%|61.7%|+7.1 percentage points|
|`speed_p80`|`{"speed_percentile": 80.0}`|574|54.5%|61.7%|+7.1 percentage points|
|`speed_p90`|`{"speed_percentile": 90.0}`|574|54.5%|61.3%|+6.8 percentage points|

## Independent evaluation gate

- Original-parameter v2: `64.8%`
- Candidate-parameter v2: `67.2%`
- Same-definition v1: `59.2%`

If candidate parameters reduce v2 hit rate on the fixed independent set, the system retains the original parameters. These hit rates are descriptive comparisons, not scientific-validity evidence.

## Limitations

- Parameter search is a small deterministic sensitivity grid, not automated scientific optimization.
- Hit rates are descriptive model comparisons and do not prove scientific validity.
- The fixed independent set contains Argentina vs France and Bayer Leverkusen vs Borussia Dortmund.
