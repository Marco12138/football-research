# Phase 2 Strong-Kinematic-Null Validation Protocol v1

> Status: frozen before implementation and before any new validation run  
> Date: 2026-09-07  
> Scope: Metrica and SkillCorner are fitted and reported separately  
> Primary question: does the spatial-interaction block improve one-second defender-position prediction beyond a learned, strictly causal, pure-kinematic null?

## 1. Frozen legacy claim

The existing result is retained under the name
`phase2_causal_rational_dv_legacy`. It reports Phase 2 against a causal
constant-velocity baseline. It does **not** identify how much of the reported
gain comes from damping, past acceleration, or spatial interactions.

No legacy artifact is overwritten. Its code and result hashes are recorded in
`docs/research-freeze/phase2-causal-rational-dv-legacy.json`.

## 2. Models

For defender (i), horizon (h), current position (x_i(t)), causal velocity
(v_i(t)), and causal past acceleration (a_i^{past}(t)), define the endpoint
residual relative to constant velocity as

\[
e_i(t,h)=x_i(t+h)-x_i(t)-h v_i(t).
\]

The learned pure-kinematic null is

\[
\hat e_i^{kin}(t,h)
=\beta_{v,r}\,h v_i(t)
+\beta_{a,r}\,\frac{h^2}{2}a_i^{past}(t),
\]

\[
\hat x_i^{kin}(t+h)
=x_i(t)+h v_i(t)+\hat e_i^{kin}(t,h),
\]

where (r) is a provider-documented or causally calibrated position group.
The primary coefficients are fitted by position group only. A global two-term
model is a sensitivity analysis. Defensive state is not used by the pure-
kinematic null because it depends on ball and match context.

The following named special cases are reported on the same rows:

- CV: \(\beta_v=0,\beta_a=0\).
- Damping-only: \(\beta_a=0\), with learned \(\beta_v\).
- Raw CA: \(\beta_v=0,\beta_a=1\).
- Shrunk CA: \(\beta_v=0\), with learned \(\beta_a\).
- General kinematic: both coefficients learned.

The interaction candidate is nested on the strongest learned kinematic null:

\[
\hat e_i^{full}(t,h)
=\hat e_i^{kin}(t,h)
+\sum_{k\in\mathcal I}\gamma_{k,r,s}X_{ik}(t,h),
\]

where \(\mathcal I\) excludes the damping term and contains only spatial
interaction terms. The current rational distance kernel is retained for this
primary test. Kernel-family selection is not part of the primary result.

All learned coefficients use training matches only. Ridge penalties and any
feature scaling are selected without reading the outer held-out match.

## 3. Data and causal corrections

### Metrica

- Three complete sample matches; leave one complete match out.
- Native timestamps and 25 Hz timing are retained.
- Anonymous position groups may use only a predeclared opening calibration
  interval. Calibration frames are excluded from model evaluation.
- Goal direction is determined from provider metadata where available, or from
  the opening calibration interval followed by the deterministic half-time
  side switch. Full-period medians are prohibited.

### SkillCorner

- Ten open matches; leave one complete match out.
- Native 10 Hz timing is retained.
- Each outer fold repeats distance-scale selection using that fold's training
  matches only. A scale selected from one fixed nine-match split must not be
  reused as ten-fold cross-validation evidence.
- Provider-detected endpoints and all-provider-position results remain separate
  quality strata.

### Future-invariance requirement

For every anchor at time (t), modifying tracking rows after (t) must not
change velocity, past acceleration, position group, goal direction, spatial
features, state, or the selected model parameters available at (t). Automated
tests must enforce this invariant.

## 4. Primary estimand and gates

The primary metric is held-out one-second endpoint RMSE in metres, calculated
on identical defender-frame rows:

\[
RMSE(M)=\sqrt{\frac{1}{N}\sum_{n=1}^N
\|\hat x_n^{M}(t+1)-x_n(t+1)\|_2^2}.
\]

Relative interaction improvement is

\[
\Delta_{int}
=\frac{RMSE(M_{kin})-RMSE(M_{full})}{RMSE(M_{kin})}.
\]

The claim "spatial interactions add held-out predictive information" passes
only when all applicable conditions hold:

