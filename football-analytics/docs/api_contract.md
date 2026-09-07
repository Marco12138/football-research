# Football Analysis API Contract

Base path: `/api/football/analyses`

## Create

`POST /api/football/analyses`

Multipart fields:

- `events_file`: required unless `sample_id` is supplied
- `matches_file`, `lineups_file`, `three_sixty_file`: optional JSON
- `sample_id`: `leverkusen-dortmund-3895158`
- `match_id`: required when matches metadata contains multiple matches
- `preset`: `full_match`, `first_half`, `second_half`, or `custom`
- `start_second`, `end_second`, `possession_id`: optional filters
- `declared_provider`, `declared_data_type`: required provenance declaration
  for user uploads; the current analyzer accepts StatsBomb events
- `source_url`, `source_terms`: optional source and authorization evidence
- `public_distribution_allowed`: defaults to `false`

Returns HTTP 202 with `analysis_id`, status, revision, and stable links.

## Status and history

- `GET /api/football/analyses`
- `GET /api/football/analyses/{analysis_id}`

Statuses: `queued`, `running`, `completed`, `failed`.

## Results

`GET /api/football/analyses/{analysis_id}/results`

Returns match metadata, segment, data quality, capabilities, provenance, metrics,
visualization descriptors, Interaction Field arrays, rule-based findings, and
limitations. Every completed analysis has a `provenance` object:

```json
{
  "provider": "StatsBomb",
  "competition": "FIFA World Cup",
  "season": "2022",
  "source_url": "https://github.com/hudl/open-data",
  "downloaded_at": "2026-07-30T...",
  "license_or_terms": "StatsBomb Open Data terms...",
  "data_level": "events_and_freeze_frames",
  "historical_proxy": true,
  "public_distribution_allowed": true,
  "known_limitations": []
}
```

Coach-facing metric additions are backward-compatible keys under `metrics`:

- `teams[].xg`
- `teams[].progressive_passes`
- `teams[].final_third_entries`
- `teams[].turnovers_leading_to_shot`
- `halves[]`
- `key_moments[]`
- `key_moment_research_cards[]`
- `brief_key_moments[]`
- `key_moment_score_config`
- `player_profiles[]`

Provider xG remains `null` when shots exist but the source supplies no xG.
Progressive passes and final-third entries count completed passes only.
Turnover-to-shot attribution uses the nearest qualifying opposition turnover
within 15 seconds and counts each shot once.

Each research card adds `importance_score`, `score_breakdown`, `reason_codes`,
`reason_labels`, `context_before_seconds`, `context_after_seconds`,
`possession_id`, `summary`, and `data_notes`. The total score must equal the
sum of `score_breakdown`. Cards are ordered by descending score, then elapsed
match time and event ID for deterministic ties. The score is a transparent
review heuristic, not a learned probability.

## Dataset catalog

- `GET /api/football/datasets`
- `POST /api/football/datasets/{dataset_id}/download`
- `POST /api/football/datasets/{dataset_id}/analyses`
- `GET /api/football/world-cup-2026`

The catalog returns provider capabilities and an `analysis_features` map. User
interfaces must use those booleans instead of provider-name checks. Download
and analysis endpoints accept only allow-listed public datasets. The FIFA
official reference has no raw-download action and is never scraped.

`POST .../analyses` currently supports:

- `statsbomb-world-cup-2022`
- `statsbomb-euro-2024-3930166`
- `statsbomb-euro-2024-3930159`
- `metrica-sample-game-1`
- `metrica-sample-game-2`
- `skillcorner-match-1886347`
- `skillcorner-match-2017461`
- `skillcorner-match-2015213`
- `skillcorner-match-2013725`

The StatsBomb example is always labeled `World Cup 2022 — Historical Proxy`.
Metrica is always anonymous. SkillCorner player names come from the provider's
match roster and retain the provider's disclosed identity-accuracy limit.

## Legacy event-snapshot animation

`GET /api/football/analyses/{analysis_id}/animation?revision=1`

Returns chronologically ordered StatsBomb 360 event snapshots for browser
playback. Each frame includes the observed player positions, event and match
clock metadata, ball position, and a low-resolution scalar advantage field.
The response does not interpolate positions between observed events.
When an external 360 row is absent, a provider-supplied
`shot.freeze_frame` may supply the exact shot snapshot. It is not used to
interpolate adjacent moments.

Animation artifacts are built lazily, cached with the immutable analysis
revision, and capped at a 60 × 40 grid to control browser payload and rendering
cost.

