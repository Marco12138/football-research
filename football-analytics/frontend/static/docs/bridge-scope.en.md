# Bridge scope and dynamic structure diagnostics

Release status: code and methods, not new training or predictive validation. PFF clips, coordinates and case-level derived results without publication authorization, personal practice records and human reviews are excluded.

## Fix the graph before interpreting bridges

At one native timestamp, nodes are teammates passing the identity, position-source and quality rules:

\[
G_R=(V,E_R),\qquad E_R=\{\{i,j\}:0<\|x_i-x_j\|\le R\},\quad R\in\{15,20\}\ \mathrm m.
\]

The root-centred two-hop induced graph is
\(L=G_R[\{v:d_{G_R}(root,v)\le2\}]\). Two hops count edges, not metres. A full-pitch viewport and the graph's eligible-node scope are separate controls.

Writing \(c(G)\) for component count:

\[
B(G)=\{e\in E(G):c(G-e)>c(G)\},\qquad
B(G_R)\cap E(L)\subseteq B(L).
\]

Proof: after deleting an edge, a remaining path between its endpoints forms a cycle with that edge; no component splits. Every local bypass is also a full-graph bypass. Consequently a full bridge retained locally stays a bridge, but the converse need not hold: the local graph may omit required bypass nodes. Outputs separate full bridges, local-only bridges, bridges outside the display and deterministic bypass paths.

**Synthetic example, not match evidence**: the seven-cycle `0-1-2-3-4-5-6-0` has no full bridges. The two-hop graph around 0 retains 0,1,2,5,6; all four edges become local bridges. Full bypasses visit 3 and 4. This is scope truncation, not a demonstrated defensive block.

A bridge is not a general minimum cut. In a connected graph it gives a size-one cut; a disconnected graph can have global cut zero, and other cuts may merely isolate one player. Such degeneracies remain reported, not converted into best-pass recommendations.

## Why a network changes

Replay separates four potentially simultaneous phenomena; they are not an additive causal attribution:

1. Recorded coordinate changes under the same identity and source status. These are not automatically video-verified physical movement.
2. Node entry/exit due to visible-to-estimated transitions, missing identity or quality holds.
3. Edges crossing the 15 m or 20 m distance threshold.
4. Existing edges entering/leaving the two-hop display scope.

Common-eligible-identity comparisons diagnose coverage sensitivity, not which defender caused a bottleneck. Raw/provider-smoothed comparisons remain available; smoothing is not noise-free truth and held coordinates are not new movement. Warnings account for audited update cadence, without deleting earlier anomalies or counterexamples.

## Comparing a recorded pass

Events supply retrospective actor, receiver and outcome labels only. Geometry uses a same-period native frame strictly before the event and no more than 0.05 s earlier. If the event excerpt lacks receiver ID, only a unique exact name match in the current same-team roster is accepted; ambiguous cases remain unavailable.

For ball or actor position \(b\), receiver position \(r\), and defender position \(d\):

\[
u=\operatorname{clip}\left(\frac{(d-b)\cdot(r-b)}{\|r-b\|^2},0,1\right),\qquad
c=\|d-b-u(r-b)\|\quad[\mathrm m].
\]

Degenerate segments are unavailable. Endpoint and interior proximity are reported separately. Actor-to-receiver, ball-to-receiver and the fixed off-ball player's hypothetical outlet are distinct segments, not interchangeable observed ball paths. Both radii use the same pre-event frame and source rules. Later outcomes never enter graph construction or automatic reviews.

## Optional spatial-layer assumptions

Local code also retains grid clearance and nominal arrival time: \(T(x)=0.4+\min_i\|x-p_i\|/6\) seconds. The 0.4 s reaction, 6 m/s speed and 3 m grid are uncalibrated display assumptions, not measured professional-player parameters. Grid min-cut uses an explicitly artificial clearance capacity and retains terminal-local cuts. It is not a detected defensive line or the same quantity as a teammate-graph bridge.

## Reading route and evidence boundaries

Read [coordinate-update methods](coordinate-quality.en.md), then compare graph scopes at an identical instant and eligible population, then inspect previously authorized public pass examples. Graph reachability is not pass feasibility; lane proximity is not a successful block. The historical 100-case experiment remains unverified. No training, default-model upgrade, research-gate promotion or publication of PFF examples is included.
