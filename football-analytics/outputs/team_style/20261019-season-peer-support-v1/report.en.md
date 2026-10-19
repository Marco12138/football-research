# Prematch peer comparison and fixed common support

IMPECT 2023/24; 306 matches; eight retained metrics. Exploratory, not causal or confirmatory.

Same-tier eligibility uses strictly earlier dates: at least five games and shrunk points/game >=1.8. No final table is used.
Reference weights: early-period eligible peers. Cells: venue x pre-event score. Both arms and periods require >=3 matches per cell.
The 95% range is conditional Bayesian match reweighting, NOT a validated frequentist confidence interval. Ordinary bootstrap failures remain visible.

|Metric|Target|Peer|Difference|Conditional range|Reference coverage|Ordinary failures|Status|
|---|---:|---:|---:|---|---:|---:|---|
|forward_pass|58.87131113937666|61.1269421554439|-2.255631016067241|[-3.0456702491442633, -1.3810559471836474]|0.754|0.0|descriptive_support_only|
|pass_length|14.205822055684244|16.394943969853774|-2.1891219141695295|[-2.473373856781201, -1.9023991720517273]|0.754|0.0|descriptive_support_only|
|wide_entry|55.22445449888899|53.180814112552525|2.043640386336463|[-1.670832995978704, 5.706104546855607]|0.714|0.0|descriptive_support_only|
|high_regain|20.177826525210612|17.072200717865265|3.1056258073453478|[0.3213577012190236, 5.880027879151]|0.763|0.0|descriptive_support_only|
|regain_height|45.999160409326485|42.64420949846256|3.354950910863927|[1.403182417703062, 5.244032272162295]|0.763|0.0|descriptive_support_only|
|cross_share|2.4918279298252655|2.497032134485245|-0.0052042046599796166|[-0.3697804790256389, 0.3092162584786438]|0.754|0.0|descriptive_support_only|
|provider_success|84.10591864412909|80.58940228657853|3.5165163575505574|[1.9309047312078007, 4.9757680705885825]|0.754|0.0|descriptive_support_only|
|shot_distance|16.833198069810546|16.025573384081333|0.8076246857292126|[-0.05301027359326689, 1.6658119572265586]|0.742|0.0|descriptive_support_only|

## Balance / 平衡
[{"arm": "target", "team_matches": 29, "teams": ["Bayer 04 Leverkusen"], "own_prior_mean": 2.4327762440900402, "opponent_prior_mean": 1.3509572516548969, "excluded_team_matches": 5}, {"arm": "peer", "team_matches": 104, "teams": ["Borussia Dortmund", "FC Bayern München", "RasenBallsport Leipzig", "TSG 1899 Hoffenheim", "VfB Stuttgart", "VfL Wolfsburg"], "own_prior_mean": 2.0142616567029115, "opponent_prior_mean": 1.4476639113285132, "excluded_team_matches": 474}]

## Limitations / 边界
Own-tier membership does not equalize true ability. Opponent strength remains unadjusted and is audited. No unique style or causal claim follows from interval exclusion of zero.
Whole-match weights retain within-match dependence, not all serial/team dependence. This complete season is a census; resampling is a conditional sensitivity analysis, not uncertainty about already-counted events.
Low-support contexts are excluded and listed, never silently filled. Early/late comparisons reuse identical cells and weights. Eight exploratory comparisons have no multiplicity-adjusted discoveries.
Existing positive examples and counterexamples remain StatsBomb conceptual illustrations, not IMPECT-native proof. No private reviews or raw supplier files are published.

## Synthetic diagnostic / 合成诊断
[{"scenario": "complete", "datasets": 200, "valid": 200, "covered": 185, "empirical_coverage": 0.925, "true_difference": 0.05, "nature": "synthetic_not_real_data_validation"}, {"scenario": "sparse", "datasets": 200, "valid": 200, "covered": 183, "empirical_coverage": 0.915, "true_difference": 0.05, "nature": "synthetic_not_real_data_validation"}]

See protocol.md, execution_freeze.json, eligibility.csv and support.csv for all decisions. Data: IMPECT Open Data.
