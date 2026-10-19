# Target-dynamics diagnostics: exploratory results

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

{{table:0}}

### Offline future-environment assistance (not a prediction upper bound)

{{table:1}}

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
