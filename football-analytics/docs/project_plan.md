# MVP Delivery Record

## Completed

### Phase 1: architecture review

- Confirmed that the parent workspace has no existing Web stack or account system.
- Chose an independent FastAPI, Jinja2, vanilla JavaScript application.
- Isolated imports under the unique `football_analytics` package.

### Phase 2: analytics package

- Added a stable StatsBomb event model and capability matrix.
- Added inclusive time, half, custom interval, and possession filtering.
- Added basic match, team, player, attack-zone, and pass-network metrics.

### Phase 3: real match loop

- Verified match `3895158` from the pinned StatsBomb Open Data revision.
- Generated event, touch proxy, completed-pass network, and shot visualizations.

### Phase 4: Interaction Field

- Added configurable two-dimensional Gaussian influence.
- Added team aggregation and normalized home-away advantage.
- Added deterministic freeze-frame sampling and no-speed fallback behavior.

### Phase 5: backend API

- Added stable UUID `analysis_id`, SQLite metadata, private file storage, status,
  immutable revisions, report endpoints, and controlled PNG delivery.

### Phase 6: frontend

- Added home, upload, analysis detail, and model experiment pages.
- Added unavailable and failed task states without a Node build step.

### Phase 7: external interoperability

- Added CORS configuration, public response links, an API contract, and a
  framework-neutral example client.
- No claim is made that a workspace-external website is already connected.

### Phase 8: verification and documentation

- Added ingestion, filtering, model, and API tests.
- Added a complete README, architecture record, data citation, limitations, and
  reproducible sample manifest.

### Research demo iteration: temporal tracking and model review

- Preserved StatsBomb 360 as observed event snapshots and introduced an
  independent `continuous_tracking` schema.
- Added long-format CSV validation, explicit quality reporting, optional
  short-gap interpolation, and gap-safe velocity/direction derivation.
- Added an independent player-motion vector field alongside the existing scalar
  Interaction Field.
- Replaced full-payload browser playback with a manifest, bounded JSON chunks,
  gzip, nearby chunk caching, and next-chunk prefetch while retaining the legacy
  animation endpoint.
- Added display modes, team and layer controls, timestamp playback, clip loops,
  and visible observed/interpolated frame states.
- Added revision-scoped human tactical feedback with an explicit
  non-validation boundary.
- Added a small tracking interface fixture and expanded automated coverage to
  24 tests.

### Research demo iteration: dense key-moment playback

- Preserved the 200-frame full-match overview and added a separate dense
  event-snapshot endpoint for one selected key moment.
- Reloaded original events and 360 inputs for the requested fractional-second
  window, with deterministic same-time/same-position deduplication.
- Kept the complete event chain while displaying one primary label per
  deduplicated snapshot.
- Calculated each snapshot's scalar Interaction Field independently and
  prohibited anonymous-player identity matching, trajectories, velocities, and
  interpolation.
- Added frame-source, observation-gap, visible-player, fallback, and identity
  coverage reporting.
- Added browser controls for dense/full playback modes, the event chain, exact
  gap warnings, discrete event routes, and responsive data-quality panels.
- Expanded the complete automated suite to 43 passing tests.

## Verified sample result

- Match: Bayer Leverkusen 1-1 Borussia Dortmund, 2023-12-03
- Events: 3,866
- Passes: 1,066; completed: 859
- Shots: 30
- Linked 360 events: 3,312
- Interaction Field frames used by default: 200
- Dense `78:45` goal segment: 17 events, 12 observed snapshots, 5.099-second
  maximum observation gap, no interpolated frames

## Deliberately deferred

- Authentication and shared user identity
- Production queue and object storage
- PDF export
- Provider-specific optical tracking adapters and full-match tracking samples
- Binary field transport and Web Worker rendering until larger-sample profiling
- xT, VAEP, deep learning, and automated player ratings
