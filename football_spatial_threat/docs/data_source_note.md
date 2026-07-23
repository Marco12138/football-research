# Data Source Note

This project uses StatsBomb Open Data for a single high-level match:

- Competition: 2023/24 Bundesliga
- Match: Bayer Leverkusen vs Borussia Dortmund
- Date: 2023-12-03
- Score: 1-1
- competition_id: 9
- season_id: 281
- match_id: 3895158

Files are downloaded from the official StatsBomb Open Data GitHub repository:

- Match list: https://raw.githubusercontent.com/statsbomb/open-data/master/data/matches/9/281.json
- Events: https://raw.githubusercontent.com/statsbomb/open-data/master/data/events/3895158.json
- Lineups: https://raw.githubusercontent.com/statsbomb/open-data/master/data/lineups/3895158.json
- StatsBomb 360: https://raw.githubusercontent.com/statsbomb/open-data/master/data/three-sixty/3895158.json

## Citation

When using this repository or figures derived from it, cite StatsBomb as the data provider and follow the official StatsBomb Open Data terms:

> Data: StatsBomb Open Data

## 360 Data Boundary

StatsBomb 360 provides freeze-frame information at event moments. It is not continuous tracking data. Future spatial-threat work can use these freeze frames to study visible player positions and pressure at event moments, but it should not be described as full-frame optical tracking.
