"""Provider registry, capability, coordinate, and adapter tests."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from backend.app.main import app
from football_analytics.providers import (
    DATASET_CATALOG,
    build_default_registry,
    get_dataset,
)
from football_analytics.providers.coordinates import (
    centered_metric_to_pitch,
    normalized_unit_to_pitch,
    orient_left_to_right,
)
from football_analytics.providers.metrica import MetricaProvider
from football_analytics.providers.skillcorner import SkillCornerProvider
from football_analytics.reporting import write_markdown_report
from backend.app.api.datasets import _catalog_inputs


client = TestClient(app)


def test_registry_and_catalog_capabilities() -> None:
    """Expose five adapters and seven evidence-bounded catalog rows."""
    registry = build_default_registry()
    assert {provider.provider_id for provider in registry.all()} == {
        "fifa_aggregate",
        "metrica",
        "openfootball",
        "skillcorner",
        "statsbomb",
    }
    assert len(DATASET_CATALOG) >= 7
    assert all(item.source_url for item in DATASET_CATALOG)
    assert all(item.license_or_terms for item in DATASET_CATALOG)

    fifa = get_dataset("fifa-world-cup-2026-official")
    assert fifa.capabilities.results is True
    assert fifa.capabilities.events is False
    assert fifa.capabilities.freeze_frames is False
    assert fifa.capabilities.continuous_tracking is False
    assert fifa.capabilities.analysis_features()["event_interaction_field"] is False

    proxy = get_dataset("statsbomb-world-cup-2022")
    assert proxy.historical_proxy is True
    assert "Historical Proxy" in proxy.title

    expanded = {
        "skillcorner-match-2017461",
        "skillcorner-match-2015213",
        "skillcorner-match-2013725",
        "metrica-sample-game-2",
        "metrica-sample-game-3",
        "statsbomb-euro-2024-3930166",
        "statsbomb-euro-2024-3930159",
    }
    assert expanded <= {item.dataset_id for item in DATASET_CATALOG}
    assert get_dataset("metrica-sample-game-3").status == "supported"
    assert all(
        get_dataset(dataset_id).sample_supported
        for dataset_id in expanded
    )


def test_new_catalog_inputs_keep_pinned_provenance(tmp_path: Path) -> None:
    """Route new open matches through deterministic local roots and versions."""
    skillcorner = _catalog_inputs("skillcorner-match-2017461", tmp_path)
    statsbomb = _catalog_inputs("statsbomb-euro-2024-3930166", tmp_path)
    metrica = _catalog_inputs("metrica-sample-game-2", tmp_path)

    assert skillcorner["dataset_root"].endswith("skillcorner/2017461")
    assert len(skillcorner["provenance"]["source_version"]) == 40
    assert statsbomb["match_id"] == 3930166
    assert statsbomb["events"].endswith("euro-2024/3930166/events.json")
    assert metrica["dataset_root"].endswith("metrica/sample-game-2")
    assert metrica["provenance"]["public_distribution_allowed"] is False


def test_coordinate_and_direction_normalization() -> None:
    """Normalize both native coordinate families to the common pitch."""
    assert normalized_unit_to_pitch(0.5, 0.5) == (60.0, 40.0)
    centered = centered_metric_to_pitch(0, 0, 105, 68)
    assert centered == (60.0, 40.0)
    assert orient_left_to_right(20, 10, True) == (20.0, 10.0)
    assert orient_left_to_right(20, 10, False) == (100.0, 70.0)


def test_metrica_adapter_reads_anonymous_tracking(tmp_path: Path) -> None:
    """Convert synchronized anonymous home/away wide files without names."""
    root = tmp_path / "sample-game-1"
    root.mkdir()
    header_home = (
        ",,,Home,,Home,,\n"
        ",,,11,,1,,\n"
        "Period,Frame,Time [s],Player11,,Player1,,Ball,\n"
    )
    header_away = (
        ",,,Away,,Away,,\n"
        ",,,21,,2,,\n"
        "Period,Frame,Time [s],Player21,,Player2,,Ball,\n"
    )
    rows = (
        "1,1,0.04,0.10,0.20,0.30,0.40,0.50,0.50\n"
        "1,2,0.08,0.11,0.20,0.31,0.40,0.51,0.50\n"
        "1,3,0.12,0.12,0.20,0.32,0.40,0.52,0.50\n"
    )
    (root / "Sample_Game_1_RawTrackingData_Home_Team.csv").write_text(
        header_home + rows,
        encoding="utf-8",
    )
    (root / "Sample_Game_1_RawTrackingData_Away_Team.csv").write_text(
        header_away + rows,
        encoding="utf-8",
    )
    (root / "Sample_Game_1_RawEventsData.csv").write_text(
        "Team,Type,Period,Start Frame,From\nHome,PASS,1,1,Player11\n",
        encoding="utf-8",
    )

    provider = MetricaProvider()
    sequence = provider.load_tracking(root)

    assert len(sequence.frames) == 3
    assert sequence.quality["estimated_fps"] == 25.0
    assert {player.team_name for player in sequence.frames[0].players} == {
        "Home",
        "Away",
    }
    assert all(player.player_name is None for player in sequence.frames[0].players)
    assert sequence.frames[0].ball is not None
    assert sequence.metadata["identity"] == "anonymous player numbers only"
    assert sequence.frames[0].event["event_type"] == "PASS"


def test_skillcorner_adapter_maps_roster_names_and_auxiliary_data(
    tmp_path: Path,
) -> None:
    """Read JSONL frames and map provider player IDs to roster names."""
    root = tmp_path / "1886347"
    root.mkdir()
    match = {
        "id": 1886347,
        "home_team": {"id": 1, "name": "Home Club"},
        "away_team": {"id": 2, "name": "Away Club"},
        "pitch_length": 104,
        "pitch_width": 68,
        "home_team_side": ["right_to_left", "left_to_right"],
        "players": [
            {
                "id": 101,
                "team_id": 1,
                "short_name": "A. Player",
                "first_name": "Alpha",
                "last_name": "Player",
            },
            {
                "id": 201,
                "team_id": 2,
                "short_name": "B. Player",
                "first_name": "Beta",
                "last_name": "Player",
            },
        ],
    }
    (root / "1886347_match.json").write_text(
        json.dumps(match),
        encoding="utf-8",
    )
    frames = []
    for index in range(3):
        frames.append(
            {
                "frame": 10 + index,
                "timestamp": f"00:00:00.{index}0",
                "period": 1,
                "ball_data": {"x": index * 0.1, "y": 0, "is_detected": True},
                "player_data": [
                    {
                        "x": -20 + index * 0.1,
                        "y": -5,
                        "player_id": 101,
                        "is_detected": True,
                    },
                    {
                        "x": 20 - index * 0.1,
                        "y": 5,
                        "player_id": 201,
                        "is_detected": False,
                    },
                ],
            }
        )
    (root / "1886347_tracking_extrapolated.jsonl").write_text(
        "\n".join(json.dumps(frame) for frame in frames),
        encoding="utf-8",
    )
    (root / "1886347_dynamic_events.csv").write_text(
        "event_id,frame_start,event_type\n1,10,player_possession\n",
        encoding="utf-8",
    )
    (root / "1886347_phases_of_play.csv").write_text(
        "index,frame_start,frame_end\n0,10,12\n",
        encoding="utf-8",
    )

    provider = SkillCornerProvider()
    sequence = provider.load_tracking(root)

    assert len(sequence.frames) == 3
    assert {player.player_name for player in sequence.frames[0].players} == {
        "A. Player",
        "B. Player",
    }
    assert sequence.frames[0].players[1].is_interpolated is True
    assert sequence.metadata["roster_identity_mapping"].startswith("player_id")
    assert sequence.frames[0].event["event_type"] == "player_possession"
    assert sequence.frames[0].event["phase"] is None or isinstance(
        sequence.frames[0].event["phase"],
        str,
    )
    assert len(provider.load_events(root)) == 1
    assert len(provider.load_phases(root)) == 1
    assert provider.get_capabilities(root).dynamic_events is True


def test_dataset_api_never_enables_2026_tracking() -> None:
    """Expose provenance and capability boundaries through the REST catalog."""
    response = client.get("/api/football/datasets")
    assert response.status_code == 200
    rows = {
        row["dataset_id"]: row for row in response.json()["datasets"]
    }
    fifa = rows["fifa-world-cup-2026-official"]
    assert fifa["capabilities"]["continuous_tracking"] is False
    assert fifa["analysis_features"]["event_interaction_field"] is False

    world_cup = client.get("/api/football/world-cup-2026")
    assert world_cup.status_code == 200
    assert world_cup.json()["supported"]["interaction_field"] is False
    assert "未提供2026世界杯逐事件或360数据" in world_cup.json()[
        "statsbomb_boundary"
    ]


def test_historical_proxy_report_has_title_and_provenance(tmp_path: Path) -> None:
    """Keep the historical-proxy warning in the report's primary title."""
    result = {
        "match": {
            "home_team": "Argentina",
            "away_team": "France",
            "match_date": "2022-12-18",
        },
        "segment": {"label": "Full match"},
        "metrics": {
            "event_count": 1,
            "pass_count": 0,
            "completed_pass_count": 0,
            "shot_count": 0,
            "touch_proxy_count": 0,
            "teams": [],
        },
        "provenance": {
            "provider": "StatsBomb",
            "source_url": "https://github.com/hudl/open-data",
            "license_or_terms": "StatsBomb Open Data terms",
            "data_level": "events_and_freeze_frames",
            "historical_proxy": True,
        },
        "data_source": "StatsBomb Open Data",
        "summary": [],
        "visualizations": [],
        "limitations": [],
    }
    path = write_markdown_report(result, tmp_path / "report.md")
    text = path.read_text(encoding="utf-8")

    assert text.startswith("# 2022 世界杯历史演示复盘报告")
    assert "- 提供方：StatsBomb" in text