This compatibility endpoint returns the complete legacy event-snapshot payload.
New clients should use the manifest and chunk endpoints below.

## Dense event segment

`GET /api/football/analyses/{analysis_id}/dense-segment`

Query parameters:

- `revision`: optional completed revision; defaults to the latest revision
- `event_id`: required anchor event UUID
- `before_seconds`: defaults to `10`, range `0-30`
- `after_seconds`: defaults to `2`, range `0-30`

This endpoint reloads the revision's original events and StatsBomb 360 inputs.
It does not use the 200-frame full-match sample and does not resample the
selected interval. Identical snapshots at the same exact elapsed time and with
the same position set are deterministically deduplicated. Their associated
event IDs remain in `linked_event_ids`, and the complete unsuppressed sequence
remains in `event_chain`.

The response includes:

```json
{
  "analysis_id": "...",
  "revision": 1,
  "anchor_event_id": "...",
  "anchor_timestamp": "00:33:45.739",
  "window_start": 4715.739,
  "window_end": 4727.739,
  "data_mode": "dense_event_snapshot",
  "frame_count": 12,
  "distinct_timestamp_count": 12,
  "maximum_gap_seconds": 5.099,
  "average_gap_seconds": 0.898909,
  "frames": [],
  "event_chain": [],
  "coverage": {},
  "limitations": []
}
```

Each frame records its provider source, exact fractional match time, linked
events, independent player points, ball/event coordinates, visible area,
independently calculated scalar field, and the exact gap from the previous
observation. Every default frame is `is_observed=true` and
`is_interpolated=false`.

`coverage` separates StatsBomb 360 frames from
`embedded_shot_freeze_frame` fallbacks and reports visible-player ranges,
actor-name coverage, anonymous-player observations, deduplication counts,
gaps, and whether continuous tracking exists. A unique anonymous-player count
is deliberately unavailable because anonymous points are never identity-matched
between snapshots.

When neither StatsBomb 360 nor an embedded shot freeze frame is available, the
endpoint returns `status=insufficient_data`, the event chain, zero frames, and
a readable reason. Unknown analyses, revisions, and event IDs use the standard
error envelope.

## Key-frame pitch control v2

`GET /api/football/analyses/{analysis_id}/keyframes/{event_id}/pitch-control`

Query parameters:

- `revision`: optional completed revision; defaults to latest
- `model_version`: `v1` or `v2`, defaults to `v2`
- `impute_missing`: defaults to `false`

The endpoint reloads the immutable revision input and calculates one observed
key frame independently. It does not use the full-match `max_frames=200`
sample. `v2` returns one cell-wise arrival-time softmax layer per visible
player, team sums, and `home_field - away_field`. `v1` returns the existing
Gaussian layer calculation on the same frame for comparison.

The response adds only this new contract and does not change `/results`:

```json
{
  "analysis_id": "...",
  "revision": 1,
  "event_id": "...",
  "model_version": "v2",
  "frames": [],
  "players": [
    {
      "id": "...",
      "name": null,
      "team": "...",
      "imputed": false,
      "observed": true,
      "stable_identity": false,
      "imputation_method": null,
      "reference_frame_gap_seconds": null,
      "uncertainty_radius": null,
      "identity_assignment": null,
      "calibration": {"source": "global_default"},
      "layers": {"control": []}
    }
  ],
  "home_field": [],
  "away_field": [],
  "advantage_field": [],
  "calibration_source": "position_prior",
  "visible_player_count": 11,
  "observed_player_count": 11,
  "total_expected": 22,
  "imputation_provenance": {
    "requested": false,
    "applied": false,
    "primary_method": null
  },
  "parameters": {},
  "quality": {},
  "limitations": []
}
```

For StatsBomb analyses, `impute_missing=false` preserves the observed snapshot
unchanged. With `impute_missing=true`, imputation is only supported when the
lineup intervals identify 11 active players for each team. A locally trained,
offline-gated role model is preferred; a recent identity-supported actor
position remains the stronger temporal anchor, and an unavailable or rejected
role library falls back to L0 dead reckoning. Every added point remains
`imputed=true` and includes its method, uncertainty, identity-assignment
boundary, and top-level provenance. Anonymous visible 360 points are not renamed
or linked across snapshots.

The model artifact is accepted only when the SkillCorner artificial-mask gate
and the fixed StatsBomb downstream gate pass. Current descriptive evidence and
limitations are documented in `docs/imputation.md`; passing these checks does
not make an imputed point an observed off-camera location.

