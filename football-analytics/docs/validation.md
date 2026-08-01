# Calibration Library + v2 Evaluation Validation

Validation date: 2026-08-01

## Calibration Library

- Path: `var/calibration_library.json`
- Completed local tracking revisions: 14
- Source analyses: 8
- Position groups: goalkeeper, center_back, fullback, midfielder, winger, forward
- Goalkeeper player-revision samples: 22
- Center-back samples: 44
- Fullback samples: 44
- Midfielder samples: 55
- Winger samples: 44
- Forward samples: 33
- Build limitations: none

The source revision count equals the currently discoverable completed tracking
revisions with a retained `tracking/source.csv`. Metrica anonymous samples are
registered as source revisions but are not assigned a fabricated position group.

## SkillCorner Key Frame

- Analysis: `73204384-9a08-4b73-8873-76f400e5c097`
- Revision: 7
- Event: `8_32`
- Visible players: 22/22
- Calibration source: tracking
- Library used: true
- Prior strength: 20 equivalent samples
- Every player calibration contains a `blend` record
- Example goalkeeper speed: match 1.813305, library median 1.788560,
  blended 1.812979
- Example goalkeeper reaction time: match 2.000000, library median 2.250000,
  blended 2.142857

The blended values fall between the match estimate and the library median.

## Evaluation

- Output: `outputs/evaluation/latest.json` and `latest.md`
- Included analysis revisions: 12
- Providers: SkillCorner and StatsBomb
- Distinct match IDs: 1886347, 3869685, 3895158
- Eligible samples per model: 1013
- v1: 578/1013, 57.1%, Wilson 95% 54.0%-60.1%
- v2: 639/1013, 63.1%, Wilson 95% 60.1%-66.0%
- Descriptive difference: +6.0 percentage points
- Skipped revision errors: 0

SkillCorner contributes eligible pass-recipient observations; StatsBomb samples
include the Leverkusen-Dortmund match and Argentina-France match. Repeated local
revisions may represent the same underlying match and are therefore correlated.
The result is comparative model evidence, not proof of scientific validity.

## Regression

- The StatsBomb sample key-moment counts remain unchanged.
- v1 retains the pre-v2 numerical hash regression test.
- Existing API fields retain their original meaning; library evidence appears
  only in new `calibration.blend` and provenance fields.
