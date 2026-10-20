# Passing structure diagnostic v1

Run 20261021-passing-structure-v1. Exploratory description, not prediction.

All 3024 native frames from 24 previously viewed cases / 3 Metrica matches retained. Local states: {'carrier_separated': 1599, 'ok': 663, 'ball_jump': 9, 'missing_ball': 175, 'incomplete_positions': 481, 'ambiguous_control': 94, 'geometry_unavailable': 3}.

The earlier 100-case SkillCorner claims remain unverified: script, case inventory and row-level artifacts are missing. This batch is not their replication.

Connectivity radius r* = max(MST edge lengths). Also report team depth, width and centroid RMS radius. All roles included; no goalkeeper guessed. 20m controls display grouping only, never the passing candidate set.

Clearance c=||d-b-clip(((d-b)·(r-b))/||r-b||²,0,1)(r-b)||. The 1.5m lane / 2m receiver thresholds are exploratory proximity markers, not interceptions. One-second differences require uninterrupted identity, clock and control eligibility.

Lane-frame readings: 6630; longer than20m: 4248; continuous-vs-interior projection differences: 1493. These are not independent passes.

All failures are retained in frame_metrics.csv. Missing nodes alter the graph; provider smoothing and detection flags are unknown, with no synchronized video. No probabilities, optimal decisions or causal pressing effects are claimed. No training or old-model changes. Private reviews excluded.

Next: recover the original100-case artifacts and review lane plausibility before any prediction study.
