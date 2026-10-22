"""PFF admission gates must preserve failures and never fabricate observations."""
import bz2
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "analytics"))
from football_analytics.pff_audit import (
    AuditConfig, alignment_record, assess_clip, ball, break_reason,
    choose_pair, inspect_events, normalize_frame, scan_match, sha256, xy,
)


def raw(t=10, frame=300, period=1):
    """Build a tiny documented-shaped fixture, explicitly not a real match."""
    home = [{"jerseyNum": "1", "x": 0, "y": 0, "visibility": "VISIBLE", "confidence": "HIGH"},
            {"jerseyNum": "2", "x": 6, "y": 0, "visibility": "VISIBLE", "confidence": "HIGH"}]
    away = [{"jerseyNum": "1", "x": 7, "y": 1, "visibility": "VISIBLE", "confidence": "HIGH"}]
    return {"videoTimeMs": t*1000, "frameNum": frame, "period": period,
            "periodElapsedTime": t, "periodGameClockTime": t,
            "homePlayers": home, "awayPlayers": away,
            "homePlayersSmoothed": [p | {"x": p["x"]+.5} for p in home],
            "awayPlayersSmoothed": [p | {"x": p["x"]+.5} for p in away],
            "balls": [{"x": .2, "y": 0, "z": .1, "visibility": "VISIBLE"}],
            "ballsSmoothed": {"x": .3, "y": 0, "z": .1, "visibility": "VISIBLE"},
            "game_event_id": 1, "possession_event_id": 2}


ROSTER = {k:{"player_id": pid,"name": name} for k,pid,name in
          [("home:1","101","A"),("home:2","102","B"),("away:1","201","D")]}


def event(t=10):
    """Create an event with a distinct video clock and match clock."""
    r=raw(t)
    return {"gameId": 1, "gameEventId": 1, "possessionEventId": 2, "eventTime": t,
            "gameEvents": {"period":1,"gameEventType":"OTB","homeTeam":True,"teamName":"Home", "playerId":101,"playerName":"A"},
            "possessionEvents":{"possessionEventType":"PA","passerPlayerId":101,"passerPlayerName":"A","gameClock":0},
            "stadiumMetadata":{"pitchLength":105,"pitchWidth":68,"homeTeamStartLeft":True},
            **{s+"Players":[p|{"playerId":int(ROSTER[f'{s}:{p["jerseyNum"]}']["player_id"])} for p in r[s+"Players"]] for s in ("home","away")}}


@pytest.mark.parametrize("value", [None,{}, {"x":float("nan"),"y":1},{"x":2,"y":float("inf")},{"x":True,"y":2}])
def test_missing_coordinates_not_imputed(value):
    """Invalid positions never become guessed origin coordinates."""
    assert xy(value) is None


def test_ball_ambiguity_and_height():
    """Multiple candidates remain unavailable and original height is retained."""
    r=raw()
    assert ball(r,"balls")["z"]==.1
    r["balls"]*=2
    assert ball(r,"balls") is None


def test_raw_smooth_identity_and_native_time():
    """Keep same-shirt opponents distinct and do not round fractional seconds."""
    f=normalize_frame(raw(10.012345),ROSTER)
    assert f["time"]==10.012345
    assert f["players"]["home:1"]["raw"]==[0,0]
    assert f["players"]["home:1"]["smooth"]==[.5,0]
    assert f["players"]["away:1"]["player_id"]=="201"


def test_duplicate_shirt_not_arbitrarily_chosen():
    """Duplicate identities are not resolved by nearest distance or last row."""
    r=raw();r["homePlayers"].append(r["homePlayers"][0]|{"x":30})
    f=normalize_frame(r,ROSTER)
    assert f["duplicate_id_count"]==1 and "home:1" not in f["players"]


@pytest.mark.parametrize("t,f,p,reason",[(10,300,1,"duplicate_time"),(9,299,1,"backward_time"),(11,330,1,"time_gap"),(10.04,302,1,"frame_gap"),(10.04,301,2,"period_change"),(10.04,301,1,None)])
def test_temporal_breaks(t,f,p,reason):
    """Do not join across missing frames, reversal or periods."""
    assert break_reason(normalize_frame(raw(),ROSTER),normalize_frame(raw(t,f,p),ROSTER))==reason


