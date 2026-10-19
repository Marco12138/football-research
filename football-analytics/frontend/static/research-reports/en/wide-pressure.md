# Wide-area possession under pressure: Stage 1

> English translation of a frozen historical report, not a new experiment or a change to its gate. Dates, pending reviews, and pass/fail statements describe the original run. No new validation, model fitting, or private review records are included.
> [Original Chinese report](https://football-research-neon.vercel.app/api/football/research/reports/wide-pressure?lang=zh-CN). Source SHA-256: `20f33ada9d485b4069c9fcd90a060882e131c22cbf6ec4e0a883068ac5168e9f`. Translation release: `2026-10-19`.

Run `20260928-wide-pressure-v1a`: a local exploratory hash freeze, not confirmatory preregistration.

## Screening and labels

|Match|Raw candidate frames|Deduplicated origins|Pass|Progression proxy|Other|No target action|Unknown|
|---|---:|---:|---:|---:|---:|---:|---:|
|sample-game-1|9496|250|82|83|16|1|68|
|sample-game-2|12854|307|108|90|17|0|92|
|sample-game-3|12776|398|132|62|36|1|167|

## Which labels can and cannot be harmonized

All three matches use the same historical possession proxy and progression threshold. Game 3's CARRY is not used as a separate target label. Pass directions are computed only when the original action and endpoint align and the window is covered. Other actions and missing data are retained row by row.

Delta x = end_x - start_x; Delta c = |start_y - 34| - |end_y - 34|, in metres. Forward and central movement may both be positive. Relative closing speed = -(d dot Delta v)/||d||, in metres/second; positive means approaching.

A pressure candidate is not confirmed pressure; a progression proxy is not a dribble past an opponent. Directions conditional on passing do not represent all action choices. No model was trained, so this cannot identify reliably predictable classes.

## Human review

Twenty-four cases are sampled by match and left/right wing, each requiring independent review by two supervisors; all are pending. The sample manifest precedes label generation: see `sample_freeze.json`. Algorithmic action labels are hidden until the initial review is saved, but source and geometric conditions remain visible; this is not claimed to be fully blinded.

Review possession, actual pressure, approximate one-on-one status, and action clarity. Submit a human class, evidence time, and rationale before comparing algorithm labels. Missing strata are not topped up; unreviewed cases do not count toward validity.

## Evidence boundaries

- Possession and pressure are geometric candidates, not yet human-validated.
- No explicit CARRY in Metrica 1/2 does not mean no carrying occurs.
- Progression uses persistent nearest-ball status plus a displacement threshold, not beating an opponent. Contests and brief ball-foot separation increase uncertainty.
- PASS favors same-team possession transfers. Only explicit failed-pass subtypes can be grouped; INTERCEPTION may still represent a contested reception.
- The pass endpoint is the event endpoint, not the intended endpoint of a failed action.
- No synchronized video; anonymous names; roles partly estimated causally at opening; supplier smoothing and detection flags unknown.
- These three repeatedly studied matches support exploratory analysis only. No training, decision-quality scoring, or predictive validation occurred.

## Next stage (not executed)

After label review and per-match support audits for each class, separately freeze whole-match holdout, an action-frequency baseline, multinomial logistic regression, and evaluation of relative-motion increments. Retain unknown populations and exclusion coverage. Do not start training or upgrade defaults automatically.

## Source and reproduction

Official event definitions: [Metrica events-definitions.pdf](https://github.com/metrica-sports/sample-data/blob/master/documentation/events-definitions.pdf). Only local Games 1-3 were read; raw data were not modified.

First run `python scripts/run_wide_pressure.py --phase freeze --run-id <NEW_ID>`, then the same run with `--phase extract`. Freeze, configuration, input, and code hashes must agree or execution is rejected. An already-started run cannot be overwritten.
