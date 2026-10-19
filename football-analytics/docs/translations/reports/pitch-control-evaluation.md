# Historical Pitch Control v1/v2 evaluation

- Generated: `2026-08-03T06:59:31.091735+00:00`
- Status: `completed`
- Included analysis revisions: `26`
- Sources: `Metrica Sports, SkillCorner, StatsBomb`
- Deduplicated independent events: `1193`
- Independent matches: `10`
- Duplicate event observations excluded: `1485`

## Summary

{{table:0}}

The v2-minus-v1 hit-rate difference is `+8.6 percentage points`. This is a descriptive model comparison under the same evidence definition, not proof of scientific model validity.

## Dataset strata

{{table:1}}

## Next-touch evidence strata

{{table:2}}

After excluding extrapolated and unknown touchers, observed-only hit rates are v1 `57.8%` and v2 `66.1%`. This stratification only describes evidence-quality differences.

## Analysis-level detail

{{table:3}}

## Limitations

- Hit rate compares team control at an evidenced next-touch point; it does not prove scientific model validity.
- Completed-pass recipient and endpoint are used when they are the strongest direct next-touch evidence.
- Other anchors require a located on-ball event executor within two seconds.
- StatsBomb 360 is event-time freeze-frame evidence, not continuous tracking.
- Tracking broadcast extrapolation and provider identity uncertainty remain in the source evidence.
- Observed, provider-extrapolated, and unknown next-touch evidence are reported separately; this stratification is descriptive and does not establish model validity.
- Repeated local revisions are reported separately and may represent the same underlying match clip.
- Aggregate hit rates deduplicate by match and event, retaining the latest analysis update deterministically; per-analysis details remain unchanged.
- Only newly registered datasets are eligible for parameter tuning; the two named original StatsBomb matches remain the independent evaluation set.
