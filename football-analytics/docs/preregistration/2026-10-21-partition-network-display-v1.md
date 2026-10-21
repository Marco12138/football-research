# Partition reception network: local exploratory display v1

This is an additive display protocol, not a predictive experiment or a scientific gate.
Keep the existing source batches, model parameters, judgments and reception network unchanged.
No deployment, Git push, training, random contraction or human-review submission is authorized here.

## Definitions fixed before inspecting the new diagnostic

- Use the existing frozen Metrica cases, native frames and stable IDs. Default case:
  `5ad41431ee0760790fb6`. Never use the future receiver or outcome to construct a graph.
- Include all valid observed teammates, including the goalkeeper. Missing players remain missing.
- Build undirected player-centre edges with length at most L, L in {15, 20} metres, default 20.
  L is separate from the grouping radius. Keep both groups, not only local candidates.
- Carrier-centred partition: A is within R of the original carrier's current position,
  R in {15, 20} metres, default 15. If the original carrier no longer passes the existing
  near-ball gate, call this a player-centred partition, not current possession.
- Goal-centred partition: A is within D of the opposing goal centre, D in {30, 40, 50}
  metres, default 40. These are uncalibrated display choices. Existing extracts are already
  rotated to attack +x by `wide_pressure.playback_case`; goal=(105,34). Unknown direction
  provenance disables goal grouping. Do not rotate these extracts a second time.
- The two groups are fixed before counting crossing edges. Report fixed-partition cut size,
  NOT a minimum cut. No claim about optimal passing, transfer success or probability.
- Compare the unchanged graph with two hypothetical exclusions on the SAME frame and edge set.
  For each defender d and edge [a,b], u=((d-a).(b-a))/||b-a||^2 and
  c=||d-a-clip(u,0,1)(b-a)||. Retain endpoint proximity separately. Exclude an edge only
  when some observed defender has 0<u<1 and c<=tau, tau in {0.5,2} metres.
  Find the nearest interior defender independently of the nearest endpoint defender.
  Zero-length edges and absent opponents are unassessable, not guaranteed open.
- Show excluded edges as faded dashed geometry, never erase the source graph. All variants
  use the full observed graph for root reachability and bridge tests. Missing opponents
  can conceal proximity; counts are conditional on observed positions.
- Display retained crossing edges, removed crossing edges, root-reachable teammates,
  lost reachability and full-graph bridges. Empty groups are explicitly not applicable.
- Preserve original replay clock, controls and subsequent event display. Actual pass labels
  are revealed observations, not graph inputs. No opinions are auto-filled.

## Verification

Test fixed partitions vs mincut, independent grouping/edge radii, threshold nesting,
endpoint/interior separation, duplicate coordinates, missing identities/positions,
future invariance, deterministic ordering, receipt gating, versioned cache, native chunks,
same-time UI switches, old modes, both languages, desktop/mobile and no review writes.
Record real-case results and screenshots in a new local output directory after verification.
