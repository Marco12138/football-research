# Temporal-response and off-ball eligibility diagnostics

## 0. Task

Compare only h and h²/2 temporal responses with shared coefficients. No constant-propulsion model was developed.

## 1. Formula

{{math:0}}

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

{{table:0}}

### Prespecified per-match description: quadratic versus linear at 3 seconds

{{table:1}}

### Off-ball eligibility audit (no fitting)

{{table:2}}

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
