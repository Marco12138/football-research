# Local reception network v1

Status: local exploratory visualization; no prediction, training, human-review submission or publication.
Case: `5ad41431ee0760790fb6`, Metrica Game 3, source batch `20260928-wide-pressure-v1a`.

## Definitions frozen before implementation

Use every native frame and the fixed original carrier as centre. Include every valid observed teammate,
including the goalkeeper; do not infer roles. The graph is undirected:

\[
G_R(t)=(V(t),E_R(t)),\qquad E_R(t)=\{\{i,j\}:i\ne j,\|x_i(t)-x_j(t)\|_2\le R\}.
\]

The default radius is 15 metres, with a 20-metre alternative. Neither is a validated passing-coverage
threshold. First-hop teammates are direct geometric outlets; second-hop teammates have shortest graph
distance exactly two. A player can be outside the centre's radius yet reachable through a teammate.
Every edge between displayed nodes is shown, not just a spanning tree.

A bridge satisfies `components(G - edge) > components(G)`. Test this on the **full observed teammate
graph**, then crop the display to two hops. Otherwise cropping can invent bridges. For a displayed bridge,
list the nodes lost from the root's original connected component if that edge is removed. This is a graph
diagnostic, not a successful defensive block, an optimal pass, or a counterfactual player response.
Unobserved teammates can change bridge status; report incomplete coverage.

Keep opponent-to-segment distance continuous and include endpoints:

\[
u_0=\frac{(d-a)\cdot(b-a)}{\|b-a\|^2},\quad u=\min(1,\max(0,u_0)),\quad c=\|d-a-u(b-a)\|.
\]

Report whether the nearest point is the start, interior or end. Root-edge readings retain the existing
ball-to-receiver definition while control eligibility holds. Peer-edge readings refer to hypothetical
player-to-player segments. Defender proximity never deletes an edge. After loss of the original carrier's
near-ball eligibility, retain player-centred graph geometry but suspend ball-lane interpretation.

## Boundaries and verification

- Current and historical observations only; future labels, camera changes and human opinions cannot change edges.
- Preserve identity failures, missing positions and time anomalies; no coordinate clipping or imputation.
- Both radii use the same frame, coordinates and timestamps. No additional sampling or animation timeline.
- Public mode disables the new endpoint. Local testing uses separate runtime storage and no real reviews.
- Retain all existing modes, frozen source files, judgments and outputs unchanged.
- Test chains, cycles extending beyond the two-hop viewport, deterministic ordering, future invariance,
  receipt gates, unavailable states, endpoint proximity and the real second case.

QA outcomes are recorded separately after execution; this document does not register a predictive success gate.