Each player calibration may additionally contain a provenance-preserving
`blend` object:

```json
{
  "blend": {
    "match_samples": {"effective_speed": 1500, "reaction_time": 15},
    "prior_samples": 20.0,
    "library_position_group": "goalkeeper",
    "library_used": true,
    "library_medians": {
      "effective_speed": 1.78856,
      "reaction_time": 2.25
    }
  }
}
```

Tracking calibrations also expose `detected_sample_count`,
`extrapolated_sample_count`, and nullable `downgraded_reason`. SkillCorner
players with `observed=false` are provider-extrapolated positions, not silent
application interpolation. They remain in the unchanged team-field formula and
are visually de-emphasized in the browser.

The optional library is built only from completed local tracking revisions.
Missing or invalid libraries preserve original calibration behavior and add a
limitation instead of failing the endpoint.

## Latest evaluation

```text
GET /api/football/evaluation/latest
```

Returns the latest v1/v2 sample count, hit rate, Wilson 95% interval,
descriptive difference, artifact paths, evidence limitations, and deduplicated
`tuning` / `independent_evaluation` / `diagnostic` summaries. It also reports
raw rows, unique events, unique matches, and excluded duplicate rows. A missing
evaluation artifact returns the standard 404 error envelope.

The summary additionally contains `touch_player_observation` with
`observed`, `extrapolated`, and `unknown` tiers, plus
`overall_excluding_extrapolated_touch`. Every tier reports v1/v2 hits, sample
count, hit rate, and Wilson 95% interval.

StatsBomb 360 anonymous points are not matched across events. Missing-player
imputation is supported only where stable tracking identities exist. Any
imputed player is explicitly marked and uses 70% of the calibrated effective
speed. Provider position, global-default, and tracking parameter sources remain
visible in both the player records and top-level provenance.

## Continuous tracking upload

`POST /api/football/analyses/{analysis_id}/tracking`

Multipart fields:

- `tracking_file`: required UTF-8 long-format CSV, maximum 100 MB
- `revision`: optional completed revision
- `interpolate_short_gaps`: defaults to `false`
- `max_interpolation_gap_seconds`: defaults to `0.12`
- `max_gap_seconds`: defaults to `0.20`
- `smoothing_window`: odd integer, defaults to `3`
- `max_speed_mps`: defaults to `12.0`
- `chunk_duration_seconds`: bounded to `5-15`, defaults to `10`

The response includes `data_mode=continuous_tracking`, a data-quality report,
capability matrix, and manifest URL. The accepted source CSV is retained once
inside the selected private revision. A rejected upload does not replace the
previous valid tracking source.

`GET /api/football/analyses/{analysis_id}/tracking/quality?revision=1`

Returns frame-rate, missing-frame, duplicate, coordinate, jump, ball, player,
team, interpolation, kinematics, warning, and capability evidence. A missing
tracking source returns the standard error envelope.

## Strong kinematic null evidence

`GET /api/football/evaluation/strong-kinematic-null`

Returns the compact, public research payload for the preregistered comparison
between CV, learned damping, raw/shrunk CA, the general kinematic null, and the
nested Phase-1/Phase-2 interaction models. The payload includes provider-
separated complete-match folds, ten-second paired block intervals, single-
factor diagnostics, empirical-range coverage, stream-decimation evidence,
explicit limitations, and the current strict-gate status.

The response includes a SHA-256 `data_revision`, an `ETag`, and
`X-Research-Data-Revision`. Conditional requests with a matching
`If-None-Match` return `304`. Detailed row-level coefficients remain in local
CSV artifacts and are not sent in this bounded public response.

## Defensive Interaction Phase 2

`GET /api/football/analyses/{analysis_id}/defensive-interaction?revision=1`

This research endpoint is intentionally restricted to
`metrica-sample-game-3`. It loads the pre-evaluated Phase-2 sequence built
from the three anonymous Metrica samples and refuses to pool coefficients
with StatsBomb or SkillCorner analyses.

The response includes `analysis_id`, `revision`, the 81-frame observed key
sequence, per-frame players and ball, a 2-metre pitch-control grid, six fitted
defensive interaction components, observed and predicted endpoints, selected
defender, model parameters, independent-test/CV gate evidence, Game-3
leave-one-term-out `evaluation.ablation` rows, provenance, and limitations.
Each defender force row also includes `top_opponents`, resolved from the
same observed frame without inferring identities across frames. Every sequence
frame has `is_observed=true` and
`is_interpolated=false`.

