# Football Spatial Threat

This project is a minimal, reproducible StatsBomb Open Data ingestion and visualization demo.

The current goal is deliberately narrow: read one recent elite match from official StatsBomb Open Data and produce the first football visualization. More advanced spatial-threat and disturbance modeling will come later.

## Match

- Competition: 2023/24 Bundesliga
- Match: Bayer Leverkusen vs Borussia Dortmund
- Date: 2023-12-03
- Score: 1-1
- competition_id: 9
- season_id: 281
- match_id: 3895158

## Data Source

Official StatsBomb Open Data:

- Match list: https://raw.githubusercontent.com/statsbomb/open-data/master/data/matches/9/281.json
- Events: https://raw.githubusercontent.com/statsbomb/open-data/master/data/events/3895158.json
- Lineups: https://raw.githubusercontent.com/statsbomb/open-data/master/data/lineups/3895158.json
- StatsBomb 360: https://raw.githubusercontent.com/statsbomb/open-data/master/data/three-sixty/3895158.json

When using the output, cite:

```text
Data: StatsBomb Open Data
```

StatsBomb 360 is event-moment freeze-frame data. It is not continuous tracking data.

## Project Structure

```text
football_spatial_threat/
├── data/
│   ├── raw/statsbomb/match_3895158/
│   ├── interim/
│   └── processed/
├── src/
│   ├── data/
│   │   ├── download_statsbomb.py
│   │   ├── load_events.py
│   │   └── validate_events.py
│   └── visualization/
│       └── plot_pass_map.py
├── notebooks/
│   └── 01_read_match_and_plot.ipynb
├── outputs/
│   ├── figures/
│   ├── tables/
│   └── logs/
├── docs/
├── tests/
├── README.md
├── requirements.txt
├── .gitignore
└── main.py
```

## Install

```bash
pip install -r requirements.txt
```

## Run

```bash
python main.py
```

The script will:

1. download or read cached JSON files;
2. load and flatten events;
3. validate the match identity;
4. print and save a data summary;
5. generate a Bayer Leverkusen completed pass map;
6. optionally generate a pass-origin heatmap.

## Outputs

Raw data:

- `data/raw/statsbomb/match_3895158/matches.json`
- `data/raw/statsbomb/match_3895158/events.json`
- `data/raw/statsbomb/match_3895158/lineups.json`
- `data/raw/statsbomb/match_3895158/three-sixty.json`

Figures:

- `outputs/figures/leverkusen_pass_map_3895158.png`
- `outputs/figures/leverkusen_pass_heatmap_3895158.png`

Logs:

- `outputs/logs/match_3895158_summary.txt`

## Next Stage

The next stage will connect StatsBomb 360 freeze-frame data to player-location context, defensive pressure, pass-lane risk, and spatial-threat disturbance features. Because 360 is freeze-frame data rather than continuous tracking, all future language should describe it as event-moment context unless true tracking data is added.
