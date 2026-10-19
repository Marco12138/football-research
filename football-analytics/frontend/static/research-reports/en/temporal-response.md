# Temporal-response and off-ball eligibility diagnostics

> English translation of a frozen historical report, not a new experiment or a change to its gate. Dates, pending reviews, and pass/fail statements describe the original run. No new validation, model fitting, or private review records are included.
> [Original Chinese report](https://football-research-neon.vercel.app/api/football/research/reports/temporal-response?lang=zh-CN). Source SHA-256: `d52f3321d8fef20157b1137741f61258a5f027aba5d7866e695bc6dfde1d5584`. Translation release: `2026-10-19`.

## 0. Task

Compare only h and h²/2 temporal responses with shared coefficients. No constant-propulsion model was developed.

## 1. Formula

\[\widehat{\mathbf x}_q(h)=K_{gs,b}(h)+g_q(h)\sum_k\theta_{k,g,s,q}F_k(t_0),\quad g_L(h)=h,\ g_Q(h)=h^2/2.\]

The baseline is trained separately by horizon; correction coefficients are shared across 1/2/3 seconds. Both arms use equal-match, equal-horizon loss, training RMS scaling, and ridge penalty 10.

Fit and freeze the strong baseline first, then fit its in-sample training residuals. Zero coefficients recover the baseline exactly. Coefficients are not interpreted as physical quantities.

## 2. Data and protocol

Three Metrica matches at 25Hz; 95,428 common origins on a one-second grid. Protocol commit `f3ff52c` preceded fitting.

Leave one complete match out within the same source. Original scales, causal features, and old comparison-row hashes are unchanged. Baseline predictions match the old frozen model element by element.

Paired 10-second time blocks, 2000 resamples, with same-frame players resampled together. Targets are not clipped or smoothed.

## 3. Implementation and output

A separate analysis module, runner, read-only API, and compact diagnostic section on the existing research page were added. All earlier results are retained.

## 4. Actual held-out results

All results are Metrica whole-match holdout, aggregated with equal fold weights, not training error. The primary description is quadratic versus linear at 3 seconds, alongside comparison with the strong baseline.

|Comparison|Horizon|Reference RMSE (m)|Candidate RMSE (m)|Equal-fold improvement (%)|Positive folds|
|---|---:|---:|---:|---:|---:|
|linear_vs_K_gs_b|1|0.727628|0.737074|-1.2903|0/3|
|linear_vs_K_gs_b|2|2.344432|2.329516|0.6443|3/3|
|linear_vs_K_gs_b|3|4.387268|4.340898|1.0619|3/3|
|quadratic_vs_K_gs_b|1|0.727628|0.724805|0.3939|3/3|
|quadratic_vs_K_gs_b|2|2.344432|2.326917|0.7534|3/3|
|quadratic_vs_K_gs_b|3|4.387268|4.341019|1.0602|3/3|
|quadratic_vs_linear|1|0.737074|0.724805|1.6616|3/3|
|quadratic_vs_linear|2|2.329516|2.326917|0.1097|3/3|
|quadratic_vs_linear|3|4.340898|4.341019|-0.0018|2/3|

### Prespecified per-match description: quadratic versus linear at 3 seconds

|Held-out match|Reference RMSE|Candidate RMSE|Improvement (%)|Paired delta-RMSE block interval (m)|
|---|---:|---:|---:|---|
|sample-game-1|4.212649|4.212280|0.0088|[-0.001324, 0.002144]|
|sample-game-2|4.231950|4.230839|0.0262|[-0.000546, 0.002637]|
|sample-game-3|4.578095|4.579939|-0.0403|[-0.003158, -0.000534]|

### Off-ball eligibility audit (no fitting)

|Match|Common origins|Eligible origins|Multiple-candidate origins|
|---|---:|---:|---:|
|sample-game-1|28313|7336|551|
|sample-game-2|28775|6743|452|
|sample-game-3|38340|9870|602|

The manifest was saved and hashed before new fitting. Eligibility did not use future persistence and did not remove samples from the primary evaluation.

## 5. What this iteration did not do

- Only exploratory whole-match holdout on three Metrica matches; neither SkillCorner nor reserved matches were used.
- Both temporal responses use the five original spatial features. Physical forces and actual marking intent were not tested.
- Corrections use in-sample baseline training residuals; this iteration did not cross-fit residuals within training data.
- The off-ball audit covers the existing one-second origin grid, not all match events or independent episodes.
- Five-metre proximity is only a matchup proxy. Multiple-candidate ambiguity is recorded; identities are not matched across matches.
- Block intervals describe within-match paired errors only. Three matches do not support claims about professional football in general.
- Supplier smoothing parameters are unknown. Differentiation, targets, default model, and previous gates were not changed.
- No new prediction default was selected, no old gate was changed, and no supervisor review was filled in automatically.

## 6. Next steps

First explain the distinction between the direct comparison and the increment over the strong baseline, then discuss whether a separate protocol for a constant-propulsion candidate is worthwhile. Scientific passage cannot be decided by taking the best of multiple candidates.
