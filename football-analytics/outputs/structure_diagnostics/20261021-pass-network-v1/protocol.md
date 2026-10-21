# Actual pass and partition-network comparison v1

Status: additive exploratory display protocol, fixed before this batch is computed.
No prediction, training, success-rate estimate or change to old gates. The three
already viewed counterexample candidates are not an independent test set.

## Scope and selection

Use the existing frozen Metrica cases, in this review order:
`81f26dd0c73b35ecfbf8`, `5ad41431ee0760790fb6`, `1b40e8895a7d08f3e750`.
Retain every pass/possible-failed-pass record and every unavailable comparison.
Use the existing lane-evidence alignment: last native frame strictly before the
event, lag <= 0.08 seconds, confirmed event alignment. Never choose a more
favourable earlier frame. Receiver identity is a retrospective label, available
only after reveal; it is not used to build the graph or origin judgment.

## Fixed settings and quantities

Reuse partition-network-display-v1 unchanged: local grouping radius R in {15,20}
metres or goal-centred R in {30,40,50}; independent edge limit L in {15,20}; rules
original / exclude interior proximity <=0.5m / <=2m. All valid observed teammates
remain, including the goalkeeper. Endpoint pressure does not remove an edge.
Compare all 30 configurations per pass, without selecting a winning rule.

For each configuration report actual-pair length, edge present/retained/excluded,
bridge membership, cross-group membership, fixed-partition crossing count,
and whether it is the sole retained cross-group edge. Empty groups are N/A.
A bridge is an edge whose removal disconnects its endpoints, not a good pass.
Also report exact unit-capacity s-t edge connectivity for the actual endpoints.
This is a retrospective structural query, not an ex-ante target selection.

Remove the actual direct edge and test whether the receiver remains reachable.
Enumerate simple alternative paths with at most three edges (two intermediate
teammates), sorted by hop count, total length, then stable IDs. Display at most
five; report total bounded count and unrestricted shortest alternative hop count.
No bounded path does not imply no longer path. These are simultaneous-position
graph routes, not predicted ball trajectories, pass probabilities or best choices.
Return per-leg length and opponent readings for each displayed path.

Player-centre graph lines and ball-to-receiver lane-evidence readings remain
separate; do not silently treat their distances as interchangeable. Missing
defenders, identities, invalid time, missing ball or control ambiguity stay visible.

## Outputs and privacy

Append-only run directory with source/code/protocol hashes, JSON, CSV and report.
No overwriting frozen artifacts. Existing private review form remains manual and
pending; this module has no write operation. Public/private review boundaries
remain unchanged. No automatic GitHub push or deployment in this local iteration.

## Verification

Check deterministic paths/bridges/cuts, exclusion nesting, absent and long edges,
empty groups, future-frame invariance of pre-event geometry, exact source hashes,
reveal gating, caching, stale-response prevention, all three real cases, bilingual
labels, original replay and desktop/mobile layout. No new scientific pass gate.
