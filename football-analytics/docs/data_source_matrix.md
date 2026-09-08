# Football Data Source Capability Matrix

Last verified online: 2026-08-01

This matrix separates match facts, aggregate statistics, event records,
event-time freeze frames, and continuous tracking. A check mark describes the
source evidence, not a claim that every competition published by that provider
contains the same layers.

| Data source | Competition | Season | Results | Aggregate stats | Events | 360 | Tracking | Ball position | Continuous animation | Terms | Current support |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---|
| StatsBomb Open Data | FIFA World Cup | 2022 | Yes | Derived from events | Yes | Yes | No | Event ball location only | Snapshot sequence only | Open Data terms; cite StatsBomb | Supported historical proxy |
| StatsBomb Open Data | FIFA World Cup | 2018 | Yes | Derived from events | Yes | No | No | Event ball location only | No | Open Data terms; cite StatsBomb | Adapter ready |
| StatsBomb Open Data | UEFA Euro | 2024 | Yes | Derived from events | Yes | Yes | No | Event ball location only | Snapshot sequence only | Open Data terms; cite StatsBomb | Supported; two pinned tuning matches analyzed |
| FIFA official site | FIFA World Cup | 2026 | Yes | Web reference only | No verified open file | No | No | No | No | FIFA.com Terms of Service | Reference only; no scraper |
| OpenFootball | FIFA World Cup | 2026 | Yes | No | No | No | No | No | No | CC0 | Supported metadata/results |
| Metrica Sports | Anonymous sample | Not disclosed | No verified identity | No | Synchronized native events | No | Yes, 25 Hz sample | Yes | Yes | Repository usage statement; acknowledge source | Games 1–3 supported; Game 3 via the EPTS FIFA adapter |
| SkillCorner | A-League | 2024/2025 | Yes | Yes | Dynamic events | No | Yes, 10 Hz broadcast tracking | Yes | Yes | MIT; credit requested | 10 catalog matches; website analyses are a separate inventory |

## Capability Rules

The website does not enable features from provider names. It uses the adapter's
capability declaration:

| Evidence available | Enabled features |
|---|---|
| Results only | Match list, date, teams, score, and competition structure |
| Aggregate statistics | Summary panels only |
| Events | Event map, pass network, shot map, and event-derived metrics |
| Events + 360 | Event-time Interaction Field and snapshot playback |
| Continuous tracking | Continuous player animation, speed estimation, scalar field, and vector field |
| Ball tracking | Ball layer in continuous playback |

An unsupported feature stays disabled and displays the missing evidence. Results
or aggregate statistics never generate synthetic event coordinates or player
trajectories.

## Verified Source Notes

### StatsBomb Open Data

Official repository: <https://github.com/hudl/open-data>

Pinned evaluation source commit: `b0bc9f22dd77c206ddedc1d742893b3bbe64baec`.
The expanded catalog includes Euro 2024 matches `3930166` and `3930159` as
tuning data. Fixed independent evaluation remains match `3869685`
(Argentina vs France) and match `3895158` (Leverkusen vs Dortmund).

The current `data/competitions.json` was checked together with the repository
tree. World Cup 2022 contains 64 match files, 64 event files, 64 lineup files,
and 64 three-sixty files. World Cup 2018 contains 64 events and lineups but no
three-sixty files. Euro 2024 contains 51 events, lineups, and three-sixty files.

**Current boundary:** 当前StatsBomb开放仓库未提供2026世界杯逐事件或360数据。

StatsBomb asks published analyses to identify StatsBomb as the data source and
use the provider logo when appropriate. StatsBomb 360 is event-time
freeze-frame evidence and is not continuous tracking.

### FIFA World Cup 2026

Official statistics reference:
<https://www.fifa.com/en/tournaments/mens/worldcup/canadamexicousa2026/statistics>

Official fixtures and results:
<https://www.fifa.com/en/tournaments/mens/worldcup/canadamexicousa2026/scores-fixtures>

FIFA Terms of Service:
<https://www.fifa.com/terms-of-service>

