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

Returns HTTP 202 with `analysis_id`, status, revision, and stable links.

## Status and history

- `GET /api/football/analyses`
- `GET /api/football/analyses/{analysis_id}`

Statuses: `queued`, `running`, `completed`, `failed`.

## Results

`GET /api/football/analyses/{analysis_id}/results`

Returns match metadata, segment, data quality, capabilities, metrics, visualization descriptors, Interaction Field arrays, rule-based findings, and limitations.

## Report and figures

- `GET /api/football/analyses/{analysis_id}/report?format=markdown`
- `GET /api/football/analyses/{analysis_id}/report?format=json`
- `GET /api/football/analyses/{analysis_id}/figures/{filename}?revision=1`

Uploaded JSON is private and is never served through a static-files mount.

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
