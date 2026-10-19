# Residual cross-fitting and off-ball review

## 0. Task

Diagnose the sensitivity of correction gains to residual training, and deliver a frozen blinded-review manifest.

## 1. Model and formulas

{{math:0}}

{{math:1}}

The outer baseline always trains on two matches. Inner procedures change only the source of residuals used to fit corrections. Per-horizon references fit the same five features separately.

{{math:2}}

Compare actual displacement vectors rather than differently scaled coefficients. Exclusion rates and failed cells are retained in full.

## 2. Data and freezes

Protocol commit `b31aea4bd72916b33b94d6c895813f834c345bc3` and sampling commit `405de918f7a32a02e98a4cd582ece968bd07dccd` both preceded new fitting.

Native Metrica 25Hz, three-match leave-one-match-out, and 95,428 common origins. Source, old-model, code, and output hashes are in the manifest.

Same-frame players are resampled together in paired 10-second blocks, 2000 times, separately by half. Intervals are not population intervals for professional football.

The original baseline, old shared linear/quadratic arms, and old E are checked for elementwise reproduction. Old E separately restores its original valid one-second sample.

## 3. Implementation

A separate diagnostic module and runner reuse K_gs,b, causal features, and feedback storage. Existing prediction endpoints, model defaults, and old artifacts are unchanged.

## 4. Held-out results

All results below are equal-fold means from three-match Metrica whole-match holdout, not training performance. All per-match/state intervals are in `evaluation.csv`.

{{table:0}}

### Prespecified primary description: half-out quadratic versus in-sample quadratic, 3 seconds

{{table:1}}

### Separate specification for old E

{{table:2}}

![Residual comparison](https://football-research-neon.vercel.app/api/football/evaluation/residual-diagnostics/20260919-residual-crossfit-v1/files/residual_comparison.png)

![Correction directions](https://football-research-neon.vercel.app/api/football/evaluation/residual-diagnostics/20260919-residual-crossfit-v1/files/correction_alignment.png)

### Human review

The 23,949 eligible origins yield 1886 deduplicated six-second review-pool entries. Sixty cases are frozen: 40 single-candidate and 20 multiple-candidate, with no replacements across strata.

Two reviewers independently choose an opponent and check possession labels. Algorithm choices are revealed only after saving. Initial reviews cannot be overwritten; the old 24 cases are not pooled. There are no genuine human opinions yet, so conclusions await review.

{{math:3}}

After complete dual review, combine stratified finite-population hypergeometric intervals with Bonferroni simultaneous coverage. Do not use a pooled Wilson interval over 60 cases.

Engineering progression requires both reviewers' lower bounds to be at least 70%. Failure does not automatically prove the proxy invalid and does not change the scientific gate.

## 5. What this iteration did not do

- Only exploratory whole-match holdout on three Metrica matches; neither SkillCorner nor the nine reserved matches were used.
- Inner half cross-fitting adds no independent matches. Inner whole-match cross-fitting leaves one training match; the difference in training size is part of the sensitivity analysis.
- In-sample residuals for a correction model are not equivalent to test leakage. This tests residual-distribution and inner-grouping sensitivity.
- Old E retains its one-second valid sample and per-row weights. Shared responses use common 1/2/3-second samples and equal-match weights; the tables are not the same specification.
- Agreement of correction vectors across three horizons does not prove constant physical action; no post-hoc exponent p is fitted.
- Off-ball review represents only the 1,886 deduplicated review episodes, not the original 23,949 origins or real tactical instructions.
- There is no synchronized video; supplier smoothing is unknown. The first review hides the algorithm's answer, but reviewer numbers are not identity authentication.
- Support rates, intervals, inter-reviewer agreement, and the engineering progression gate remain pending until genuine reviews exist.
- No lambda/beta grid, constant-propulsion M2, kernel changes, or default tuning was developed. P2 was not frozen and P5 strict permutation was not completed.

## 6. Next steps

Complete genuine independent review before deciding whether to revise the matchup proxy. Cross-fitting and direction diagnostics remain exploratory records, not selectively relabeled confirmatory evidence.

Horizon curvature g²/sum(g²) is only simplified design leverage; it does not imply that both responses must tie at 3 seconds.
