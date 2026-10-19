# Target-dynamics diagnostics: exploratory results

> English translation of a frozen historical report, not a new experiment or a change to its gate. Dates, pending reviews, and pass/fail statements describe the original run. No new validation, model fitting, or private review records are included.
> [Original Chinese report](https://football-research-neon.vercel.app/api/football/research/reports/target-diagnostics?lang=zh-CN). Source SHA-256: `25cc34d9b44e3e22ed90e44c182acd2ed7a95a4a4070fdd89bccfd1bc53e0168`. Translation release: `2026-10-19`.

## 0. Task

Identify how training trade-offs, weak parameter information, and a frozen environment affect the current negative results, without replacing the earlier conclusions.

## 1. Mathematics and identifiability

L_norm = mean_h(MSE_h / s_h²), where s_h² comes only from inner whole-match holdouts within the outer training matches.

Displacement sensitivity to weights is [1-c(h)](p_j-p_ref); identifiability cannot be inferred from kappa squared alone. Profiles fix valid simplex weights and refit gamma and kappa.

Future external positions use zero-order hold every 0.04 seconds, with analytic propagation of position and velocity. Parameters and origin identities are fixed. Future positions of the predicted player are never used to reset the state.

## 2. Data

Only the three Metrica matches at native 25Hz were used. Common-origin hashes match the previous run. Reference targets are neither smoothed nor clipped.

Synthetic recovery is an artificial-noise stress test on training geometry, not held-out real-match accuracy.

## 3. Architecture

Separate diagnostic modules, a runner, read-only API, and a collapsible research section were added. The original target-dynamics implementation and database were not changed.

## 4. Protocol and actual results

Protocol commit: `82f04428f1c5d32de1056f13dd174dba78c9f132`; run: `20260916-target-diagnostics-v1b`. All real-data results below are equal-fold averages from Metrica whole-match holdout.

|Model|Training branch|Horizon (s)|Strong-baseline RMSE (m)|Candidate RMSE (m)|Improvement over strong baseline (%)|
|---|---|---:|---:|---:|---:|
|multi_anchor|independent_raw|1.0|0.7276|0.8717|-19.878|
|multi_anchor|independent_raw|2.0|2.3444|2.6216|-11.827|
|multi_anchor|independent_raw|3.0|4.3873|4.7027|-7.189|
|multi_anchor|shared_normalized|1.0|0.7276|0.8744|-20.261|
|multi_anchor|shared_normalized|2.0|2.3444|2.6217|-11.830|
|multi_anchor|shared_normalized|3.0|4.3873|4.7182|-7.532|
|multi_anchor|shared_raw|1.0|0.7276|0.8785|-20.838|
|multi_anchor|shared_raw|2.0|2.3444|2.6246|-11.962|
|multi_anchor|shared_raw|3.0|4.3873|4.7038|-7.211|
|region|independent_raw|1.0|0.7276|0.8720|-19.919|
|region|independent_raw|2.0|2.3444|2.6225|-11.865|
|region|independent_raw|3.0|4.3873|4.7041|-7.220|
|region|shared_normalized|1.0|0.7276|0.8747|-20.304|
|region|shared_normalized|2.0|2.3444|2.6226|-11.870|
|region|shared_normalized|3.0|4.3873|4.7195|-7.561|
|region|shared_raw|1.0|0.7276|0.8788|-20.879|
|region|shared_raw|2.0|2.3444|2.6255|-12.002|
|region|shared_raw|3.0|4.3873|4.7051|-7.241|

### Offline future-environment assistance (not a prediction upper bound)

|Reference|Horizon (s)|Reference RMSE (m)|Future-assisted RMSE (m)|Improvement over reference (%)|
|---|---:|---:|---:|---:|
|K_gs,b|1.0|0.7222|0.8773|-21.572|
|K_gs,b|2.0|2.3475|2.6358|-12.300|
|K_gs,b|3.0|4.4267|4.7440|-7.171|
|matched_frozen_excluding_self|1.0|0.8782|0.8773|0.105|
|matched_frozen_excluding_self|2.0|2.6438|2.6358|0.301|
|matched_frozen_excluding_self|3.0|4.7708|4.7440|0.559|

### Recovery, scenarios, and insufficient data

There were 192 synthetic recovery runs, of which 192 succeeded.

The scenario table contains 405 rows, including 42 insufficient/unavailable rows, all retained.

Held-out profile ranges are not parameter confidence intervals, and the frequency of vertex solutions does not validate behavioral weights. Per-match results, paired block intervals, and inner normalization provenance are available in the CSV files.

## 5. What this iteration did not do

- The three Metrica matches have been used repeatedly. This is exploratory whole-match holdout, not confirmatory evidence.
- The strong baseline includes historical acceleration and a state-conditioned intercept; the target model uses only position, velocity, and anchors.
- Held-out profile errors are displayed but not used to select weights. Low sensitivity or vertex solutions are not evidence of psychological attention.
- Future-environment assistance reads future external positions. It is an offline reference, not predictive ability or a mathematical upper bound.
- Synthetic noise is a prespecified stress test, not supplier-error calibration. Metrica preprocessing is unknown.
- Time-block intervals describe within-match variation; the three outer training sets overlap. Scenarios are not screened for significance.
- The original investment gate and P5 remain unmet. No new model is enabled automatically; neither SkillCorner nor the nine reserved matches were used.
- No new high-capacity baseline, decay-kernel benchmark, or reinterpretation of anchor behavior was introduced.
- No human reviews were fabricated, no player scores were produced, and no new scientific gate was declared passed.

## 6. Next steps

First inspect per-match training-branch changes and agreement between synthetic recovery and actual profiles. Check the controls in the future-assistance definition before deciding whether another experiment is warranted. Previous failures remain on record.

![Training comparison](https://football-research-neon.vercel.app/api/football/evaluation/target-diagnostics/20260916-target-diagnostics-v1b/files/training_comparison.png)

![Environment comparison](https://football-research-neon.vercel.app/api/football/evaluation/target-diagnostics/20260916-target-diagnostics-v1b/files/environment_comparison.png)

![Profile ranges](https://football-research-neon.vercel.app/api/football/evaluation/target-diagnostics/20260916-target-diagnostics-v1b/files/profile_ranges.png)