The dynamic public page is retained as an official reference. No documented
open raw event API, 360 download, continuous tracking download, or unrestricted
bulk export was verified. The platform therefore does not scrape the page. A
user may import an authorized local summary export through the conservative
aggregate adapter, but that evidence cannot enable spatial event or tracking
features.

### OpenFootball World Cup 2026

Repository: <https://github.com/openfootball/worldcup>

Generated JSON repository:
<https://github.com/openfootball/worldcup.json>

The CC0 data contains 104 schedule/result records with groups, dates, teams,
scores, goals, rounds, and cities. It is community-maintained metadata rather
than an official FIFA API. It cannot support passing, shot coordinates,
Interaction Field, or tracking animation.

### Metrica Sports Sample Data

Repository: <https://github.com/metrica-sports/sample-data>

The repository was pinned at commit
`e706dd506b360d69d9d123d5b8026e7294b13996`. It provides two anonymized matches
in wide tracking CSV plus synchronized events, and one additional EPTS
FIFA-format sample. Standard CSV
coordinates range from 0 to 1 with a top-left origin; the documented pitch is
105 x 68 metres. Sample Game 1 was verified at 25 Hz from its 0.04-second frame
interval. The adapter converts coordinates to 120 x 80.

Metrica explicitly withholds real teams, player names, competitions, and
seasons. The platform displays anonymous player numbers and never guesses
identities. The repository asks users to act responsibly and acknowledge
Metrica Sports in public work.

Sample Games 1 and 2 use the supported CSV adapter. Sample Game 3 ships only
in the EPTS FIFA format (metadata XML, channel tracking TXT, event JSON) and
is parsed by a dedicated EPTS adapter that resolves channel slots through the
declared per-frame-range channel mapping rather than by file position. Game 3
metadata also documents per-player position types, which are used as provider
roster positions; Sample Games 1 and 2 publish no roster positions, so their
broad position groups are inferred from detected tracking geometry and are
always labelled `tracking_inferred`.

## Calibration Provenance Rule

Movement-calibration priors and any conclusions drawn from them are layered
by data-provider source (`skillcorner` / `metrica`) and are never merged
across sources. SkillCorner broadcast tracking contains provider-extrapolated
positions, while Metrica samples are full-pitch 25 Hz observations; pooling
them would mix two measurement processes. The calibration library stores one
distribution set per source per position group, reports cross-source median
deltas as descriptive diagnostics only, and key-frame blending borrows priors
only from the same-source layer (with a same-source adjacent-group fallback,
then the global default). Any cross-source comparison view must present the
layers side by side rather than a single pooled distribution.

### SkillCorner Open Data

Repository: <https://github.com/SkillCorner/opendata>

Pinned source commit: `6f44036298f3eb15cb619ae44e8656a1f463fade`.

The current release contains 10 A-League 2024/2025 matches. Each match includes
roster metadata, 10 Hz broadcast tracking JSONL, dynamic events, and phases of
play. Coordinates are metric with the pitch centre as origin. The adapter maps
tracking `player_id` to the match roster, so names are displayed when the
provider supplies them.

SkillCorner states that broadcast tracking can include extrapolated positions,
player identity is approximately 97% accurate, and raw speed/acceleration need
smoothing and anomaly control. Those limitations remain visible in the dataset
page and analysis report.

An earlier four-match website demonstration used matches `1886347`, `2017461`,
`2015213`, and `2013725`. A deterministic event-dense selector first requests
12,000 tracking frames and expands in 3,000-frame steps to at most 18,000 when
the dynamic-event proxy is sparse. It does not equidistantly resample the
selected tracking window. Across these four revisions, all 291 scored Shot/Pass
research cards produced a v2 key frame; observed player coverage was 20–22.

That historical website check is not the current research sample count. The
catalog contains all 10 official matches, and the separate source-isolated
tracking study uses 10 SkillCorner matches. Importing another website revision
does not add an independent match to that study. See `catalog-import.md`.

## Evidence Boundary

The World Cup 2022 sample is titled **World Cup 2022 — Historical Proxy** in the
catalog, analysis page, and report. Its purpose is to test a method on historical
events and 360 data. It is never presented as a World Cup 2026 fact.