def test_metrica_epts_adapter_reads_channels_roster_and_events(
    tmp_path: Path,
) -> None:
    """Resolve EPTS channel slots to stable shirt identities and positions."""
    root = tmp_path / "sample-game-3"
    root.mkdir()
    metadata = """<?xml version="1.0" encoding="utf-8"?>
<main>
  <Metadata>
    <GlobalConfig>
      <FrameRate>25</FrameRate>
      <ProviderGlobalParameters>
        <ProviderParameter><Name>first_half_start</Name><Value>1</Value></ProviderParameter>
        <ProviderParameter><Name>first_half_end</Name><Value>100</Value></ProviderParameter>
        <ProviderParameter><Name>second_half_start</Name><Value>101</Value></ProviderParameter>
        <ProviderParameter><Name>second_half_end</Name><Value>200</Value></ProviderParameter>
      </ProviderGlobalParameters>
    </GlobalConfig>
    <Sessions>
      <Session id="s1">
        <MatchParameters>
          <Score idLocalTeam="FIFATMA" idVisitingTeam="FIFATMB"/>
        </MatchParameters>
      </Session>
    </Sessions>
    <Teams>
      <Team id="FIFATMA"><Name>Team A</Name></Team>
      <Team id="FIFATMB"><Name>Team B</Name></Team>
    </Teams>
    <Players>
      <Player id="P1" teamId="FIFATMA">
        <Name>Player 1</Name><ShirtNumber>1</ShirtNumber>
        <ProviderPlayerParameters>
          <ProviderParameter><Name>position_type</Name><Value>Goalkeeper</Value></ProviderParameter>
        </ProviderPlayerParameters>
      </Player>
      <Player id="P2" teamId="FIFATMB">
        <Name>Player 2</Name><ShirtNumber>2</ShirtNumber>
        <ProviderPlayerParameters>
          <ProviderParameter><Name>position_type</Name><Value>Right Center Back (4)</Value></ProviderParameter>
        </ProviderPlayerParameters>
      </Player>
    </Players>
    <PlayerChannel channelId="x" id="player1_x" playerId="P1"/>
    <PlayerChannel channelId="y" id="player1_y" playerId="P1"/>
    <PlayerChannel channelId="x" id="player2_x" playerId="P2"/>
    <PlayerChannel channelId="y" id="player2_y" playerId="P2"/>
    <DataFormatSpecifications>
      <DataFormatSpecification endFrame="200" separator=":" startFrame="1">
        <StringRegister name="frameCount"/>
        <SplitRegister separator=";">
          <SplitRegister separator=",">
            <PlayerChannelRef playerChannelId="player1_x"/>
            <PlayerChannelRef playerChannelId="player1_y"/>
          </SplitRegister>
          <SplitRegister separator=",">
            <PlayerChannelRef playerChannelId="player2_x"/>
            <PlayerChannelRef playerChannelId="player2_y"/>
          </SplitRegister>
        </SplitRegister>
        <SplitRegister separator=",">
          <BallChannelRef channelId="x"/>
          <BallChannelRef channelId="y"/>
        </SplitRegister>
      </DataFormatSpecification>
    </DataFormatSpecifications>
  </Metadata>
</main>
"""
    (root / "Sample_Game_3_metadata.xml").write_text(metadata, encoding="utf-8")
    (root / "Sample_Game_3_tracking.txt").write_text(
        "1:0.05,0.50;0.90,0.50:0.50,0.50\n"
        "2:0.05,0.51;0.90,0.51:0.51,0.50\n",
        encoding="utf-8",
    )
    events = {
        "data": [
            {
                "index": 1,
                "team": {"name": "Team A", "id": "FIFATMA"},
                "type": {"name": "SHOT", "id": 2},
                "subtypes": [{"name": "ON TARGET", "id": 20}],
                "start": {"frame": 2, "time": 0.08, "x": 0.9, "y": 0.5},
                "end": {"frame": 2, "time": 0.08, "x": None, "y": None},
                "period": 1,
                "from": {"name": "Player 1", "id": "P1"},
                "to": None,
            }
        ]
    }
    (root / "Sample_Game_3_events.json").write_text(
        json.dumps(events), encoding="utf-8"
    )

    provider = MetricaProvider()
    sequence = provider.load_tracking(root)

    assert len(sequence.frames) == 2
    assert {player.player_id for player in sequence.frames[0].players} == {
        "Home-Player1",
        "Away-Player2",
    }
    assert sequence.frames[0].ball is not None
    assert sequence.frames[0].frame_source == "metrica_epts_tracking_txt"

    roster = provider.load_roster(root)
    assert roster["Home-Player1"]["position_name"] == "Goalkeeper"
    assert roster["Away-Player2"]["position_name"] == "Right Center Back (4)"

    native_events = provider.load_events(root)
    assert native_events.iloc[0]["Team"] == "Home"
    assert native_events.iloc[0]["Type"] == "SHOT"
    assert native_events.iloc[0]["Subtype"] == "ON TARGET"
    assert native_events.iloc[0]["From"] == "Player1"
    assert sequence.frames[1].event["event_type"] == "SHOT"

    capabilities = provider.get_capabilities(root)
    assert capabilities.continuous_tracking is True
    assert capabilities.dynamic_events is True


def test_metrica_provenance_does_not_assert_redistribution(
    tmp_path: Path,
) -> None:
    """Keep the repository usage statement distinct from a formal license."""
    inputs = _catalog_inputs("metrica-sample-game-1", tmp_path)
    assert inputs["provenance"]["public_distribution_allowed"] is False
