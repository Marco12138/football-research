# Event information and local geometry: exploratory post-reception actions

Data: StatsBomb Open Data.

This compares the same held-out samples. It is not mutual endorsement between models and not a football-intelligence score.

Scorable cases: 17717 across 31 matches. Exploratory support condition: True.

{{table:0}}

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
