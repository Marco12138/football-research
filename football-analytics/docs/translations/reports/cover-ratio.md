# S1 review design and S2 cover-point ratio

## 0. Task

Learn only the cover-point ratio and test its additional held-out value relative to fixed 0.62. Human review remains pending.

## 1. Mathematical model

{{math:0}}

{{math:1}}

Lambda candidates: 0.30/0.45/0.62/0.75/0.90. Only goal_side changes; the other four features remain elementwise unchanged. Reproduction tolerances for 0.62 features and fixed-arm old predictions are 1e-12/1e-9.

## 2. Data and freezes

Three Metrica matches, 95428 common origins, 25Hz metric coordinates, whole-match holdout. Protocol commit `f105fb74e315a83563d61012f965a4508e0ab486`; sampling commit `5ea905985405637b99f37b19a5a1238370bcc55e`.

The outer fold trains on two matches; inner whole-match validation selects lambda. Every training set generates residuals through half cross-fitting. If inner training has only one match, its two halves are used; the validation match cannot be borrowed.

The strong baseline and correction scaling/fallback are refitted. Selection minimizes equal-match validation MSE at 3 seconds, with deterministic ties favoring 0.62. Supplier smoothing is unknown.

## 3. Implementation

New cover_ratio and review_srs modules reuse data loading, the strong baseline, state fallback, and initial-review storage. Original model functions were not modified.

## 4. Criteria and results

Results are Metrica whole-match holdout, not training scores. The primary comparison is learned ratio versus fixed 0.62. Intervals from 2000 resamples of 10-second blocks describe only within-match differences.

Prespecified engineering recommendation: mean improvement at 3 seconds at least 0.5%, all three folds positive, and no one-second fold worse by more than 1%. Even passage still requires the S1 human gate and a separate S5 protocol; it is not scientific passage.

This engineering condition was not met.

{{table:0}}

### Parameters selected on training data

- Holding out sample-game-1, training on sample-game-2+sample-game-3 selects lambda=0.45.
- Holding out sample-game-2, training on sample-game-1+sample-game-3 selects lambda=0.75.
- Holding out sample-game-3, training on sample-game-1+sample-game-2 selects lambda=0.45.

![Cover-point ratio diagnostic](https://football-research-neon.vercel.app/api/football/evaluation/residual-diagnostics/20260921-cover-ratio-v1/files/cover_ratio.png)

### S1 checks without human labels

Stability and mutual-nearest status describe geometric rules, not human validity.

- Metrica sample-game-1: 588 episodes; the origin opponent is retained in 50.45% of all block frames; mutual-nearest rate 91.16%.
- Metrica sample-game-2: 578 episodes; retention 49.40%; mutual-nearest rate 90.14%.
- Metrica sample-game-3: 720 episodes; retention 52.60%; mutual-nearest rate 92.08%.

Full SkillCorner per-match/detected-subset/failure results are in `engagement_summary.csv`, not pooled with Metrica.

The new 90-case sample overlaps the old 60-case sample in 3 cases. No genuine human judgments exist; all human statistics are pending.

The primary proportion uses finite-population one-sided 95% bounds: lower bound at least 70% permits progression; upper bound below 70% requires definition revision; otherwise evidence is insufficient.

## 5. What this iteration did not do

- The three Metrica matches have been repeatedly studied; this is exploratory holdout, not a confirmatory finding.
- K_gs,b and half-cross-fitted residuals are fixed. Only training-side selection of the cover-point ratio changes.
- SkillCorner checks on-ball pressure-label agreement, not off-ball matchups or true tactical intent.
- Ninety cases and 120 preallocated judgments await supervisors. The old 60 cases and old thresholds were not overwritten.
- There is no synchronized video or authenticated identity. Overlap with previously public cases and the GitHub manifest limits blinding guarantees.
- Finite-population intervals apply only to the 1886-episode pool and preallocated-reviewer rule; 30 repeated judgments are for agreement only.
- Direction mixing, cross-source temporal-response fitting, M2, P2/P3/P5, and nine-match confirmation were not run. The default model and scientific gates remain unchanged.

## 6. Next steps

Complete genuine supervisor review and acceptance of cloud-storage capabilities, then use all negative and positive results to decide whether to freeze S3 separately. Failure of training-side selection to improve performance does not prove 0.62 optimal.
