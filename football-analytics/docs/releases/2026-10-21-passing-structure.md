# Passing-structure public release verification

## Deployment

- Production URL: https://football-research-neon.vercel.app/research/pressing-lab?lang=zh-CN&structure=1&case_id=bfa5b3a3011d532e4575
- Tested deployment: `dpl_8jzfVp3T3RmrzY7Czb2ZU2y42JMD`, status READY, production.
- Exact staged URL: https://football-research-r2g7r9da0-marco12138s-projects.vercel.app
- Runtime code commit: `5346f75644c99799082cfa5d4618140dee21c36d`.
- Vercel project: `football-research`, existing team and domain unchanged.
- Framework: existing FastAPI/Jinja2; build duration22s; function55.53MB.
- Release manifest SHA256: `4524046d5a204a2c0bb72482c112aeccd7ee943447c5023eaec0b250fdc1210b`.
- Base release: `20261020-season-continuity-v1`;984 previous data/public artifacts preserved byte-for-byte.
- Promotion happened only after staged browser and all-frame API checks. The production domain was not rebuilt during promotion.

## Verified scope

- Local working-tree suite:638 passed,0 skipped; clean GitHub release checkout:585 passed,0 skipped. These overlap and must not be added.
- New tests:10, covering exact MST threshold/ties, coordinate invariance, missing-node effects, continuous segment projection, causal history, future invariance, long outlets, invalid inputs, API binding/ETag and frozen real-data totals.
- Staged API:24 cases,144 consecutive chunks,3024 frame timestamps and input hashes identical to the frozen batch; no interpolation or resampling; HTTP304 verified.
- Staged and public browser:1440px/390px, Chinese/English, four combinations each; canvas nonblank, modes and native clock linked, radius slider leaves measurements unchanged, case reset, failures visible, old controls restored, no console/page errors or horizontal overflow.
- Original pressing playback regression: desktop/mobile, both local and public, passed.
- Public CSV and Chinese/English Markdown downloads: hashes match frozen artifacts.
- Public old pages: team-style, player-view, decision-game and pressing-lab HTTP200. This is availability verification, not a claim that every old feature was manually exercised.
- Anonymous public access verified. All opinion writes were0; public lock calls returned pre-existing machine receipts, not visitor submissions.
- Evidence: `docs/verification/passing-structure-20261021/`; includes browser JSON, screenshots, all-frame checks and public metadata. No cookies, tokens, private review database or raw tracking added.

## Findings and limits

This is an exploratory description of24 previously viewed Metrica cases, not a validation sample. Of3024 frames,663 support local lane readings. The1599 carrier-separated,9 ball-jump,175 missing-ball,481 incomplete-position,94 ambiguous-control and3 unavailable-geometry frames remain in the outputs.

The earlier100-case SkillCorner experiment remains unverified: its script, manifest and per-case results were not located. This release does not replicate its percentages. No new best-pass predictor, success probability, causal pressing claim or player score was introduced.

## Release-path caveat

The separate Git-triggered build for commit5346f75 failed with `LAMBDA_SIZE_EXCEEDED`:261.42MB after optimization versus a225MB limit. It also emitted a submodule warning, but the logged terminating error was bundle size. The verified allowlisted CLI build succeeded at55.53MB and is the deployment promoted to the public domain. GitHub synchronization succeeded; automatic Git-to-Vercel deployment is not claimed to be repaired.

The dirty original checkout was not reset, pulled, stashed or committed wholesale. A clean isolated checkout based on upstream main received only explicit task paths; the code push to main was fast-forward, not forced.

## Observability and next steps

A bounded45-second runtime log observation yielded0 entries; it is not a historical error audit or proof of absence of all errors. Browser and API checks above are direct observations. No monitoring/drain configuration was changed.

Next: obtain the missing100-case artifacts, independently review lane proximity versus actual pass feasibility, and align automated deployment packaging with the explicit public whitelist in a separate deployment task. No predictive research gate changes on the strength of this visualization.
