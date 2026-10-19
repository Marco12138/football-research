# Focused research diagnostics: directions, reconstruction, and player cases

## 0. Summary

Run `20260914-diagnostics-v1a`. Source-separated whole-match holdout on 3 Metrica and 10 SkillCorner matches adds directional MSE, masked reconstruction, causal-preprocessing sensitivity, and prespecified cases. Phase 2, the primary RMSE metric, and old gates remain unchanged.

## 1. Mathematical models and diagnostics

The existing strong baseline and interaction model are retained:

{{math:0}}

In A, interaction coefficients fit the training residuals of K_g. C first fits state-conditioned K_gs and then its training residuals; old coefficients cannot be mixed in. C is an exploratory specification diagnostic, not the frozen primary configuration. No separate longitudinal/lateral coefficient sets are added.

Axes are fixed to the pitch, not tangent/normal to instantaneous velocity: s=sign(goal_x-52.5), R=diag(s,s), point q=R(x-[52.5,34]), vector u'=Ru. Positive x runs along the pitch toward the defending team's own goal; positive y is the orthogonal direction, a positive 90-degree turn in native array coordinates. R-transpose times R equals I, preserving norms. Game 3 prioritizes first-half EPTS direction and checks agreement with causal calibration. Other games reuse opening calibration; calibration frames are excluded from evaluation and unknown directions are not guessed.

{{math:1}}

{{math:2}}

MSE and absolute improvement have units m²; bias/RMSE have units m. Directional contributions may be negative; zero denominators are missing. MSE improvement and RMSE improvement are distinct, and directional RMSEs cannot be added. Both model arms and both preprocessing variants use identical row hashes.

The smoothing spline minimizes, coordinate by coordinate:

{{math:3}}

Time is centered but not rescaled; first/second derivatives retain m/s and m/s². Linear/cubic/smoothing methods are two-sided retrospective reconstruction; causal_local uses only history before a gap. Lambda candidates 0.01/1 and local-history windows 0.4/1s are selected by masked-position loss on outer-training matches. Test coordinates are not smoothed or clipped. Real-data derivatives are only local-quadratic references from complete supplier trajectories. Synthetic linear/constant-acceleration/sinusoidal trajectories are reported separately, with noise SD fixed at 0 and 0.05m.

No attribution-identifiability claim is added. Components are displacement corrections associated with existing ridge coefficients; collinearity prevents interpretation as true psychological motives.

## 2. Data, freezes, and splits

- Active A protocol freeze: `a044a540ca5d5df86ad242dc2bc308538c3ca096`, 2026-09-07T02:20:07+08:00. The September 12 C protocol remained awaiting freeze. Additive v1/v1a do not overwrite either.
- Primary horizon 1.0s; Metrica native 25Hz, SkillCorner 10Hz. Games 1/2 provide seconds; Game 3 time is converted from native frame IDs and metadata frame rate. Horizon checks excluded no rows, which does not imply complete coordinates.
- Common valid evaluation sample: 450168 player-origins. Independent units are 3 Metrica and 10 SkillCorner matches, not hundreds of thousands of independent observations.
- Archived training-selected scale is index2 in every outer fold. Training IDs and unseen-holdout flags are verified before reuse; ridge penalty 10. Both preprocessing variants are refitted in training folds.
- Supplier smoothing is unknown; secondary smoothing may change the specification. Missing Metrica detection flags remain unknown. SkillCorner is_detected and provider reconstruction are recorded separately: 22 coordinates do not mean 22 detections.
- `raw_input_audit.json` audits raw files; `data_audit.json` audits adapted matrices. Original hashes are retained without duplicating large tracking files.
- Within each fold, 2000 resamples use 10-second blocks split by half, moving all same-frame players together. Intervals describe within-match stability and exclude supplier systematic error; three Metrica matches do not justify population confidence intervals over matches.

## 3. Engineering and interfaces

Independent mathematical modules: `analytics/football_analytics/research_diagnostics.py` and `reconstruction_diagnostics.py`. Real-data runner: `scripts/run_research_diagnostics.py`; raw-input audit: `scripts/audit_diagnostic_inputs.py`. Three result sections and a case viewer are appended to the research page without rebuilding match pages.

The `/api/football/research-diagnostics` prefix lists runs, reads results/cases (blinded by default), saves reviews, and downloads allowlisted CSV/PNG files. The run UUID is analysis_id, revision=1; case_id binds source/match/stable identity/half/time. ModelFeedbackRecord and AnalysisRepository are reused, adding fields to existing JSON without database migration.

