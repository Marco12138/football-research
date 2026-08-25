"""Verified public dataset catalog used by the API and Datasets page."""

from __future__ import annotations

from .base import DatasetDescriptor, ProviderCapabilities


def _statsbomb_match_descriptor(
    dataset_id: str,
    match_id: int,
    title: str,
    *,
    competition: str = "UEFA Euro",
    season: str = "2024",
    slug: str = "euro-2024",
) -> DatasetDescriptor:
    """Return one pinned StatsBomb match with event-time 360 evidence."""
    root = f"data/downloads/statsbomb/{slug}/{match_id}"
    return DatasetDescriptor(
        dataset_id=dataset_id,
        provider_id="statsbomb",
        title=title,
        competition=competition,
        season=season,
        match_count=1,
        capabilities=ProviderCapabilities(
            results=True,
            aggregate_statistics=True,
            events=True,
            lineups=True,
            freeze_frames=True,
        ),
        source_url="https://github.com/hudl/open-data",
        license_or_terms="StatsBomb Open Data terms and required attribution",
        terms_url="https://github.com/hudl/open-data/blob/master/README.md",
        status="supported",
        limitations=(
            "360 records are event-time freeze frames, not continuous tracking.",
        ),
        sample_supported=True,
        local_paths=tuple(
            f"{root}/{name}"
            for name in (
                "events.json",
                "matches.json",
                "lineups.json",
                "three-sixty.json",
            )
        ),
    )


def _skillcorner_match_descriptor(
    match_id: int,
    title: str,
) -> DatasetDescriptor:
    """Return one pinned MIT-licensed SkillCorner open match."""
    root = f"data/downloads/skillcorner/{match_id}"
    return DatasetDescriptor(
        dataset_id=f"skillcorner-match-{match_id}",
        provider_id="skillcorner",
        title=title,
        competition="A-League",
        season="2024/2025",
        match_count=1,
        capabilities=ProviderCapabilities(
            results=True,
            aggregate_statistics=True,
            lineups=True,
            continuous_tracking=True,
            ball_tracking=True,
            dynamic_events=True,
            phases_of_play=True,
        ),
        source_url="https://github.com/SkillCorner/opendata",
        license_or_terms="MIT License; credit SkillCorner requested",
        terms_url="https://github.com/SkillCorner/opendata/blob/master/LICENSE",
        status="supported",
        limitations=(
            "Broadcast tracking includes extrapolated positions outside the detected view.",
            "SkillCorner reports about 97% player-identity accuracy.",
            "Raw speed and acceleration require smoothing and anomaly control.",
        ),
        download_size_note="About 95 MB including tracking, match, events, and phases.",
        sample_supported=True,
        local_paths=(
            f"{root}/{match_id}_match.json",
            f"{root}/{match_id}_tracking_extrapolated.jsonl",
            f"{root}/{match_id}_dynamic_events.csv",
            f"{root}/{match_id}_phases_of_play.csv",
        ),
    )


