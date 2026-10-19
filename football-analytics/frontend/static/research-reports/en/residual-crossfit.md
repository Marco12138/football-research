# Residual cross-fitting and off-ball review

> English translation of a frozen historical report, not a new experiment or a change to its gate. Dates, pending reviews, and pass/fail statements describe the original run. No new validation, model fitting, or private review records are included.
> [Original Chinese report](https://football-research-neon.vercel.app/api/football/research/reports/residual-crossfit?lang=zh-CN). Source SHA-256: `601dbf7a09f9791d47549f9023cc494f9dd5a793517d2b8bc4375064e62a8b89`. Translation release: `2026-10-19`.

## 0. Task

Diagnose the sensitivity of correction gains to residual training, and deliver a frozen blinded-review manifest.

## 1. Model and formulas

\[\widehat{x}(h)=K_{gs,b}(h)+g(h)\sum_k\theta_kF_k(t_0),\quad g(h)\in\{h,h^2/2\}.\]

\[r_i^{\mathrm{OOF}}=y_i-K_{-b(i)}(z_i).\]

The outer baseline always trains on two matches. Inner procedures change only the source of residuals used to fit corrections. Per-horizon references fit the same five features separately.

\[\cos\phi_i={c_1(i)^Tc_3(i)\over\|c_1(i)\|\|c_3(i)\|},\quad \|c_h\|\ge0.01\mathrm m.\]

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

|Residual method|Correction|Horizon (s)|Baseline RMSE (m)|Candidate RMSE (m)|Improvement over K (%)|Positive folds|
|---|---|---:|---:|---:|---:|---:|
|in_sample|linear|1|0.727628|0.737074|-1.2903|0/3|
|in_sample|linear|2|2.344432|2.329516|0.6443|3/3|
|in_sample|linear|3|4.387268|4.340898|1.0619|3/3|
|in_sample|per_horizon|1|0.727628|0.724658|0.4139|3/3|
|in_sample|per_horizon|2|2.344432|2.327178|0.7422|3/3|
|in_sample|per_horizon|3|4.387268|4.340764|1.0660|3/3|
|in_sample|quadratic|1|0.727628|0.724805|0.3939|3/3|
|in_sample|quadratic|2|2.344432|2.326917|0.7534|3/3|
|in_sample|quadratic|3|4.387268|4.341019|1.0602|3/3|
|leave_half_out|linear|1|0.727628|0.737238|-1.3129|0/3|
|leave_half_out|linear|2|2.344432|2.329632|0.6394|3/3|
|leave_half_out|linear|3|4.387268|4.340923|1.0613|3/3|
|leave_half_out|per_horizon|1|0.727628|0.724671|0.4120|3/3|
|leave_half_out|per_horizon|2|2.344432|2.327223|0.7402|3/3|
|leave_half_out|per_horizon|3|4.387268|4.340859|1.0638|3/3|
|leave_half_out|quadratic|1|0.727628|0.724821|0.3917|3/3|
|leave_half_out|quadratic|2|2.344432|2.326963|0.7514|3/3|
|leave_half_out|quadratic|3|4.387268|4.341111|1.0580|3/3|
|leave_match_out|linear|1|0.727628|0.737430|-1.3401|0/3|
|leave_match_out|linear|2|2.344432|2.329917|0.6267|3/3|
|leave_match_out|linear|3|4.387268|4.341263|1.0532|3/3|
|leave_match_out|per_horizon|1|0.727628|0.724712|0.4066|3/3|
|leave_match_out|per_horizon|2|2.344432|2.327402|0.7324|3/3|
|leave_match_out|per_horizon|3|4.387268|4.341317|1.0528|3/3|
|leave_match_out|quadratic|1|0.727628|0.724867|0.3852|3/3|
|leave_match_out|quadratic|2|2.344432|2.327160|0.7426|3/3|
|leave_match_out|quadratic|3|4.387268|4.341554|1.0474|3/3|

### Prespecified primary description: half-out quadratic versus in-sample quadratic, 3 seconds

|Held-out match|Reference (m)|Candidate (m)|Improvement (%)|Paired delta-RMSE interval (m)|
|---|---:|---:|---:|---|
|sample-game-1|4.212280|4.212199|0.0019|[-0.000151, 0.000312]|
|sample-game-2|4.230839|4.231243|-0.0095|[-0.000623, -0.000189]|
|sample-game-3|4.579939|4.579892|0.0010|[-0.000118, 0.000209]|

### Separate specification for old E

|Residual method|Improvement over K (%)|Positive folds|
|---|---:|---:|
|in_sample|0.4107|3/3|
|leave_half_out|0.4074|3/3|
|leave_match_out|0.3875|3/3|

![Residual comparison](https://football-research-neon.vercel.app/api/football/evaluation/residual-diagnostics/20260919-residual-crossfit-v1/files/residual_comparison.png)

![Correction directions](https://football-research-neon.vercel.app/api/football/evaluation/residual-diagnostics/20260919-residual-crossfit-v1/files/correction_alignment.png)

### Human review

The 23,949 eligible origins yield 1886 deduplicated six-second review-pool entries. Sixty cases are frozen: 40 single-candidate and 20 multiple-candidate, with no replacements across strata.

Two reviewers independently choose an opponent and check possession labels. Algorithm choices are revealed only after saving. Initial reviews cannot be overwritten; the old 24 cases are not pooled. There are no genuine human opinions yet, so conclusions await review.

\[\widehat p=\sum_s{N_s\over N}\overline Y_s,\quad Y=1[\text{clear, same opponent, possession supported}].\]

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