The endpoint does not change the existing `/results`, animation, dense
segment, or key-frame pitch-control contracts. Unsupported providers return
the standard validation error instead of silently reusing Metrica outputs.

## Chunked animation

- `GET /api/football/analyses/{analysis_id}/animation/manifest?revision=1`
- `GET /api/football/analyses/{analysis_id}/animation/chunks/{chunk_id}?revision=1`

The manifest chooses `continuous_tracking` when a valid tracking source exists
for the revision; otherwise it returns `event_snapshot`. It describes:

```json
{
  "analysis_id": "...",
  "revision": 1,
  "data_mode": "continuous_tracking",
  "total_frames": 251,
  "observed_frames": 250,
  "interpolated_frames": 1,
  "estimated_fps": 25.0,
  "chunks": [
    {
      "chunk_id": "tracking-00000",
      "start_time": 0.0,
      "end_time": 9.96,
      "frame_count": 250,
      "uncompressed_bytes": 123456,
      "url": "/api/football/analyses/.../animation/chunks/tracking-00000?revision=1"
    }
  ],
  "capabilities": {},
  "quality": {},
  "model_parameters": {},
  "limitations": []
}
```

Chunk IDs are allow-listed by the selected manifest. Continuous chunks contain
unified players, ball, observed/interpolated flags, optional event metadata,
independent scalar fields, and optional motion-vector grids. Responses use gzip
when the client advertises support.

`GET /api/football/analyses/{analysis_id}/animation/chunks/{chunk_id}` accepts
an optional `impute_missing` query parameter (default `false`). With
`impute_missing=false` the response is the stored revision chunk unchanged.
With `impute_missing=true` and `data_mode=event_snapshot`, each frame is filled
to 22 players under the same L1/L0 policy as the key-frame endpoint: a locally
trained, offline-gated role model is preferred, a recent identity-supported
actor position remains the stronger temporal anchor, and an unavailable or
rejected role library falls back to L0 dead reckoning. Added players carry
`imputed=true`, `observed=false`, `imputation_method`, `uncertainty_radius`,
and a 0.7x `effective_speed` discount, and the frame scalar difference layer is
recomputed including those discounted players. Frames that cannot confirm two
complete 11-player lineups are returned unchanged. The chunk adds top-level
`impute_missing`, `imputation` provenance, and `limitations` fields, plus
per-frame `visible_player_count`, `imputed_player_count`, and `total_expected`.
The stored chunk is never modified; the augmented copy is cached under a
fingerprinted key so repeat requests cost the same as the observed-only path.
For `continuous_tracking` manifests the parameter is accepted but the chunk is
returned unchanged.

## Human model feedback

- `POST /api/football/analyses/{analysis_id}/model-feedback`
- `GET /api/football/analyses/{analysis_id}/model-feedback?revision=1`

Request:

```json
{
  "revision": 1,
  "frame_id": "1204",
  "start_time": 48.16,
  "end_time": 58.16,
  "model_parameters": {},
  "rating": "partially_matches",
  "notes": "The central overload is plausible; the weak-side space is overstated."
}
```

Allowed ratings are `matches_tactical_intuition`, `partially_matches`,
`does_not_match`, and `insufficient_data`. A frame ID or start time is required.
Feedback is immutable review evidence associated with one revision. It is not a
scientific-validation result and does not alter the analysis output.

## Report and figures

- `GET /api/football/analyses/{analysis_id}/report?format=markdown`
- `GET /api/football/analyses/{analysis_id}/report?format=json`
- `GET /api/football/analyses/{analysis_id}/key-moments.csv?revision=1`
- `GET /api/football/analyses/{analysis_id}/figures/{filename}?revision=1`

Uploaded JSON is private and is never served through a static-files mount.
The key-moment CSV is generated from the selected immutable revision and joins
current human-review status by event-backed `frame_id`.
The printable coach brief is a frontend route:
`GET /analyses/{analysis_id}/brief`.

## Recalculate

`POST /api/football/analyses/{analysis_id}/recalculate`

```json
{
  "segment": {
    "preset": "custom",
    "start_second": 2400,
    "end_second": 3000
  },
  "interaction_field": {
    "grid_x": 60,
    "grid_y": 40,
    "influence_radius": 7.0,
    "decay_exponent": 2.0,
    "max_frames": 200
  }
}
```

Each recalculation creates a new revision and retains previous artifacts.

## Error envelope

```json
{
  "error": {
    "code": "invalid_request",
    "message": "Human-readable explanation",
    "field": null,
    "hint": "Actionable correction"
  }
}
```