def test_alignment_uses_video_clock():
    """A zero event gameClock must not offset the video clock by ten seconds."""
    a=alignment_record(event(),normalize_frame(raw(10.012),ROSTER))
    assert a["delta_seconds"]==pytest.approx(.012)
    assert a["raw_coordinate_delta_median_m"]==0
    assert a["smooth_coordinate_delta_median_m"]==.5


def test_pair_not_event_receiver_or_future():
    """Only one origin frame determines the local role IDs."""
    f=normalize_frame(raw(),ROSTER)
    pair=choose_pair(f,"home")
    assert (pair["carrier"],pair["offball"],pair["defender"])==("home:1","home:2","away:1")
    future=normalize_frame(raw(11,330),ROSTER)
    future["players"]["home:2"]["raw"]=[100,100]
    assert choose_pair(f,"home")==pair


def test_estimated_ball_rejects_origin():
    """Supplier reconstruction is not silently promoted to direct observation."""
    f=normalize_frame(raw(),ROSTER); f["ball"]["visibility"]="ESTIMATED"
    assert choose_pair(f,"home")["status"]=="ball_not_visible_at_origin"


def test_identity_conflict_retained(tmp_path):
    """A reused shirt with incompatible IDs blocks unique identity assignment."""
    a=event();b=event(11);b["homePlayers"][0]["playerId"]=999
    path=tmp_path/"events.json";path.write_text(json.dumps([a,b]))
    _,meta,roster=inspect_events(path)
    assert meta["ambiguous_roster_keys"]==1
    assert roster["home:1"]["player_id"] is None


def test_stream_failures_and_sources_unchanged(tmp_path):
    """A whole stream keeps unmatched events and gap records, without touching input bytes."""
    ep,tp=tmp_path/"events.json",tmp_path/"tracking.bz2"
    ep.write_text(json.dumps([event(5.02),event(5.5),event(100)]))
    with bz2.open(tp,"wt") as f:
        for i in range(180):
            if i==160:continue
            f.write(json.dumps(raw(i/30,i))+"\n")
    hashes=(sha256(ep),sha256(tp))
    audit,_=scan_match(ep,tp)
    assert hashes==(sha256(ep),sha256(tp))
    assert audit["counts"]["frames"]==179
    assert audit["counts"]["frame_gap"]==1
    assert audit["alignment"][0]["status"]=="clock_near"
    assert audit["alignment"][-1]["status"]=="no_same_period_frame_within_50ms"
    assert audit["causal_prediction_admission"]=="not_admitted"
    assert len(audit["candidates"])==3
    assert len(audit["visible_runs"])>0


def test_clip_failure_preserves_roles():
    """Future quality failures do not replace origin-selected identities."""
    frames=[normalize_frame(raw(8+i/30,240+i),ROSTER) for i in range(151)]
    c={"frames":frames,"event_time":10,"side":"home","actor_id":"101"}
    clean=assess_clip(c,{"status":"clock_near"})
    assert clean["status"]=="quality_candidate"
    frames[-1]["players"]["home:2"]["visibility"]="ESTIMATED"
    bad=assess_clip(c,{"status":"clock_near"})
    assert bad["roles"]==clean["roles"]
    assert bad["status"]=="boundary_case" and "estimated_role_positions" in bad["reasons"]


@pytest.mark.parametrize("field,change,expected",[(None,None,"identical_spatial_payload"),("frameNum",999,"same_time_different_frame_number"),("ballsSmoothed",{"x":1,"y":2},"conflicting_spatial_payload")])
def test_duplicate_payload_categories(field,change,expected):
    """Repeated timestamps with different spatial data cannot be silently deduplicated."""
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
    from audit_pff_duplicate_rows import classify
    a,b=raw(),raw()
    if field:b[field]=change
    assert classify(a,b)==expected
