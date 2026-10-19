# Historical Pitch Control v1/v2 evaluation

> English translation of a frozen historical report, not a new experiment or a change to its gate. Dates, pending reviews, and pass/fail statements describe the original run. No new validation, model fitting, or private review records are included.
> [Original Chinese report](https://football-research-neon.vercel.app/api/football/research/reports/pitch-control-evaluation?lang=zh-CN). Source SHA-256: `17504d9dd2ac8450e16882ee27b9c23d6a08813f885a009a0423de6e78a57110`. Translation release: `2026-10-19`.

- Generated: `2026-08-03T06:59:31.091735+00:00`
- Status: `completed`
- Included analysis revisions: `26`
- Sources: `Metrica Sports, SkillCorner, StatsBomb`
- Deduplicated independent events: `1193`
- Independent matches: `10`
- Duplicate event observations excluded: `1485`

## Summary

|Model|Hits|Sample size|Hit rate|Wilson 95% interval|
|---|---:|---:|---:|---:|
|v1|681|1193|57.1%|54.3%–59.9%|
|v2|784|1193|65.7%|63.0%–68.4%|

The v2-minus-v1 hit-rate difference is `+8.6 percentage points`. This is a descriptive model comparison under the same evidence definition, not proof of scientific model validity.

## Dataset strata

|Stratum|Match|Independent events|v1|v2|Difference|
|---|---:|---:|---:|---:|---:|
|Tuning set|7|616|56.3%|65.1%|+8.8 percentage points|
|Independent evaluation set|2|500|59.2%|68.0%|+8.8 percentage points|
|Historical diagnostic set|1|77|49.4%|55.8%|+6.5 percentage points|

## Next-touch evidence strata

|Evidence stratum|Independent events|v1 hits/sample|v1 hit rate|v1 Wilson 95%|v2 hits/sample|v2 hit rate|v2 Wilson 95%|
|---|---:|---:|---:|---:|---:|---:|---:|
|Observed toucher|1057|611/1057|57.8%|54.8%–60.7%|699/1057|66.1%|63.2%–68.9%|
|Extrapolated toucher|94|36/94|38.3%|29.1%–48.4%|47/94|50.0%|40.1%–59.9%|
|Observation status unknown|42|34/42|81.0%|66.7%–90.0%|38/42|90.5%|77.9%–96.2%|

After excluding extrapolated and unknown touchers, observed-only hit rates are v1 `57.8%` and v2 `66.1%`. This stratification only describes evidence-quality differences.

## Analysis-level detail

|Analysis|Revision|Source|Key moments|Scorable|v1|v2|
|---|---:|---|---:|---:|---:|---:|
|`2fb2885c-c0ec-46cd-9f00-a3583bdbff24`|1|Metrica Sports|21|21|85.7%|95.2%|
|`7d5a7ace-55ea-4db7-a094-48627d0c7095`|1|Metrica Sports|22|21|76.2%|85.7%|
|`606382f9-b90c-4084-88bd-db6ad367513a`|1|StatsBomb|309|253|55.7%|66.0%|
|`041547a3-76ed-4a83-a2dd-83fc5621fe7e`|1|StatsBomb|309|253|55.7%|66.0%|
|`457b1dad-6397-48eb-bcf6-efe867f19759`|1|SkillCorner|85|77|49.4%|62.3%|
|`457b1dad-6397-48eb-bcf6-efe867f19759`|2|SkillCorner|85|77|49.4%|55.8%|
|`715541a0-aaf6-4276-996e-ca3ac62e5eea`|1|StatsBomb|245|220|57.7%|63.6%|
|`570b7824-1278-4b37-9dcb-1975f2b3fb58`|1|StatsBomb|226|167|60.5%|72.5%|
|`1113800e-7eab-40bf-a16d-3a710b489303`|1|SkillCorner|73|68|55.9%|54.4%|
|`1113800e-7eab-40bf-a16d-3a710b489303`|2|SkillCorner|73|68|55.9%|51.5%|
|`a5e2a54b-e29e-4f80-a904-80ac25746b2d`|1|SkillCorner|72|68|41.2%|50.0%|
|`a5e2a54b-e29e-4f80-a904-80ac25746b2d`|2|SkillCorner|72|68|41.2%|51.5%|
|`1aeeb9ea-2c1a-41c2-a3c1-8492dbfa4662`|1|SkillCorner|61|51|37.3%|62.7%|
|`1dfb054f-6dee-4328-a9db-eb3721d0af0c`|1|StatsBomb|309|253|55.7%|63.2%|
|`2b76b131-7f1a-4ad1-999b-5e18d7025cb1`|1|SkillCorner|2|1|0.0%|0.0%|
|`32df88ba-1456-4a10-8975-7c98ecb31f82`|1|SkillCorner|2|1|0.0%|0.0%|
|`f09a6d08-9c45-41e2-b5e5-37b67258524a`|1|StatsBomb|340|247|62.8%|70.0%|
|`7bd08627-79eb-4ae9-aa3c-470ffccb5295`|1|StatsBomb|309|253|55.7%|66.0%|
|`ea554a10-fe05-413a-848a-703f6b28e66a`|1|StatsBomb|309|253|55.7%|66.0%|
|`ea554a10-fe05-413a-848a-703f6b28e66a`|2|StatsBomb|309|253|55.7%|66.4%|
|`73204384-9a08-4b73-8873-76f400e5c097`|2|SkillCorner|2|0|Insufficient data|Insufficient data|
|`73204384-9a08-4b73-8873-76f400e5c097`|3|SkillCorner|2|1|0.0%|0.0%|
|`73204384-9a08-4b73-8873-76f400e5c097`|4|SkillCorner|2|1|0.0%|0.0%|
|`73204384-9a08-4b73-8873-76f400e5c097`|5|SkillCorner|2|1|0.0%|0.0%|
|`73204384-9a08-4b73-8873-76f400e5c097`|6|SkillCorner|2|1|0.0%|0.0%|
|`73204384-9a08-4b73-8873-76f400e5c097`|7|SkillCorner|2|1|0.0%|0.0%|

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
