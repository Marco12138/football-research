# Strong-baseline closeout and target-point feasibility

> English translation of a frozen historical report, not a new experiment or a change to its gate. Dates, pending reviews, and pass/fail statements describe the original run. No new validation, model fitting, or private review records are included.
> [Original Chinese report](https://football-research-neon.vercel.app/api/football/research/reports/target-feasibility?lang=zh-CN). Source SHA-256: `1b0e66a84fff69c65c49968085e2bc330a29c70d12505476d9dde50569cd9824`. Translation release: `2026-10-19`.

Exploratory whole-match holdout on real matches. The default model was not replaced.

## 1. Question and mathematical model

Comparison E jointly fits state-conditioned kinematics and an intercept in goal-oriented coordinates, then fits the interaction correction only to training-fold residuals.

Target system: dx/dt=v; dv/dt=-gamma*v+kappa*(target(t0)-x). Dynamic parameters and nonnegative weights summing to one are shared across the three horizons.

## 2. Data and comparison specification

The previous research line uses three Metrica matches and ten SkillCorner matches in separate whole-match holdouts. The new line uses only the three Metrica matches. Native metric coordinates and timestamps are retained; neither predictions nor reference positions are clipped.

## 3. Implementation and artifacts

Separate target-dynamics and intercept-comparison modules were added. The research page appends read-only results without changing the default replay or prediction model.

## 4. Actual held-out results

|Source / comparison|Baseline RMSE (m)|Candidate RMSE (m)|Absolute improvement (m)|Equal-fold improvement|Positive folds|
|---|---:|---:|---:|---:|---:|
|Metrica / A|0.735006|0.726913|0.008093|1.120%|3/3|
|Metrica / B|0.732450|0.726913|0.005537|0.766%|3/3|
|Metrica / C|0.732450|0.724579|0.007871|1.092%|3/3|
|Metrica / D|0.732450|0.725392|0.007058|0.983%|3/3|
|Metrica / E|0.727628|0.724678|0.002950|0.411%|3/3|
|SkillCorner / A|0.751066|0.744085|0.006981|0.931%|10/10|
|SkillCorner / B|0.748115|0.744085|0.004030|0.540%|10/10|
|SkillCorner / C|0.748115|0.741412|0.006703|0.897%|10/10|
|SkillCorner / D|0.748115|0.741972|0.006143|0.822%|10/10|
|SkillCorner / E|0.744668|0.741384|0.003284|0.442%|10/10|

### Metrica target-point experiment

|Horizon|Model / baseline|Baseline RMSE (m)|Candidate RMSE (m)|Equal-fold improvement|
|---|---|---:|---:|---:|
|1.0s|multi_anchor / region|0.8788|0.8785|0.033%|
|2.0s|multi_anchor / region|2.6255|2.6246|0.036%|
|3.0s|multi_anchor / region|4.7051|4.7038|0.028%|
|1.0s|ball_only / strong_intercept|0.7276|0.8984|-23.608%|
|2.0s|ball_only / strong_intercept|2.3444|2.6974|-15.097%|
|3.0s|ball_only / strong_intercept|4.3873|4.8607|-10.812%|
|1.0s|cv / strong_intercept|0.7276|0.9100|-25.161%|
|2.0s|cv / strong_intercept|2.3444|2.8690|-22.397%|
|3.0s|cv / strong_intercept|4.3873|5.4469|-24.161%|
|1.0s|multi_anchor / strong_intercept|0.7276|0.8785|-20.838%|
|2.0s|multi_anchor / strong_intercept|2.3444|2.6246|-11.962%|
|3.0s|multi_anchor / strong_intercept|4.3873|4.7038|-7.211%|
|1.0s|opponent_only / strong_intercept|0.7276|0.8987|-23.655%|
|2.0s|opponent_only / strong_intercept|2.3444|2.6992|-15.173%|
|3.0s|opponent_only / strong_intercept|4.3873|4.8641|-10.889%|
|1.0s|region / strong_intercept|0.7276|0.8788|-20.879%|
|2.0s|region / strong_intercept|2.3444|2.6255|-12.002%|
|3.0s|region / strong_intercept|4.3873|4.7051|-7.241%|
|1.0s|strong_intercept / strong_intercept|0.7276|0.7276|0.000%|
|2.0s|strong_intercept / strong_intercept|2.3444|2.3444|0.000%|
|3.0s|strong_intercept / strong_intercept|4.3873|4.3873|0.000%|

Investment gate: not passed; expansion of the target model is paused. The scientific gate remains unmet.

![Target prediction error](https://football-research-neon.vercel.app/api/football/evaluation/target-dynamics/20260915-target-feasibility-v1/files/target_rmse.png)

![Baseline closeout](https://football-research-neon.vercel.app/api/football/evaluation/target-dynamics/20260915-target-feasibility-v1/files/closeout_gain.png)

## 5. What this iteration did not do

- All added results are exploratory holdout analyses of previously used samples; they do not clear P5 or other scientific publication gates.
- Differences between A/B/C/D/E are not a component decomposition. E jointly fits the intercept in the fold's training data and refits interaction residuals.
- Targets and states are frozen at the origin. Future ball/opponent positions are not inputs; this does not claim to jointly simulate 22 players.
- Metrica contains only three anonymous matches, with unknown supplier smoothing. SkillCorner is used only for the source-separated closeout of the previous line; reconstructed coordinates are not detected ground truth.
- Match resampling does not refit models, and outer-fold training sets overlap. Intervals are descriptive, not guarantees of population generalization.
- Weights are geometric combinations, not attention. A predicted target is not a correct tactical position; all cases await human review.
- The 10% threshold is only an additional-investment gate. Failed results are retained; they do not refute all target models.

## 6. Next steps

Review the presampled cases, weight identification, and failure states. Do not enable a new model automatically. Strict permutation for the previous line remains incomplete; the nine reserved matches and youth data were not used.
