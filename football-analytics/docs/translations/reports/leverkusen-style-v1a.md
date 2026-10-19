# Leverkusen 2023/24: style and efficiency profile

Data: StatsBomb Open Data.

Pinned source: `4b73468fc5b0f1950f9f66fada70ad3a4f9327cb`; run: `20261018-leverkusen-style-v1a`.
The first 22 matches establish the profile; the last 12 provide an exploratory temporal holdout. No predictive model is trained.

{{table:0}}

## Data boundaries and counterexamples

- Style and efficiency are described separately; no composite score is computed.
- Event data lack continuous off-ball movement. Formation fluidity is unavailable.
- Opponent strength is not adjusted here. Home/away and score-state stratification do not remove all confounding.
- Temporal holdout remains exploration of historical data, not new confirmatory evidence.
- Possession duration is absent; possession-chain counts are not official possession percentage.
- Open-play/restart provenance uses the supplier's play_pattern, not per-action set-piece adjudication.
- In score-state strata, chain counts belong to origin state, while events belong to pre-event state. Chains spanning states can make stratified ratios differ from a strictly matched-cohort estimate.

All 4424 possession/pressure evidence entries are retained. Examples rotate across matches in fixed chronological order, retaining both episodes with and without the target outcome.

Intervals are whole-match-resampled 95% percentile intervals for the difference between the two periods, not proof of an effect; see `stability.csv`.

Personal practice and human reviews were neither read nor published. Next, review clips and definitions; do not upgrade models automatically.
