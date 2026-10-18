# Rare-action audit and untouched-match transfer / 少数类诊断与新比赛迁移

Status: prospective diagnostic specification, recorded before this run. Existing 31-match results are known; no confirmatory claim is permitted on them.

## Frozen comparison

- Preserve `20261018-event-geometry-v1a`, its four labels, all 17,717 paired rows, original outer folds, regularization, and defaults. The 17/654 rare-class recall is the starting observation, not an acceptance threshold.
- Task remains first recorded Pass / Shot / Dribble by the same player in the same possession within five seconds after Ball Receipt, minimum lead 0.2 s. Carry is intermediate. Report this restricted population separately from all match shots/dribbles.
- Audit each original rare label against raw target UUID, type, timestamp, player and possession. Split Shot / Dribble descriptively, retain unsuccessful dribbles, failed receipts, excluded targets and uncertain intent. Agreement with provider records is not human validation of intent.
- Use the existing out-of-fold probabilities. Report subtype support, confusion, recall, precision, rare-class probability, rank, one-vs-rest AUC/AP, and training-vs-held-out discrimination. AP's frequency baseline is class prevalence, not zero.
- Cost/prior diagnostic only: divide each class probability by its equal-match training-fold class frequency and re-normalize. Never estimate priors on the held-out match. Report full confusion and rare precision/recall trade-off. These adjusted values are NOT calibrated probabilities and do NOT replace the original probability scores or production model.
- This intervention isolates decision-prior sensitivity, not a causal attribution of all error to imbalance. Limited observed features, linear decision boundaries, label noise and unobserved intent cannot be numerically separated by this audit alone.

## New-match selection, before fetching event contents

- Same official StatsBomb commit `4b73468fc5b0f1950f9f66fada70ad3a4f9327cb`, same events/360 schemas, coordinates, inclusion rules and labels. Use Men's Euro 2024 (competition 55, season 282); this is a different competition, not additional Bundesliga evidence.
- Build a conservative previously-used match registry from existing research outputs/docs and raw event-cache paths. Save source hashes and exclusion reasons. Metadata-only availability is not evidence of prior model design; nevertheless any referenced match ID in research artifacts is excluded.
- From fixtures with both files in the pinned Git tree, select the first TEN by date, kick-off and ID after exclusions. Freeze selection and hashes BEFORE downloading those events/360. No replacement for alignment failure, poor support or bad results. If none remain, report unavailable instead of choosing a favorable population.
- Fit E, E+Q, E+Q+G on the original 31 matches; choose C only with the existing three-group inner validation on those training matches. Save model hashes before external predictions. External matches never enter scaling, tuning, class priors or label revision.
- Report each locked match, quarantine/failure, all four classes, equal-match log-loss/Brier/macro-F1 and paired whole-match bootstrap (2,000 draws, seed 20261019). Positive transfer is descriptive, not a new pass gate; no threshold is retrospectively introduced.
- Explicitly audit distribution shift (competition, B04 indicator support and class prevalence). Repeated national teams do not create independent teams equal to match count.

## Cases and publication

- Before detailed case inspection, fix seed 20261019. Select up to three false negatives per raw subtype, two false positives and two true positives; random ordering within each stratum, at most two per match and one per possession. Retain missing strata. These are failure-enriched diagnostics, not prevalence estimates.
- External cases: first two complete locked matches, one rare false negative per match if available; otherwise report the absent stratum, do not replace fixtures. Origin and future reveal remain separate responses. Snapshot animation never invents anonymous player paths.
- New immutable run `20261019-rare-action-v1`. Save protocol, input/code hashes, selection, subtype audit, decision diagnostics, external row hash, all fold results, cases and a bilingual summary. No private practice or review records are used or published.
- UI work changes navigation and translation, not model definitions. Old reports remain frozen; translated reading aids must not overwrite source evidence.

## No changes this run

No complex model, relabeling for higher recall, cherry-picked test subset, synthetic tracking, automatic player scoring, human-review fabrication, or default-model upgrade.
