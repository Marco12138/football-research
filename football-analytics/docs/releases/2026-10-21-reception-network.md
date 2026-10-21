# Two-hop reception network: public release

## 0. Summary

Published the accepted local reception-network view on the existing read-only pressing replay. Personal practice and human-review records were not published. No predictive model, default coefficient, frozen result or scientific gate changed.

## 1. Mathematical scope

For current observed teammates, construct the undirected graph

\[
E_R=\{(i,j):\|x_i-x_j\|_2\leq R\},\quad R\in\{15,20\}\text{ m}.
\]

Direct outlets have shortest-path distance one from the original carrier; second-hop outlets have distance two and may lie outside the carrier's radius. Show all connections between these nodes. A displayed edge is a bridge only when removing it increases the number of components in the **full observed teammate graph**, not the cropped view.

\[
u_0=\frac{(d-a)^\top(b-a)}{\|b-a\|^2},\quad
u=\operatorname{clip}_{[0,1]}(u_0),\quad c=\|d-a-u(b-a)\|_2.
\]

The segment-distance reading retains endpoint versus interior labels. Opponent proximity never deletes an edge. No minimum-cut pass decision, best-pass score, calibrated pass probability or90% coverage claim is made. These are explanatory graph properties, not evidence of tactical causation.

## 2. Data

-24 already-published Metrica cases,126 native observations each:3024 frames. No new sample selection or training/holdout estimate.
- Second case `5ad41431ee0760790fb6`, native origin850.68s:15m gives1 direct outlet,3 second-hop outlets,1 displayed bridge;20m gives3,5,0 respectively.
- The A19-A18 edge is10.64m. The ball-to-A18 segment has H9 at0.72m near the **start endpoint**, not an interior interception point. The endpoint distinction remains visible.
- Only24/126 frames in this case retain the original ball-control eligibility. The other102 retain player-centred geometry with unavailable ball-lane readings; no new possessor is guessed.
- Missing/invalid positions and times remain explicit rows. No interpolation, anonymity resolution or new trajectory is created.

## 3. Code and publication

- `analytics/football_analytics/reception_network.py:25`: endpoint proximity, radius graph, full-graph bridge checks, causal input fingerprint and25-frame chunks.
- `backend/app/api/pressing_lab.py:239`: new GET `/{run_id}/cases/{case_id}/reception-network`, bound to immutable published machine receipts. Private review endpoints remain unchanged and fail closed publicly.
- `frontend/static/js/reception-network.js:1`, `frontend/static/css/reception-network.css:1`, `frontend/templates/reception_network_panel.html:1`: same-frame15/20m switching, teammate connections, bridge inspection, distance readings and bilingual definitions.
- `frontend/static/js/pressing-lab.js:103`, `frontend/templates/pressing_lab.html:37`: integration with the original timeline, case reset and old display modes, not a second replay state.
- `scripts/prepare_reception_network_release.py:1`: explicit14-file increment on the content-verified previous release. All1003 previous public data/artifact files remain byte-identical.264 runtime files match the isolated Git checkout.
- `tests/test_reception_network.py:1`, `tests/reception_network.test.cjs:1`, `tests/reception_network_browser.cjs:1`, `tests/verify_reception_network_public.py:1`: geometry, receipt/privacy, cache, rendering and native-frame verification.
- `scripts/audit_local_reception_network.py:1`, `docs/reports/2026-10-21-local-reception-network.md:1`: preserved local exploration and reproducible second-case audit, not overwritten as a new scientific result.

Runtime code: `1b142aca72048d366dd1f8fdc8f56737d388246d`, pushed to `Marco12138/football-research` main. Deployment `dpl_8EBsfPkp2m4B7nimZ7xvu1kVXiHg` was staged in production, verified, then promoted without rebuilding. Exact URL: https://football-research-g1chvzh3y-marco12138s-projects.vercel.app . Production `/api/football/version` confirms `1b142aca7204`; the prior model digest remains `6f7359a307f0`.

Public case: https://football-research-neon.vercel.app/research/pressing-lab?lang=zh-CN&case_id=5ad41431ee0760790fb6&network=1 . Confirm the existing published machine judgment, then reveal observations; this is not a human opinion submission.

Release-manifest SHA256: `aca7ef9c98aa645a5c7f42b36a3b158af4a60697a5f9771fbce7f11c996f6caf`. The subsequent QA/documentation commit does not change the deployed application.

## 4. Verification

- Full original workspace: **664 passed,0 skipped**. Isolated Git publication checkout: **611 passed,0 skipped**. These overlap and must not be summed. One pre-existing Starlette/AnyIO deprecation warning remains.
- New standalone JS suite: **5 passed**. Full tests include existing replay and private-write denial regression coverage.
- Local public-mode, exact staged build, and anonymous production: **24/24 cases,3024/3024 frames** match source-derived network calculations. Original timestamps and failure rows are preserved; ETag/304 checked.24/24 public review reads denied, wrong receipts rejected; private-store URLs return404. No opinion POST was sent to public services.
- New-mode browser QA at1440px/390px, Chinese/English, on all three environments: same-frame radius switching, selected-edge persistence, teammate inspection, stepping/playback, case reset, nonblank canvas, old modes restored, no horizontal overflow or console/page errors. Screenshots visually inspected. Independent old structure replay QA also passed all four configurations locally and on the exact staged build.
- Deployment error-log query returned0 error entries during verification. The minimal upload tree intentionally excludes larger research evaluation files; complete regression was run in the isolated Git checkout, not claimed for that stripped upload tree. An initial upload-tree test attempt exposed three expected missing-artifact failures; those files were not added to the public bundle to make tests pass.
- Temporary authentication stayed outside the repository and was not included in screenshots, receipts or upload. The8050 QA service used its own temporary database. Existing8012/8021/8049 services and the dirty original Git tree were not reset or merged.

Executed: `python -m pytest -o addopts='' -q`; `node --test tests/reception_network.test.cjs`; `node tests/reception_network_browser.cjs`; `node tests/passing_structure_browser.cjs`; `python tests/verify_reception_network_public.py <base> <receipt>`; whitelist staging, Git push, Vercel staged production deploy and promotion. Safe receipts/screenshots are in `docs/verification/reception-network-20261021/`.

## 5. Not done

- No upload of practice records, human opinions, SQLite, `var/`, credentials or raw downloads. Public review writing remains disabled; no reviews auto-filled.
- No model training, best-pass ranking, minimum-cut recommendation or successful-block claim.
- No revalidation of the earlier unverified100-case experiment; its prior status remains unchanged.
- No claim that bridge presence is radius-invariant, that all feasible long passes fit15/20m, or that the original carrier still possesses the ball throughout.
- No repair of the older automatic Git deployment packaging path. This release uses the tested explicit-file deployment and exact-build promotion.

## 6. Next

Continue manual comparison of the retained counterexamples, separating pressure near the carrier from interior lane proximity. Keep any future evaluations local and attributable to an actual reviewer. Additional graph hypotheses require their own protocol; this publication does not advance a prediction or causal evidence gate.
