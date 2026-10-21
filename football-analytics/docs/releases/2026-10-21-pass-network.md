# Actual-pass comparison and alternative paths: read-only publication

## 0. Summary
Published the accepted local three-case display without changing models, frozen results or private records. The exact staged production build was tested before promotion and checked anonymously afterwards.

## 1. Mathematics
For observed teammates, E_L = {(i,j): ||x_i-x_j|| <= L}, L in {15,20} metres. The existing partition and three line rules are unchanged. For the observed actual pair s,t, an edge is a bridge iff removing it disconnects s from t. Fixed-partition crossings are not minimum cuts. Alternative routes are simple paths in G minus the direct s-t edge; display at most five paths with at most three edges, sorted by hops, length and stable IDs. Unrestricted reachability is separately reported so longer paths are not mistaken for disconnection.

The retrospective query uses the last native snapshot strictly before the recorded pass. Actual receiver identity is disclosed only after reveal, not used to construct the graph. Graph reachability is not feasible passing, and geometric proximity or a hypothetical excluded edge is not a successful block.

## 2. Data
Three retained candidates from Metrica Games2 and3, not three independent matches. Each has126 native25Hz frames. The new immutable batch contains90 rule rows, no human opinions. Unknown outcomes, simultaneous-action ambiguity and empty partitions remain explicit. Original24-case replay data stays unchanged.

## 3. Architecture
- `analytics/football_analytics/pass_network.py:1`: current-snapshot pair topology, bridges and bounded alternatives.
- `backend/app/api/lane_evidence.py:65`: additive receipt-gated GET pass-network endpoint.
- `frontend/static/js/pass-network.js:1`, `frontend/static/css/pass-network.css:1`, `frontend/templates/pass_network_panel.html:1`: the accepted read-only comparison panel.
- `frontend/static/js/pressing-lab.js:10`, `frontend/static/js/partition-network.js:1`, `frontend/templates/pressing_lab.html:43`: reuse the original timeline and controls; do not create a second replay.
- `scripts/build_pass_network.py:1`: retained local batch construction. `scripts/prepare_pass_network_release.py:1`: explicit publication whitelist.
- `tests/test_pass_network.py:1`, `tests/pass_network.test.cjs:1`, `tests/verify_pass_network_public.py:1`: deterministic geometry, privacy and exact frozen-response checks.

## 4. Release gate
- Current original workspace: **716 passed,0 skipped**. Isolated publication checkout: **637 passed,0 skipped**. These overlapping suites are not additive. Standalone JavaScript network tests: **12 passed**. One existing Starlette/AnyIO deprecation warning remains.
- Local public mode, exact staged build and anonymous production: **3 cases,90 rule rows** match the frozen batch and source computation exactly. ETag/304 and incorrect-receipt denial passed; private-review GETs returned403 and private file paths404. Existing synthetic API tests verify public review/practice POSTs return403. No human-opinion POST was sent to a public service.
- Local and staged old-network regression: **24 cases,3024 native frames,240 configurations** all match source computations, including timestamps and unavailable rows. Production three-case checks also preserve their126-frame timelines. The staged and promoted application is the same build, not a rebuild.
- Staged browser: all three cases, both grouping centres,15/20m controls, all three line rules, alternative selection, frame jumps, play/pause, original replay mode and English/Chinese readings. Production browser: case2 and all three rules/15/20m, desktop and390x844 mobile. Mobile document client and scroll widths both375px; no horizontal overflow or new console errors. Screenshot evidence is archived with safe JSON receipts.
- **1003 old public artifact files remain byte-identical**. All273 runtime files match the isolated Git checkout; the1498-file manifest has no runtime mismatches. Private practice, human reviews, SQLite, credentials and local receipts are excluded. Models retain fingerprint `6f7359a307f0`.
- Pre- and post-promotion error-log queries returned no error entries. No monitoring configuration was changed. The original dirty workspace was not reset, merged, stashed or bulk-staged.

Runtime commit: `78e759e45f986990a9bbc09df108450f3e9fecae`, synchronized by non-force push to GitHub main. Exact deployment: `dpl_5mRY9B4D8nTZjzLNYVg5EkKz7pUb`, https://football-research-9atub0vn1-marco12138s-projects.vercel.app . Public version API confirms `78e759e45f98`. The later documentation-only commit does not alter runtime code.

Public case: https://football-research-neon.vercel.app/research/pressing-lab?lang=zh-CN&case_id=5ad41431ee0760790fb6&partition=1&passnet=1 . Confirm the already-published machine judgment, then reveal observations; neither action submits a human review. Static alternatives appear only at the native pre-pass frame and disappear at other replay times.

Release manifest SHA256: `6d5c815ee2d0db6b90437d3245a9047b0486fdeb80b9a1872322a0bebdf29805`. Safe evidence is in `docs/verification/pass-network-public-20261021/`. Protected staged browsing used a temporary loopback-only proxy; its credentials and process were removed after validation.

Executed: `python -m pytest tests -q -rs -o addopts=` in both checkouts; `node --test tests/pass_network.test.cjs tests/partition_network.test.cjs tests/reception_network.test.cjs`; `python scripts/prepare_pass_network_release.py <verified-base> <isolated-bundle>`; `python tests/verify_pass_network_public.py <base> <receipt>` on local/staged/production; `python tests/verify_partition_network_public.py <base> <receipt>` on local/staged; explicit-file Git staging/non-force push; Vercel production deployment with `--skip-domain`, exact-build checks and `promote`.

No new accuracy or model-validity claim follows from deployment.

## 5. Not done
- No best-pass prediction, human-opinion autofill or opinion publication.
- No personal practice exports, runtime SQLite, local receipts, credentials or raw-data directories copied.
- No changes to prior models, scientific gates or frozen private/local artifacts.
- No new evidence resolving the unverified historical100-case experiment.

## 6. Next
Manually review carrier pressure, internal line proximity and actual outcomes separately. These three selected counterexamples do not estimate population-level effectiveness.