DATASET_CATALOG: tuple[DatasetDescriptor, ...] = (
    DatasetDescriptor(
        dataset_id="statsbomb-world-cup-2022",
        provider_id="statsbomb",
        title="World Cup 2022 — Historical Proxy",
        competition="FIFA World Cup",
        season="2022",
        match_count=64,
        capabilities=ProviderCapabilities(
            results=True,
            aggregate_statistics=True,
            events=True,
            lineups=True,
            freeze_frames=True,
        ),
        source_url="https://github.com/hudl/open-data",
        license_or_terms="StatsBomb Open Data terms and required attribution",
        terms_url="https://github.com/hudl/open-data/blob/master/README.md",
        status="supported",
        limitations=(
            "StatsBomb 360 contains event-time freeze frames, not continuous tracking.",
            "This 2022 sample is a historical method demo and is not 2026 match evidence.",
        ),
        historical_proxy=True,
        sample_supported=True,
        local_paths=(
            "data/downloads/statsbomb/world-cup-2022/3869685/events.json",
            "data/downloads/statsbomb/world-cup-2022/3869685/matches.json",
            "data/downloads/statsbomb/world-cup-2022/3869685/lineups.json",
            "data/downloads/statsbomb/world-cup-2022/3869685/three-sixty.json",
        ),
    ),
    DatasetDescriptor(
        dataset_id="statsbomb-world-cup-2018",
        provider_id="statsbomb",
        title="StatsBomb World Cup 2018",
        competition="FIFA World Cup",
        season="2018",
        match_count=64,
        capabilities=ProviderCapabilities(
            results=True,
            aggregate_statistics=True,
            events=True,
            lineups=True,
        ),
        source_url="https://github.com/hudl/open-data",
        license_or_terms="StatsBomb Open Data terms and required attribution",
        terms_url="https://github.com/hudl/open-data/blob/master/README.md",
        status="adapter_ready",
        limitations=("The open repository has no 360 files for this season.",),
    ),
    DatasetDescriptor(
        dataset_id="statsbomb-euro-2024",
        provider_id="statsbomb",
        title="StatsBomb UEFA Euro 2024",
        competition="UEFA Euro",
        season="2024",
        match_count=51,
        capabilities=ProviderCapabilities(
            results=True,
            aggregate_statistics=True,
            events=True,
            lineups=True,
            freeze_frames=True,
        ),
        source_url="https://github.com/hudl/open-data",
        license_or_terms="StatsBomb Open Data terms and required attribution",
        terms_url="https://github.com/hudl/open-data/blob/master/README.md",
        status="adapter_ready",
        limitations=(
            "360 records are event-time freeze frames, not continuous tracking.",
        ),
    ),
    _statsbomb_match_descriptor(
        "statsbomb-euro-2024-3930166",
        3930166,
        "Euro 2024 Portugal vs Czech Republic",
    ),
    _statsbomb_match_descriptor(
        "statsbomb-euro-2024-3930159",
        3930159,
        "Euro 2024 Hungary vs Switzerland",
    ),
    _statsbomb_match_descriptor(
        "statsbomb-bundesliga-2023-24-3895052",
        3895052,
        "Bayer Leverkusen 3-2 RB Leipzig",
        competition="1. Bundesliga",
        season="2023/2024",
        slug="bundesliga-2023-24",
    ),
    _statsbomb_match_descriptor(
        "statsbomb-bundesliga-2023-24-3895074",
        3895074,
        "Bayern Munich 2-2 Bayer Leverkusen",
        competition="1. Bundesliga",
        season="2023/2024",
        slug="bundesliga-2023-24",
    ),
    _statsbomb_match_descriptor(
        "statsbomb-bundesliga-2023-24-3895167",
        3895167,
        "VfB Stuttgart 1-1 Bayer Leverkusen",
        competition="1. Bundesliga",
        season="2023/2024",
        slug="bundesliga-2023-24",
    ),
    _statsbomb_match_descriptor(
        "statsbomb-bundesliga-2023-24-3895232",
        3895232,
        "Bayer Leverkusen 3-0 Bayern Munich",
        competition="1. Bundesliga",
        season="2023/2024",
        slug="bundesliga-2023-24",
    ),
    _statsbomb_match_descriptor(
        "statsbomb-bundesliga-2023-24-3895333",
        3895333,
        "Eintracht Frankfurt 1-5 Bayer Leverkusen",
        competition="1. Bundesliga",
        season="2023/2024",
        slug="bundesliga-2023-24",
    ),
    DatasetDescriptor(
        dataset_id="fifa-world-cup-2026-official",
        provider_id="fifa_aggregate",
        title="FIFA World Cup 2026 official reference",
        competition="FIFA World Cup",
        season="2026",
        match_count=104,
        capabilities=ProviderCapabilities(results=True),
        source_url=(
            "https://www.fifa.com/en/tournaments/mens/worldcup/"
            "canadamexicousa2026/statistics"
        ),
        license_or_terms="FIFA.com Terms of Service; no open raw event API verified",
        terms_url="https://www.fifa.com/terms-of-service",
        status="reference_only",
        limitations=(
            "No legal open event, 360, or continuous tracking download was verified.",
            "The application does not scrape or bulk-copy the restricted dynamic page.",
        ),
    ),
    DatasetDescriptor(
        dataset_id="openfootball-world-cup-2026",
        provider_id="openfootball",
        title="OpenFootball World Cup 2026 results",
        competition="FIFA World Cup",
        season="2026",
        match_count=104,
        capabilities=ProviderCapabilities(results=True),
        source_url="https://github.com/openfootball/worldcup",
        license_or_terms="CC0 1.0 public domain dedication",
        terms_url="https://github.com/openfootball/worldcup/blob/master/LICENSE.md",
        status="supported_metadata",
        limitations=(
            "Community-maintained schedule and results, not an official FIFA API.",
            "No events, shot coordinates, freeze frames, or tracking are present.",
        ),
        local_paths=("data/downloads/openfootball/world-cup-2026/worldcup.json",),
    ),
    DatasetDescriptor(
        dataset_id="metrica-sample-game-1",
        provider_id="metrica",
        title="Metrica Sample Game 1",
        competition="Anonymous sample match",
        season="Not disclosed",
        match_count=1,
        capabilities=ProviderCapabilities(
            continuous_tracking=True,
            ball_tracking=True,
            dynamic_events=True,
        ),
        source_url="https://github.com/metrica-sports/sample-data",
        license_or_terms="Repository usage statement; acknowledge Metrica Sports",
        terms_url=(
            "https://github.com/metrica-sports/sample-data/blob/master/README.md"
        ),
        status="supported",
        limitations=(
            "Teams, players, competition, and season are anonymized.",
            "The repository asks users to act responsibly and acknowledge the source.",
        ),
        download_size_note="About 66 MB for two tracking CSV files plus events.",
        sample_supported=True,
        local_paths=(
            "data/downloads/metrica/sample-game-1/"
            "Sample_Game_1_RawTrackingData_Home_Team.csv",
            "data/downloads/metrica/sample-game-1/"
            "Sample_Game_1_RawTrackingData_Away_Team.csv",
            "data/downloads/metrica/sample-game-1/"
            "Sample_Game_1_RawEventsData.csv",
        ),
    ),
    DatasetDescriptor(
        dataset_id="metrica-sample-game-2",
        provider_id="metrica",
        title="Metrica Sample Game 2",
        competition="Anonymous sample match",
        season="Not disclosed",
        match_count=1,
        capabilities=ProviderCapabilities(
            continuous_tracking=True,
            ball_tracking=True,
            dynamic_events=True,
        ),
        source_url="https://github.com/metrica-sports/sample-data",
        license_or_terms="Repository usage statement; acknowledge Metrica Sports",
        terms_url="https://github.com/metrica-sports/sample-data/blob/master/README.md",
        status="supported",
        limitations=(
            "Teams, players, competition, and season are anonymized.",
            "The repository asks users to act responsibly and acknowledge the source.",
        ),
        download_size_note="About 62 MB for two tracking CSV files plus events.",
        sample_supported=True,
        local_paths=(
            "data/downloads/metrica/sample-game-2/Sample_Game_2_RawTrackingData_Home_Team.csv",
            "data/downloads/metrica/sample-game-2/Sample_Game_2_RawTrackingData_Away_Team.csv",
            "data/downloads/metrica/sample-game-2/Sample_Game_2_RawEventsData.csv",
        ),
    ),
    DatasetDescriptor(
        dataset_id="metrica-sample-game-3",
        provider_id="metrica",
        title="Metrica Sample Game 3 (EPTS FIFA format)",
        competition="Anonymous sample match",
        season="Not disclosed",
        match_count=1,
        capabilities=ProviderCapabilities(
            continuous_tracking=True,
            ball_tracking=True,
            dynamic_events=True,
        ),
        source_url="https://github.com/metrica-sports/sample-data",
        license_or_terms="Repository usage statement; acknowledge Metrica Sports",
        terms_url="https://github.com/metrica-sports/sample-data/blob/master/README.md",
        status="supported",
        limitations=(
            "Teams, players, competition, and season are anonymized.",
            "The repository asks users to act responsibly and acknowledge the source.",
            "Sample Game 3 ships only in the EPTS FIFA format (metadata XML, channel tracking TXT, event JSON); channel slots are resolved through the declared per-frame-range channel mapping.",
        ),
        download_size_note="About 55 MB for the EPTS tracking TXT plus metadata and events.",
        sample_supported=True,
        local_paths=(
            "data/downloads/metrica/sample-game-3/Sample_Game_3_metadata.xml",
            "data/downloads/metrica/sample-game-3/Sample_Game_3_tracking.txt",
            "data/downloads/metrica/sample-game-3/Sample_Game_3_events.json",
        ),
    ),
    DatasetDescriptor(
        dataset_id="skillcorner-match-1886347",
        provider_id="skillcorner",
        title="SkillCorner Auckland FC vs Newcastle",
        competition="A-League",
        season="2024/2025",
        match_count=1,
        capabilities=ProviderCapabilities(
            results=True,
            aggregate_statistics=True,
            lineups=True,
            continuous_tracking=True,
            ball_tracking=True,
            dynamic_events=True,
            phases_of_play=True,
        ),
        source_url="https://github.com/SkillCorner/opendata",
        license_or_terms="MIT License; credit SkillCorner requested",
        terms_url="https://github.com/SkillCorner/opendata/blob/master/LICENSE",
        status="supported",
        limitations=(
            "Broadcast tracking includes extrapolated positions outside the detected view.",
            "SkillCorner reports about 97% player-identity accuracy.",
            "Raw speed and acceleration require smoothing and anomaly control.",
        ),
        download_size_note="About 95 MB including tracking, match, events, and phases.",
        sample_supported=True,
        local_paths=(
            "data/downloads/skillcorner/1886347/1886347_match.json",
            "data/downloads/skillcorner/1886347/"
            "1886347_tracking_extrapolated.jsonl",
            "data/downloads/skillcorner/1886347/1886347_dynamic_events.csv",
            "data/downloads/skillcorner/1886347/1886347_phases_of_play.csv",
        ),
    ),
    _skillcorner_match_descriptor(
        1899585,
        "SkillCorner Auckland FC vs Wellington Phoenix",
    ),
    _skillcorner_match_descriptor(
        1925299,
        "SkillCorner Brisbane Roar vs Perth Glory",
    ),
    _skillcorner_match_descriptor(
        1953632,
        "SkillCorner Central Coast Mariners vs Melbourne City",
    ),
    _skillcorner_match_descriptor(
        1996435,
        "SkillCorner Sydney FC vs Adelaide United",
    ),
    _skillcorner_match_descriptor(
        2006229,
        "SkillCorner Melbourne City vs Macarthur FC",
    ),
    _skillcorner_match_descriptor(
        2011166,
        "SkillCorner Wellington Phoenix vs Melbourne Victory",
    ),
    _skillcorner_match_descriptor(
        2017461,
        "SkillCorner Melbourne Victory vs Auckland",
    ),
    _skillcorner_match_descriptor(
        2015213,
        "SkillCorner Western United vs Auckland",
    ),
    _skillcorner_match_descriptor(
        2013725,
        "SkillCorner Western United vs Sydney FC",
    ),
)


def get_dataset(dataset_id: str) -> DatasetDescriptor:
    """Return one catalog entry or raise a clear unknown-dataset error."""
    for dataset in DATASET_CATALOG:
        if dataset.dataset_id == dataset_id:
            return dataset
    raise KeyError(f"Unknown dataset_id: {dataset_id}")
