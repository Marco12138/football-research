# Historical Pitch Control v2 parameter sensitivity and independent evaluation gate

- Generated: `2026-08-01T07:48:34.869001+00:00`
- Candidate count: `9`
- Best on tuning set: `lambda_1_8`
- Selected: `lambda_1_8`
- Independent-evaluation gate: `candidate_preserves_independent_performance`

## Tuning set

{{table:0}}

## Independent evaluation gate

- Original-parameter v2: `64.8%`
- Candidate-parameter v2: `67.2%`
- Same-definition v1: `59.2%`

If candidate parameters reduce v2 hit rate on the fixed independent set, the system retains the original parameters. These hit rates are descriptive comparisons, not scientific-validity evidence.

## Limitations

- Parameter search is a small deterministic sensitivity grid, not automated scientific optimization.
- Hit rates are descriptive model comparisons and do not prove scientific validity.
- The fixed independent set contains Argentina vs France and Bayer Leverkusen vs Borussia Dortmund.
