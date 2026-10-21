# Fixed-partition reception network: read-only publication

## 0. Summary

Publication of the accepted local display, authorized separately after local review. This release does not modify the original local-only exploration protocol, predictive models or scientific gates. Deployment status is recorded separately after verification.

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

- `analytics/football_analytics/partition_network.py`: independent current-frame graph computation and provenance.
- `backend/app/api/pressing_lab.py`: additive GET partition-network endpoint, public access bound to immutable published machine receipts. Local reveal gating stays intact.
- `frontend/templates/pressing_lab.html`, partition templates/CSS/JS: add the accepted display to the original replay mode selector and timeline.
- `scripts/prepare_partition_network_release.py`: explicit-file overlay on the verified previous public manifest; all old public data artifacts must remain byte-identical.
- Tests check geometry, native-frame preservation, receipt/cache integrity and public denial of private-review reads/writes.

## 4. Verification and release gate

Required before domain promotion: complete regression tests; every public native frame matches source calculation; both grouping modes and all declared radii/edge lengths; Chinese/English desktop/mobile browser interaction; original replay preserved; private stores excluded. Stage the production build without assigning the production domain, verify that exact build, then promote it. Detailed test counts and deployment identifiers are appended in a verification receipt, not asserted in advance.

## 5. Not done

- No automatic human evaluation, publication of personal practice, SQLite, credentials or runtime stores.
- No best-pass prediction, randomized contraction, minimum-cut inference or block-success claim.
- No reclassification of the unverified historical100-case experiment.
- No changes to old predictive models, default parameters, frozen data or the original replay timeline.

## 6. Next

Review the retained counterexamples manually, separating carrier pressure, interior line proximity and actual outcomes. New tactical hypotheses need a separate protocol; a clearer drawing does not pass a model-validity gate.