| Gate | Frozen threshold |
| --- | --- |
| Metrica mean practical effect | mean \(\Delta_{int}\ge 1\%\) |
| Metrica direction | 3 of 3 held-out matches have \(\Delta_{int}>0\) |
| SkillCorner mean practical effect | mean \(\Delta_{int}\ge 1\%\) |
| SkillCorner direction | at least 7 of 10 held-out matches have \(\Delta_{int}>0\) |
| SkillCorner match uncertainty | match-level bootstrap 95% interval lower bound is greater than 0 |
| Permutation null | observed effect exceeds the 95th percentile of 1,000 null effects |
| Anchor thinning | strides 5 and 10 remain positive; stride 5 retains at least 50% of the full-rate effect |

Metrica's three match-level observations are not used to claim a population
confidence interval. Within-match time-block intervals are descriptive
stability evidence only.

## 5. Permutation and thinning controls

### Temporally misaligned environment null

Within each match and period, the complete attacking-team environment snapshot
is circularly shifted by a random offset of at least 20 seconds. This preserves
team shape, provider smoothness, and within-snapshot geometry while breaking
its temporal alignment with the defender response. The defender trajectory and
pure-kinematic features are unchanged.

For \(B=1000\) fixed-seed null replicates,

\[
p_{perm}=\frac{1+\sum_{b=1}^B
\mathbb 1[\Delta_b^{null}\ge\Delta^{observed}]}{B+1}.
\]

### Sampling robustness

Anchor thinning evaluates every 1st, 5th, and 10th eligible anchor while
retaining the same full historical input for causal velocity and acceleration.
Its retained-effect ratio is

\[
R_s=\frac{\Delta_{int}^{stride=s}}{\Delta_{int}^{stride=1}}.
\]

Full-stream decimation is reported separately as exploratory because it changes
the available information and cannot by itself identify supplier smoothing.

## 6. Mechanism diagnostics

These diagnostics do not replace the primary prediction gate:

1. Horizon scaling at \(h\in\{0.2,0.4,0.7,1.0,1.5,2.0\}\) seconds.
2. Tangential and normal residuals,
   \(e_{\parallel}=e\cdot\hat v\) and
   \(e_{\perp}=e\cdot[-\hat v_y,\hat v_x]^T\).
3. Training-fold feature condition number, pairwise correlations, vector cosine
   similarity, and drop-one refit increments.
4. Coefficients are not assigned a stable tactical meaning when the standardized
   design condition number exceeds 30. Values above 100 are labelled severe.
5. For terms that pass the identifiability gate, at least 70% of held-out folds
   must retain the same coefficient sign before sign stability is discussed.
6. A fixed-bin radial profile is evaluated before any parametric kernel family:
   \([0,2),[2,4),[4,6),[6,8),[8,10),[10,15),[15,20),[20,30),[30,\infty)\) metres.

## 7. Decision rules

- If the primary gate passes in both sources, the result supports a limited
  claim of additional short-horizon predictive information in these open-data
  sources.
- If only one source passes, the result is source-specific and cross-source
  replication fails.
- If the full model does not beat the strong kinematic null, the legacy CV
  result remains archived but the interaction-specific predictive claim fails.
- If permutation or causal-invariance tests fail, no predictive-interaction
  claim is released regardless of RMSE.
- Attribution graphics remain exploratory until both prediction and
  identifiability gates pass.
- No result is interpreted as player intention, coaching instruction, physical
  force, causal tactical effect, or a professional player rating.

## 8. Outputs fixed before execution

```text
outputs/strong_kinematic_null/model_comparison.csv
outputs/strong_kinematic_null/fold_parameters.csv
outputs/strong_kinematic_null/horizon_scaling.csv
outputs/strong_kinematic_null/residual_components.csv
outputs/strong_kinematic_null/collinearity.csv
outputs/strong_kinematic_null/permutation.csv
outputs/strong_kinematic_null/thinning.csv
outputs/strong_kinematic_null/radial_profile.csv
outputs/strong_kinematic_null/summary.json
docs/strong-kinematic-null-results.md
```

Parametric softened, exponential, Gaussian, and rational kernel comparison is
deferred until this protocol has been executed and reported.
