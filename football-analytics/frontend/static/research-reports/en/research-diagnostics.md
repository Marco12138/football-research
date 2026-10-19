# Focused research diagnostics: directions, reconstruction, and player cases

> English translation of a frozen historical report, not a new experiment or a change to its gate. Dates, pending reviews, and pass/fail statements describe the original run. No new validation, model fitting, or private review records are included.
> [Original Chinese report](https://football-research-neon.vercel.app/api/football/research/reports/research-diagnostics?lang=zh-CN). Source SHA-256: `83300f3e2c21989e5cc08673dee28b2876aea5b75b368eb417b18c5d170959a2`. Translation release: `2026-10-19`.

## 0. Summary

Run `20260914-diagnostics-v1a`. Source-separated whole-match holdout on 3 Metrica and 10 SkillCorner matches adds directional MSE, masked reconstruction, causal-preprocessing sensitivity, and prespecified cases. Phase 2, the primary RMSE metric, and old gates remain unchanged.

## 1. Mathematical models and diagnostics

The existing strong baseline and interaction model are retained:

\[
\hat{\mathbf x}^{K_g}=\mathbf x+h\mathbf v+\beta_{v,g}h\mathbf v+\beta_{a,g}\frac{h^2}{2}\mathbf a_{past},\qquad
\hat{\mathbf x}^{full}=\hat{\mathbf x}^{K_g}+\sum_k\gamma_{k,g,s}\mathbf X_k.
\]

In A, interaction coefficients fit the training residuals of K_g. C first fits state-conditioned K_gs and then its training residuals; old coefficients cannot be mixed in. C is an exploratory specification diagnostic, not the frozen primary configuration. No separate longitudinal/lateral coefficient sets are added.

Axes are fixed to the pitch, not tangent/normal to instantaneous velocity: s=sign(goal_x-52.5), R=diag(s,s), point q=R(x-[52.5,34]), vector u'=Ru. Positive x runs along the pitch toward the defending team's own goal; positive y is the orthogonal direction, a positive 90-degree turn in native array coordinates. R-transpose times R equals I, preserving norms. Game 3 prioritizes first-half EPTS direction and checks agreement with causal calibration. Other games reuse opening calibration; calibration frames are excluded from evaluation and unknown directions are not guessed.

\[
\mathbf e=\hat{\mathbf x}-\mathbf x_{true},\quad
MSE_x=\frac1N\sum_i e_{ix}^2,\quad MSE_y=\frac1N\sum_i e_{iy}^2,\quad MSE_{2D}=MSE_x+MSE_y.
\]

\[
d_{ik}=e_{K,ik}^2-e_{full,ik}^2,\quad \Delta_{2D}=\bar d_x+\bar d_y,\quad c_x=\bar d_x/\Delta_{2D},\quad RMSE_{2D}=\sqrt{MSE_{2D}}.
\]

MSE and absolute improvement have units m²; bias/RMSE have units m. Directional contributions may be negative; zero denominators are missing. MSE improvement and RMSE improvement are distinct, and directional RMSEs cannot be added. Both model arms and both preprocessing variants use identical row hashes.

The smoothing spline minimizes, coordinate by coordinate:

\[
\min_f\sum_j w_j[z_j-f(t_j)]^2+\lambda\int[f''(t)]^2dt.
\]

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

|source|match_id|sample_count|baseline_rmse_2d|candidate_rmse_2d|gain_mse_x|gain_mse_y|gain_rmse_rate|
|---|---|---|---|---|---|---|---|
|Metrica|sample-game-1|28313|0.688431|0.677401|0.012404|0.002661|0.016022|
|Metrica|sample-game-2|28775|0.742601|0.734222|0.008471|0.003903|0.011283|
|Metrica|sample-game-3|38340|0.773986|0.769115|0.003896|0.003621|0.006293|
|SkillCorner|1886347|36820|0.741253|0.733539|0.007525|0.003852|0.010407|
|SkillCorner|1899585|33730|0.770056|0.762502|0.008713|0.002863|0.009809|
|SkillCorner|1925299|39450|0.678545|0.670766|0.006374|0.004123|0.011465|
|SkillCorner|1953632|36040|0.745352|0.741621|0.002246|0.003302|0.005006|
|SkillCorner|1996435|35910|0.738768|0.730410|0.009505|0.002775|0.011314|
|SkillCorner|2006229|36440|0.737499|0.732633|0.003991|0.003161|0.006597|
|SkillCorner|2011166|31200|0.777591|0.771014|0.006897|0.003289|0.008459|
|SkillCorner|2013725|36530|0.777859|0.771567|0.006750|0.002999|0.008089|
|SkillCorner|2015213|37190|0.761450|0.753885|0.007811|0.003653|0.009935|
|SkillCorner|2017461|31430|0.782285|0.772913|0.011141|0.003434|0.011980|

### 4.3 Source-separated equal-fold means and preprocessing sensitivity

Matches have equal weight and sources are not pooled. Longitudinal_share is the ratio of fold-mean absolute directional gains, not a causal share of influence.

|source|comparison|preprocessing|baseline_rmse_2d|candidate_rmse_2d|gain_rmse_rate|gain_mse_x|gain_mse_y|longitudinal_share|
|---|---|---|---|---|---|---|---|---|
|Metrica|A|causal_0.4s|0.827320|0.817248|0.012327|0.011464|0.004909|0.700154|
|Metrica|A|original_0.2s|0.735006|0.726913|0.011200|0.008257|0.003395|0.708626|
|Metrica|C_exploratory|causal_0.4s|0.824422|0.814653|0.011992|0.010327|0.005514|0.651939|
|Metrica|C_exploratory|original_0.2s|0.732450|0.724579|0.010922|0.007453|0.003852|0.659269|
|SkillCorner|A|causal_0.4s|0.858222|0.849497|0.010175|0.010227|0.004677|0.686211|
|SkillCorner|A|original_0.2s|0.751066|0.744085|0.009306|0.007095|0.003345|0.679598|
|SkillCorner|C_exploratory|causal_0.4s|0.854724|0.846301|0.009864|0.009768|0.004565|0.681500|
|SkillCorner|C_exploratory|original_0.2s|0.748115|0.741412|0.008972|0.006711|0.003275|0.672010|

Under original 0.2s processing, A's longitudinal contribution is approximately 71% for Metrica and 68% for SkillCorner. This decomposes pitch-axis error, not acceleration/deceleration versus turning, and does not mean that the ball matters more than players. Relative gains are slightly larger with the 0.4s window, but absolute RMSE is worse in both arms, so this cannot justify upgrading the algorithm. C is only an exploratory comparison with matched-residual refitting.

`directional_errors.csv` also contains states, position groups, signed bias, and intervals, including insufficient records. State names refer only to existing longitudinal ball bands and transition-window rules, not human-confirmed pressing.

### 4.4 Reconstruction under identical masks

There are 312 fixed gaps, 4 methods, and 1248 held-out method records. As on the webpage, the table takes the square root of equally averaged episode MSE, not the direct mean of episode RMSE. Comparisons share source and masks. There are 0 failed records among selected episodes. Eligibility restricts the population; this cannot establish that arbitrary missing episodes are reconstructable.

|Source|Method|Gap (s)|Episodes|Failures|Root equal-episode MSE (m)|Velocity-reference error (m/s)|Acceleration-reference error (m/s²)|
|---|---|---|---|---|---|---|---|
|Metrica|causal_local|0.2|24|0|0.244766|0.524828|1.618517|
|Metrica|causal_local|0.4|24|0|0.471125|0.684174|1.689354|
|Metrica|causal_local|1.0|24|0|1.415932|1.221996|1.871325|
|Metrica|cubic|0.2|24|0|0.005151|0.060759|0.923940|
|Metrica|cubic|0.4|24|0|0.010731|0.054809|0.662255|
|Metrica|cubic|1.0|24|0|0.036581|0.087159|0.676671|
|Metrica|linear|0.2|24|0|0.010964|0.096360|1.623034|
|Metrica|linear|0.4|24|0|0.030726|0.151244|1.503460|
|Metrica|linear|1.0|24|0|0.150286|0.332198|1.491423|
|Metrica|smoothing|0.2|24|0|0.020483|0.058947|0.560867|
|Metrica|smoothing|0.4|24|0|0.019679|0.063546|0.575557|
|Metrica|smoothing|1.0|24|0|0.089199|0.136306|0.743138|
|SkillCorner|causal_local|0.2|80|0|0.023973|0.174430|0.845867|
|SkillCorner|causal_local|0.4|80|0|0.058803|0.280066|1.041076|
|SkillCorner|causal_local|1.0|80|0|0.326064|0.746275|1.521762|
|SkillCorner|cubic|0.2|80|0|0.006868|0.031769|0.333360|
|SkillCorner|cubic|0.4|80|0|0.009482|0.034713|0.375458|
|SkillCorner|cubic|1.0|80|0|0.025156|0.061207|0.383254|
|SkillCorner|linear|0.2|80|0|0.019794|0.076389|1.510867|
|SkillCorner|linear|0.4|80|0|0.047608|0.161664|1.495190|
|SkillCorner|linear|1.0|80|0|0.192274|0.394554|1.518322|
|SkillCorner|smoothing|0.2|80|0|0.013832|0.019897|0.282024|
|SkillCorner|smoothing|0.4|80|0|0.021430|0.030431|0.324424|
|SkillCorner|smoothing|1.0|80|0|0.063272|0.097475|0.446787|

The interpolating cubic spline has small errors, meaning that it closely reproduces masked coordinates in these supplier-processed trajectories, not that it recovers true body positions. Two-sided reconstruction uses future endpoints and cannot be deployed as causal prediction input. Penalized smoothing lowers some derivative-reference errors but does not thereby prove greater accuracy against real acceleration.

### 4.5 Individual-player cases and supervisor review

Each source plans 8 state-stratified random representative cases plus 2 largest/2 smallest extreme diagnostics, giving 24 actual cases, all awaiting review at generation. A fixed four-second episode requires at least 3 origins. Extremes are ranked by mean paired squared improvement over the episode, excluding overlaps and over-quota matches; they are not lucky single frames. Eligibility pools, masks, and representative manifests were hashed before prediction. Extreme selection is explicitly outcome-driven.

|source|match_id|player_id|period|start_time|sampling_group|case_id|
|---|---|---|---|---|---|---|
|Metrica|sample-game-3|Away-Player26|2|3628.0|representative|7c658847438868db16fb|
|Metrica|sample-game-2|Home-10|1|2516.0|representative|bec52ee762a5945e7af6|
|Metrica|sample-game-1|Home-5|1|952.0|representative|9f35881457bb3bc69f6d|
|Metrica|sample-game-1|Home-7|2|4552.0|representative|0ca2967e0452d27975c5|
|Metrica|sample-game-2|Away-15|1|900.0|representative|fbcf7613fd6633cbc679|
|Metrica|sample-game-2|Away-23|1|648.0|representative|6b9ce3159ac8c89eb0bc|
|Metrica|sample-game-3|Home-Player8|1|1056.0|representative|a240307ec89a43b2b372|
|Metrica|sample-game-1|Away-15|2|3948.0|representative|b3c25af6151153ea136e|
|SkillCorner|2011166|50977|1|156.0|representative|dfe992a06d5cecbfa329|
|SkillCorner|1886347|38673|1|656.0|representative|a0e1794eee01829d9f47|
|SkillCorner|1886347|33697|1|2408.0|representative|6247984b0932eef0b446|
|SkillCorner|1886347|51649|1|2168.0|representative|ed899653d9bff17a9c3c|
|SkillCorner|2017461|14736|1|884.0|representative|485866427df33986abf7|
|SkillCorner|1925299|560989|1|1220.0|representative|22c4b63c9ae34473306b|
|SkillCorner|1925299|560987|1|880.0|representative|b8c27cf043c597127bb0|
|SkillCorner|1899585|799092|2|3080.0|representative|3c5b0322d0bf30122dd6|
|Metrica|sample-game-2|Home-7|2|3020.0|largest|c756eeb36ab9bf006e16|
|Metrica|sample-game-2|Home-8|1|2668.0|smallest|f09d09425b2cb8c6979a|
|Metrica|sample-game-1|Home-10|1|1736.0|largest|51edfe533901f4a7e0d3|
|Metrica|sample-game-1|Home-8|1|1408.0|smallest|ace36be3f6c59513adc2|
|SkillCorner|1953632|51668|2|3164.0|largest|1b793aa67ed612a18b6b|
|SkillCorner|1996435|18573|2|3680.0|smallest|4de3cc21710a463f9616|
|SkillCorner|2015213|957737|2|5560.0|largest|9d6c91321802c3dda17d|
|SkillCorner|1953632|34423|2|3940.0|smallest|844053a16fdf8b3e2efe|

The eight primary/secondary categories are in the review template and protocol. Without genuine reviews, agreement and kappa remain missing. With sufficient genuine paired reviews, kappa=(P_o-P_e)/(1-P_e), P_e=sum_c p_1c p_2c; small samples and category base rates remain limitations. Automated saves in a test database are not research evidence.

## 5. What this iteration did not do

- No change to Phase 2's six components, primary metric, default model, or old pass thresholds. C awaited freeze; strict environment permutation, new nine-match replication, and a new kernel were not run.
- Only the 1s prediction horizon and 0.2/0.4/1s masked gaps were evaluated, not multihorizon model selection. The 0.4s history window is a fixed sensitivity check, not an optimized window.
- No independent optical ground truth or supplier smoothing kernel is available. Native-data derivatives are references only; missing Metrica detection flags are not filled with true.
- Genuine dual-supervisor review, authentication, and adversarial blinding security are incomplete. Explanations of successes/failures remain unverified and are not autofilled.
- No new matching algorithm, anonymous 360 trajectory completion, database migration, public deployment, or replacement of the existing 8012 service was performed in this historical run.

## 6. Next steps and reproduction

Ask two supervisors to complete 24 independent initial reviews, checking whether negative cases point more to states/anchors or trajectory processing. Then use the strict permutation protocol to decide next steps. Plausible-looking cases do not establish interaction efficacy.

```bash
python -m pip install -e '.[research,test]'
python scripts/run_research_diagnostics.py --run-id NEW_UNIQUE_RUN_ID
python scripts/audit_diagnostic_inputs.py outputs/research_diagnostics/NEW_UNIQUE_RUN_ID
python scripts/summarize_research_diagnostics.py outputs/research_diagnostics/NEW_UNIQUE_RUN_ID
python -m pytest -rs
```

New run IDs cannot overwrite existing runs. Source/code/parameter/sampling hashes are in the manifest; protocol supplement and execution verification are in `verification.json` in the same directory. Raw data remain in data/downloads; large raw files are not uploaded.

Sources: [Metrica](https://github.com/metrica-sports/sample-data), [SkillCorner](https://github.com/SkillCorner/opendata). The smoothing objective uses the [official SciPy implementation](https://docs.scipy.org/doc/scipy/reference/generated/scipy.interpolate.make_smoothing_spline.html).
