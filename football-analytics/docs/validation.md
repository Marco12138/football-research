# Calibration Library, Dataset Expansion, and v2 Validation

Validation date: 2026-08-01

## Calibration Library

- Path: `var/calibration_library.json` (local runtime artifact)
- Completed tracking revisions: 18
- Source analyses: 12
- Position groups: goalkeeper, center_back, fullback, midfielder, winger, forward
- Player-revision samples: 30 / 61 / 60 / 63 / 70 / 46 respectively
- Build limitations: none

The library is provenance-labelled and does not copy raw tracking frames. Metrica
anonymous samples remain unassigned when a position group cannot be evidenced.

## Expanded Evidence

- SkillCorner tracking matches: `1886347`, `2017461`, `2015213`, `2013725`
- StatsBomb tuning matches: Euro 2024 `3930166`, `3930159`
- Fixed independent matches: World Cup 2022 `3869685`, Bundesliga `3895158`
- Unique matches in the deduplicated evaluation: 8

The four SkillCorner windows contain 291 scored Shot/Pass research cards. The
repeatable audit in `outputs/evaluation/tracking-keyframe-audit.json` confirms
291/291 available v2 key frames, 20–22 visible players per frame, and tracking
calibration provenance for every card.

## Deduplicated Latest-Revision Evaluation

- Raw event/model rows: 2,170
- Unique events after match/event/model deduplication: 1,151
- Duplicate rows excluded: 1,019
- v1: 647/1,151, 56.21%
- v2 using each match's latest immutable revision: 732/1,151, 63.60%
- Descriptive difference: +7.39 percentage points
- Skipped revision errors: 0

Split results:

| Split | Matches | Events | v1 | latest-revision v2 |
|---|---:|---:|---:|---:|
| Tuning | 5 | 574 | 54.53% | 61.67% |
| Independent evaluation | 2 | 500 | 59.20% | 66.00% |
| Diagnostic | 1 | 77 | 49.35% | 62.34% |

## Parameter Sensitivity and Gate

Nine deterministic candidates were evaluated on the tuning split only. The
best candidate was `lambda_1_8`:

- controlled baseline v2 (`lambda=1.5`) on the independent set: 64.80%
- tuning v2: 369/574, 64.29%
- independent baseline v2: 64.80%
- independent candidate v2: 67.20%
- independent same-rule v1: 59.20%

The candidate passed both acceptance rules: it did not reduce independent v2
performance and remained no worse than v1. New analyses therefore default to
v2 with `lambda=1.8`. Explicit v1 remains available, and immutable historical
revisions retain their recorded parameters.

## Interpretation Boundary

The evaluation predicts which team has greater model control at the evidenced
next-touch location. It is a descriptive consistency check, not a causal test,
player rating, or probability forecast. Tracking provider limitations,
incomplete 360 visibility, event proxies, and correlated match situations still
apply.

## Regression

- Explicit `model_version="v1"` retains the pre-v2 real-sample hash regression.
- Per-cell v2 player probabilities sum to one within `1e-6`.
- Expanded tracking key frames do not interpolate positions or anonymous IDs.
- Existing API fields retain their meanings; split and tuning evidence use new
  additive fields and artifacts.