Initial reviews hide model names, components, scores, and extreme-group membership. Case order is independent of sampling group. The server rejects unblinding before the reviewer's initial submission; that submission cannot be overwritten. Supervisor numbers identify a local workflow, not authenticated people; no genuine double-blind study has been completed.

## 4. Results and boundaries

### 4.1 Prior question and criteria

This iteration asks along which fixed direction the increment appears and whether preprocessing shifts the answer. It does not test a new pass threshold. Existing RMSE gates remain; MSE decomposition, readable cases, and smoother charts cannot clear them. v1a is an execution supplement written after v1 results were visible, not retrospective confirmation.

### 4.2 A, per-match holdout (rates are fractions, not percentage strings)

{{table:0}}

### 4.3 Source-separated equal-fold means and preprocessing sensitivity

Matches have equal weight and sources are not pooled. Longitudinal_share is the ratio of fold-mean absolute directional gains, not a causal share of influence.

{{table:1}}

Under original 0.2s processing, A's longitudinal contribution is approximately 71% for Metrica and 68% for SkillCorner. This decomposes pitch-axis error, not acceleration/deceleration versus turning, and does not mean that the ball matters more than players. Relative gains are slightly larger with the 0.4s window, but absolute RMSE is worse in both arms, so this cannot justify upgrading the algorithm. C is only an exploratory comparison with matched-residual refitting.

`directional_errors.csv` also contains states, position groups, signed bias, and intervals, including insufficient records. State names refer only to existing longitudinal ball bands and transition-window rules, not human-confirmed pressing.

### 4.4 Reconstruction under identical masks

There are 312 fixed gaps, 4 methods, and 1248 held-out method records. As on the webpage, the table takes the square root of equally averaged episode MSE, not the direct mean of episode RMSE. Comparisons share source and masks. There are 0 failed records among selected episodes. Eligibility restricts the population; this cannot establish that arbitrary missing episodes are reconstructable.

{{table:2}}

The interpolating cubic spline has small errors, meaning that it closely reproduces masked coordinates in these supplier-processed trajectories, not that it recovers true body positions. Two-sided reconstruction uses future endpoints and cannot be deployed as causal prediction input. Penalized smoothing lowers some derivative-reference errors but does not thereby prove greater accuracy against real acceleration.

### 4.5 Individual-player cases and supervisor review

Each source plans 8 state-stratified random representative cases plus 2 largest/2 smallest extreme diagnostics, giving 24 actual cases, all awaiting review at generation. A fixed four-second episode requires at least 3 origins. Extremes are ranked by mean paired squared improvement over the episode, excluding overlaps and over-quota matches; they are not lucky single frames. Eligibility pools, masks, and representative manifests were hashed before prediction. Extreme selection is explicitly outcome-driven.

{{table:3}}

The eight primary/secondary categories are in the review template and protocol. Without genuine reviews, agreement and kappa remain missing. With sufficient genuine paired reviews, kappa=(P_o-P_e)/(1-P_e), P_e=sum_c p_1c p_2c; small samples and category base rates remain limitations. Automated saves in a test database are not research evidence.

## 5. What this iteration did not do

- No change to Phase 2's six components, primary metric, default model, or old pass thresholds. C awaited freeze; strict environment permutation, new nine-match replication, and a new kernel were not run.
- Only the 1s prediction horizon and 0.2/0.4/1s masked gaps were evaluated, not multihorizon model selection. The 0.4s history window is a fixed sensitivity check, not an optimized window.
- No independent optical ground truth or supplier smoothing kernel is available. Native-data derivatives are references only; missing Metrica detection flags are not filled with true.
- Genuine dual-supervisor review, authentication, and adversarial blinding security are incomplete. Explanations of successes/failures remain unverified and are not autofilled.
- No new matching algorithm, anonymous 360 trajectory completion, database migration, public deployment, or replacement of the existing 8012 service was performed in this historical run.

## 6. Next steps and reproduction

Ask two supervisors to complete 24 independent initial reviews, checking whether negative cases point more to states/anchors or trajectory processing. Then use the strict permutation protocol to decide next steps. Plausible-looking cases do not establish interaction efficacy.

{{code:0}}

New run IDs cannot overwrite existing runs. Source/code/parameter/sampling hashes are in the manifest; protocol supplement and execution verification are in `verification.json` in the same directory. Raw data remain in data/downloads; large raw files are not uploaded.

Sources: [Metrica](https://github.com/metrica-sports/sample-data), [SkillCorner](https://github.com/SkillCorner/opendata). The smoothing objective uses the [official SciPy implementation](https://docs.scipy.org/doc/scipy/reference/generated/scipy.interpolate.make_smoothing_spline.html).
