# Continuous Tracking Data and Motion Field

## Purpose and evidence boundary

This adapter accepts continuous or near-continuous player-position observations
without changing the existing StatsBomb event and 360 workflow. StatsBomb 360
records remain `event_snapshot` data. A CSV uploaded through this adapter is
labelled `continuous_tracking` only after format and timing checks.

The scalar Interaction Field and player-motion vector field are independent:

- The scalar field estimates relative spatial influence from player positions.
- The vector field aggregates nearby observed or derived player velocities.

Neither output is a physical fluid field, a validated player rating, or a match
prediction.

## Long-format CSV

Each row represents one player or the ball in one frame.

| Column | Required | Definition |
| --- | --- | --- |
| `frame_id` | yes | Provider frame identifier; uniqueness is evaluated with `period`. |
| `timestamp` | yes | Seconds in the provider time basis. Do not mix time bases. |
| `period` | yes | Match period, normally `1` or `2`. |
| `entity_type` | yes | Exactly `player` or `ball`. |
| `player_id` | player only | Stable player identifier. |
| `player_name` | yes | Display label; may be empty for the ball. |
| `team_id` | yes | Stable team identifier; may be empty for the ball. |
| `team_name` | yes | Must match analysis home/away names for team fields. |
| `x`, `y` | yes | Metres in a `120 x 80` pitch coordinate system. |
| `vx`, `vy` | no | Provider velocity components in metres per second. |
| `speed` | no | Provider speed in metres per second. |
| `orientation` | no | Degrees from the positive x-axis. |

The repository includes
[`data/sample/tracking_sample.csv`](../data/sample/tracking_sample.csv). It is a
small interface fixture, not a full professional tracking sample.

## Normalization and validation

Rows are sorted by `period`, `timestamp`, and `frame_id`. The importer reports:

- estimated frame rate and median interval;
- frame-interval coefficient of variation;
- expected and missing frame counts;
- duplicate player/ball rows within a frame;
- inconsistent timestamps within one frame;
- invalid numeric rows and unsupported entity types;
- player rows without IDs;
- positions outside `0-120 x 0-80`;
- long temporal gaps and instantaneous jumps;
- ball-missing ratio and player-count range;
- missing or conflicting team and player identity mappings;
- observed and interpolated frame counts;
- feature capability and explicit unsupported reasons.

Out-of-bounds positions remain visible in the report and are excluded from field
calculations. Invalid rows that cannot be identified or positioned are skipped
and counted. The importer never guesses a player identity or team mapping.
Unified frame output also records `identity_source`: continuous CSV players use
`tracking_csv`, the named StatsBomb 360 event actor uses `linked_event`, and
other anonymous 360 points use `anonymous_statsbomb_360`.

## Interpolation

Interpolation is disabled by default. When explicitly enabled, a frame can be
generated only when adjacent observations:

1. belong to the same period;
2. exceed 1.5 median frame intervals;
3. remain within `max_interpolation_gap_seconds`;
4. share the same player IDs.

Coordinates use linear interpolation. Generated frames and entities carry
`is_observed=false`, `is_interpolated=true`, and
`frame_source=linear_interpolation`. No interpolation crosses a period boundary
or long gap.

## Velocity and direction

Position units are metres and time units are seconds. Optional position
smoothing uses a centered rolling mean inside one gap-safe player segment.

For an interior point:

```text
vx_i = (x_(i+1) - x_(i-1)) / (t_(i+1) - t_(i-1))
vy_i = (y_(i+1) - y_(i-1)) / (t_(i+1) - t_(i-1))
```

Endpoints use one-sided forward or backward differences. Segments are split
before smoothing and differentiation whenever the temporal gap exceeds
`max_gap_seconds`. Then:

```text
speed = sqrt(vx^2 + vy^2)
orientation = atan2(vy, vx), in degrees from the positive x-axis
```

Provider-supplied `vx` and `vy` are retained and labelled `observed`. Derived
values record whether they use central, forward, or backward differences.
Speeds above `max_speed_mps` are flagged rather than deleted.

## Player-motion vector field

For each grid point `g` and valid player `i`, the model uses:

```text
w_i(g) = exp(-0.5 * distance(g, player_i)^2 / radius^2)^decay
V(g) = sum(w_i(g) * velocity_i) / (sum(w_i(g)) + epsilon)
```

The API returns `u`, `v`, and `magnitude` grids. The layer is enabled only when
at least 50% of valid player observations have velocity and no more than 25% of
available speeds exceed the configured threshold.

## Chunked playback

Continuous frames are split by period and configurable 5-15 second windows.
StatsBomb 360 event snapshots are split into groups of at most 20 observed
events. The browser:

- fetches a small manifest first;
- loads the current chunk on demand;
- prefetches the next chunk;
- retains at most three chunks in memory;
- uses timestamps for continuous playback;
- uses a fixed display delay for irregular event snapshots;
- exposes a retry action when a chunk fails.

HTTP gzip is enabled. JSON remains the MVP transport because it is transparent
for research review; binary arrays and Web Workers are deferred until profiling
on a larger, legitimate tracking sample demonstrates a need.

## Human review

A reviewer can store one of four assessments for the current frame or clip:

- `matches_tactical_intuition`
- `partially_matches`
- `does_not_match`
- `insufficient_data`

Each row records the immutable analysis revision, frame or interval, active
model parameters, note, and creation time. These records support expert review
and parameter diagnosis. They do not establish scientific validity by
themselves.
