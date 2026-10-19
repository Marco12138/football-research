# Marking-network research: source-separated description and threshold sensitivity

> English translation of a frozen historical report, not a new experiment or a change to its gate. Dates, pending reviews, and pass/fail statements describe the original run. No new validation, model fitting, or private review records are included.
> [Original Chinese report](https://football-research-neon.vercel.app/api/football/research/reports/marking-network?lang=zh-CN). Source SHA-256: `2e25fc16b0ba454d3669f35b728df08365b5cbecbc7b4f9242d49c9ba8c19c8f`. Translation release: `2026-10-19`.

## Research scope

This layer extends Phase 2's individual local influences into mesoscopic bipartite relationships, then aggregates coordination, target similarity, and information entropy. It does not replace the displacement-prediction model.

An instantaneous proxy edge requires defender-attacker distance at most R, both speeds above the lower bound, and velocity-direction angle at most Theta. Defaults are R=5m and Theta=30 degrees. Velocity is fitted only from current and past positions.

## Source-separated results

> **Public correction (2026-08-24):** 2.62 and 2.12 are raw mean edge counts without visible-player normalization. They support only within-source description, not cross-source tactical comparison. Normalized edge densities are 2.162% and 4.535%, reversing the comparison. That reversal is still affected by source, field of view, and detection mechanisms and cannot be interpreted as a real tactical difference.

- **Metrica:** 3 matches; 2.62 proxy edges per snapshot on average, mean edge density 2.162%, 91.3% of snapshots with edges, mean target entropy 0.497.
- **SkillCorner:** 10 matches; 2.12 proxy edges per snapshot on average, mean edge density 4.535%, 75.7% of snapshots with edges, mean target entropy 0.503.

Metrica and SkillCorner are never pooled for training or a single conclusion. SkillCorner uses only supplier-observed points with `is_detected=true`.

## Visibility normalization

SkillCorner's mean absolute edge count is -18.9% relative to Metrica. Dividing by all possible attacking-defending pairs in the current snapshot gives an edge-density difference of +109.7%. The difference does not shrink after normalization, so visible-player counts alone cannot explain it; within-source validation is still needed.

## Threshold sensitivity

A total of 117 source/threshold combinations were run. Counts rise as distance/angle thresholds relax, mechanically by definition. The research question is stability of player rankings and within-source structure, not finding the most favorable threshold.

Metrica fails the ranking gate but passes the entropy-stability gate. SkillCorner passes the ranking gate but fails the entropy-stability gate. Threshold sensitivity of absolute edge levels is definitional and is not itself evidence of stability.

## Construct validity and event alignment

Twelve candidate set-piece, shot, duel, or recovery scenarios were generated. There are currently 0 valid human reviews; gate status is `pending_or_failed`. Unreviewed candidates are not supporting evidence.

The prespecified human-review criterion requires at least 12 valid ratings and at least 70% judged consistent/partially consistent. Failure keeps cross-layer analysis blocked and requires review of distance/direction thresholds, low-speed exclusion, and temporal smoothing. Re-evaluation requires a new independent candidate set; another disclaimer is not enough to continue using the original algorithm.

Across the three Metrica matches, 694 primary-target switches were identified; 61.1% occur within 1.0 second before/after match events checked by the alignment audit. This measures temporal correspondence, not event-caused switching.

## Cross-layer preregistration status

- Status: `blocked_by_construct_validity_gate`.
- Primary hypothesis: Phase-2 threat-opponent constraint is positively associated with marking-proxy duration within each provider.
- Confirmatory Phase 2/marking-network correlations are neither run nor reported before the human construct-validity gate passes.

## Method boundaries

- Edges are behavioral proxies from proximity and direction agreement, not coaching instructions, psychological intent, or tactical causality.
- Direction is unstable at low speed; corresponding nearby pairs are explicitly excluded and counted.
- Metrica identities are anonymous channels. SkillCorner broadcast reconstruction has visibility and detection errors.
- No framewise human marking ground truth exists, so only descriptive stability and threshold sensitivity are reported, not accuracy.
- Accumulated duration approximates discrete sampling intervals, not complete human labels at 25/10 fps.

## Three-level research framework

1. Micro: Phase 2 ball-carrier, opponent, teammate, goal-side, formation, and inertia proxies.
2. Meso: marking edges, target switches, and multi-player coordination.
3. Macro: accumulated target-allocation similarity, coordination structure, and target entropy.
