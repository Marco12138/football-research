# Event information and local geometry: exploratory post-reception actions

> English translation of a frozen historical report, not a new experiment or a change to its gate. Dates, pending reviews, and pass/fail statements describe the original run. No new validation, model fitting, or private review records are included.
> [Original Chinese report](https://football-research-neon.vercel.app/api/football/research/reports/event-geometry?lang=zh-CN). Source SHA-256: `ba113423edfff52c7c97b085f587c108a7f6ad20d59324abce0d6cecb1606615`. Translation release: `2026-10-19`.

Data: StatsBomb Open Data.

This compares the same held-out samples. It is not mutual endorsement between models and not a football-intelligence score.

Scorable cases: 17717 across 31 matches. Exploratory support condition: True.

|Split|Model|Equal-match log-loss|Brier|Macro F1|
|---|---|---:|---:|---:|
|leave_match_out|frequency|1.098983|0.625558|0.1548|
|leave_match_out|events|1.041574|0.592670|0.2787|
|leave_match_out|events_visibility|1.037468|0.591435|0.2894|
|leave_match_out|events_geometry|0.979619|0.566662|0.3578|
|forward_time|frequency|1.103132|0.628054|0.1542|
|forward_time|events|1.046993|0.595319|0.2783|
|forward_time|events_visibility|1.044535|0.595537|0.2813|
|forward_time|events_geometry|0.988321|0.569664|0.3459|

Differences are baseline log-loss minus geometry-arm log-loss; positive means lower error for geometry.

- leave_match_out versus events: 0.061955; 95% paired-match interval [0.05685219041117256, 0.06737268611334564]; positive in 31/31 matches.
- leave_match_out versus events_visibility: 0.057849; 95% paired-match interval [0.05262427833805235, 0.06329456366389818]; positive in 31/31 matches.
- forward_time versus events: 0.058671; 95% paired-match interval [0.050348199603018645, 0.06682730303576122]; positive in 10/10 matches.
- forward_time versus events_visibility: 0.056213; 95% paired-match interval [0.04715905898959761, 0.06498209666320406]; positive in 10/10 matches.

## Limitations and failures

- The exploratory target is the next explicit action within 5 seconds after reception, not complete action selection or the best choice.
- An unrecorded target action is not waiting; Carry is treated as an intermediate process.
- 360 covers only visible players. Camera selection affects both samples and geometry; E+visibility is only a diagnostic.
- These are the same 34 Leverkusen matches; findings cannot be generalized to the full league or unseen teams.
- Whole-match leave-one-out is not future-season prediction. A separate first-22 to last-12 temporal check is reported.
- Large event samples have not been filled into continuous trajectories, and old models were not changed.
- Failed folds: [].

All per-match results, parameter selections, predictions, and counterexamples are retained. This does not enter the production decision model, and probabilities are not decision quality.
