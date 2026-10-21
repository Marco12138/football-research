# Fixed-partition reception network: read-only publication

## 0. Summary

Publication of the accepted local display, authorized separately after local review. This release does not modify the original local-only exploration protocol, predictive models or scientific gates. The exact production build was verified before promotion and anonymously verified afterwards.

## 1. Mathematics

For the complete set of currently observed teammates, use the undirected graph

\[
E_L=\{(i,j):\|x_i-x_j\|_2\le L\},\qquad L\in\{15,20\}\;\mathrm m.
\]

The fixed partition is either centred on the original carrier, with radius15/20m, or the opponent goal, with radius30/40/50m. All other observed teammates remain in the complement. The grouping radius and maximum edge length are separate settings.

\[
A_R=\{i:\|x_i-c\|_2\le R\},\quad B_R=V\setminus A_R,\quad
\delta(A_R)=\{(i,j)\in E_L:i\in A_R,j\in B_R\}.
\]

This counts a **fixed partition cut**, not a global or source-target minimum cut. Empty partitions are unavailable, not zero evidence. A bridge is evaluated on the full observed teammate graph, not the cropped drawing.

For defender d and candidate segment a-b:

\[
u_0=\frac{(d-a)^\top(b-a)}{\|b-a\|^2},\quad
q=a+\operatorname{clip}_{[0,1]}(u_0)(b-a),\quad c_d=\|d-q\|_2.
\]

Compare the unchanged graph with two **hypothetical rule exclusions**,0.5m and2m: exclude only when a defender satisfies0<u_0<1 and c_d<=threshold. Endpoint proximity remains visible but does not exclude the line. These are sensitivity displays, not observed blocks, pass recommendations or success probabilities. Missing opponents do not prove a clear lane.

## 2. Data

Only the24 already-published Metrica cases are reused. Native timestamps and failure rows are retained, with25-frame transport chunks rather than sampling. No new private dataset, opinion or practice record enters the public bundle. The local report and its frozen source hashes remain unchanged.

## 3. Architecture

- `analytics/football_analytics/partition_network.py:25`: independent current-frame graph computation and provenance.
- `backend/app/api/pressing_lab.py:257`: additive GET partition-network endpoint, public access bound to immutable published machine receipts. Local reveal gating stays intact.
- `frontend/templates/pressing_lab.html:43`, `frontend/templates/partition_network_panel.html:1`, `frontend/templates/partition_network_reading.html:1`, `frontend/static/css/partition-network.css:1`, `frontend/static/js/partition-network.js:1`, `frontend/static/js/pressing-lab.js:10`: add the accepted display to the original replay mode selector and timeline.
- `scripts/prepare_partition_network_release.py:1`: explicit17-file overlay on the verified previous public manifest; all1003 old public data/artifact files remain byte-identical.269 runtime files match the isolated Git checkout; the1478-file staged manifest has no hash mismatches or private runtime/database paths.
- `tests/test_partition_network.py:1`, `tests/test_reception_network.py:104`, `tests/partition_network.test.cjs:1`, `tests/verify_partition_network_public.py:1`: geometry, native-frame preservation, receipt/cache integrity and public denial of private-review reads/writes. `scripts/audit_partition_network.py:1` retains the exploratory local audit, without republishing its private runtime directory.

## 4. Verification and release gate

- Original workspace: **684 passed,0 skipped**. Isolated publication checkout: **625 passed,0 skipped**. These overlapping suites must not be added together. Standalone new/existing network JavaScript suites: **9 passed**. One pre-existing Starlette/AnyIO deprecation warning remains.
- Local public mode, exact staged build and anonymous production each verified **24 cases,3024 native frames and240 origin configurations** against source calculations. Every timestamp and failure row is retained; ETag/304 and wrong-receipt rejection passed. Public review reads returned403; synthetic API tests confirm public review writes return403. No human-opinion POST was sent to public services.
- Existing reception-network regression: local public mode verified24 cases/3024 frames; old geometry source and original replay datasets are byte-identical. Browser checks restored original replay and two-hop network modes, and exercised play/pause and frame stepping.
- Browser QA:1440px desktop and390x844 mobile; Chinese and English new controls/readings, both centres, independent radii/edge lengths, all three rules, empty-partition state, selected-edge distances, and same-time switching. No page overflow or application console errors were observed. Stage browser access used a loopback-only authenticated proxy to the exact protected deployment; production was tested directly without authentication. Vercel-login FedCM messages were from the earlier login page, not the application.
- Pre- and post-promotion error-log queries returned no error entries. Monitoring/drains were not newly configured or audited.
- The first verification-script comparison exposed integer-versus-float parameter serialization in its expected input hash; matching the API's declared float types fixed the verifier, with no geometry changes. Local server binding required sandbox authorization. Neither issue changed frozen data or scientific results.

Runtime commit: `78fa9a612c372ec40b7bb7a4ea0046d365108c3b`, synchronized to `Marco12138/football-research` main. Exact deployment: `dpl_BPiacBwrQLTs7sUVcXNR6YVzxvKj`, https://football-research-7qhny7vy1-marco12138s-projects.vercel.app . The same staged production build was promoted without rebuilding. The public version endpoint confirms `78fa9a612c37`, with unchanged model fingerprint `6f7359a307f0`.

Public case: https://football-research-neon.vercel.app/research/pressing-lab?lang=zh-CN&case_id=5ad41431ee0760790fb6&partition=1 . Confirm the archived machine judgment, then reveal observations; neither action submits a human opinion.

Release-manifest SHA256: `bf1de857632776555a8ec851a030c9fcc32c184bfb6bb10e044b279e4373abd4`. Safe receipts and screenshots are under `docs/verification/partition-network-20261021/`. The subsequent documentation commit does not change the deployed application. The dirty original checkout was not reset, merged or bulk-staged.

Executed: `python -m pytest -o addopts='' -q`; `node --test tests/partition_network.test.cjs tests/reception_network.test.cjs`; `python tests/verify_partition_network_public.py <base> <receipt>` on all three environments; `python tests/verify_reception_network_public.py <local-public-base> <receipt>`; explicit-file staging; non-force Git push; Vercel production deploy with `--skip-domain`, verification and exact-build promotion.

## 5. Not done

- No automatic human evaluation, publication of personal practice, SQLite, credentials or runtime stores.
- No best-pass prediction, randomized contraction, minimum-cut inference or block-success claim.
- No reclassification of the unverified historical100-case experiment.
- No changes to old predictive models, default parameters, frozen data or the original replay timeline.

## 6. Next

Review the retained counterexamples manually, separating carrier pressure, interior line proximity and actual outcomes. New tactical hypotheses need a separate protocol; a clearer drawing does not pass a model-validity gate.
