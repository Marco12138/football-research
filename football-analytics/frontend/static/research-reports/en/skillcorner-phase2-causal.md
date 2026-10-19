# Historical SkillCorner defensive-interaction Phase 2 replication: causal run

> English translation of a frozen historical report, not a new experiment or a change to its gate. Dates, pending reviews, and pass/fail statements describe the original run. No new validation, model fitting, or private review records are included.
> [Original Chinese report](https://football-research-neon.vercel.app/api/football/research/reports/skillcorner-phase2-causal?lang=zh-CN). Source SHA-256: `dec5f6ef5df77f4015af87796892f512de18ff314ddb75c1133fb1d4b901576f`. Translation release: `2026-10-19`.

## Research design

This historical run uses 10 open SkillCorner A-League matches. The six-component structure matches Metrica, but all scale selection, coefficient fitting, and leave-one-out validation are performed independently within SkillCorner, without pooling Metrica samples.

## One-second position prediction

- Mean constant-velocity baseline RMSE: 0.9054 metres.
- Mean Phase 2 RMSE: 0.8658 metres.
- Phase 2 RMSE when the target defender is detected at both endpoints: 0.9750 metres.
- Evidence gate recorded in this historical report: **passed**.

## Cross-source agreement

- Comparable coefficient pairs: 30.
- Coefficient-sign agreement: 86.7%.
- Ablation-ranking Spearman: 1.000.

These results address structural replication in another source; they do not prove that the six components are physical forces or causal mechanisms.

## Data boundaries

- SkillCorner is broadcast tracking and includes provider-extrapolated positions outside the detected camera view.
- Detected-target results verify endpoint visibility only; surrounding scene players may still include provider extrapolation.
- Position labels come from the SkillCorner roster taxonomy mapped to six broad project groups.
- Coefficient signs and ablation order are descriptive replication evidence, not causal proof of physical forces.
- Metrica and SkillCorner are never pooled for fitting or validation.
