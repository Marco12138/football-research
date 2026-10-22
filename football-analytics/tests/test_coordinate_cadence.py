"""Synthetic cadence assertions: no vendor data or human opinions."""
from copy import deepcopy

from football_analytics.coordinate_cadence import CoordinateCadence, diagnose_frames
from football_analytics import pff_network as pn
from test_pff_network import case_fixture


def feed(xs: list[float]) -> list[dict]:
    """Replay exact synthetic held pairs at30Hz."""
    d=CoordinateCadence()
    return [d.push(time=i/30,frame=i,period=1,identity='a',xy=[x,0],visibility='VISIBLE') for i,x in enumerate(xs)]


def test_periodic_holds_do_not_double_rate():
    readings=feed([.3*(i//2) for i in range(22)])
    r=readings[20]
    assert r['cadence_supported'] and abs(r['decision_rate_mps']-4.5)<1e-9
    assert abs(r['record_rate_mps']-9)<1e-9
    assert readings[21]['repeated_xy'] and not readings[21]['quality_hold']


def test_large_update_survives_cadence_correction_and_holds():
    xs=[.3*(i//2) for i in range(20)]+[20,20,20.1,20.1,20.2,20.2]
    r=feed(xs)
    assert r[20]['suspected_jump'] and r[21]['quality_hold']
    assert r[22]['quality_hold'] and not r[24]['quality_hold']


def test_stationary_interval_does_not_dilute_a_jump():
    r=feed([0]*100+[3])[-1]
    assert not r['cadence_supported'] and r['suspected_jump']
    assert r['decision_rate_mps']>80


def test_visibility_and_clock_reset_cadence():
    d=CoordinateCadence()
    for i in range(20):d.push(time=i/30,frame=i,period=1,identity='a',xy=[i//2*.3,0],visibility='VISIBLE')
    r=d.push(time=20/30,frame=20,period=1,identity='a',xy=[3,0],visibility='ESTIMATED')
    assert r['break_reason']=='visibility_change' and not r['cadence_supported']
    r=d.push(time=20/30,frame=21,period=1,identity='a',xy=[4,0],visibility='ESTIMATED')
    assert r['break_reason']=='clock_or_frame_gap'


def test_diagnostics_do_not_use_future_or_modify_coordinates():
    c=case_fixture();before=deepcopy(c)
    expected=diagnose_frames(c['frames'][:2])
    c['frames'][2]['players']['a']['raw']=[99,99]
    assert diagnose_frames(c['frames'])[:2]==expected
    assert before['frames'][:2]==c['frames'][:2]


def test_single_noncentral_anomaly_keeps_unaffected_network():
    c=case_fixture();c['frames'][1]['players']['d']['raw']=[99,99]
    r=pn.build_replay(c,pn.NetworkConfig())['frames']
    assert r[1]['graph'] and r[1]['quality_excluded_ids']==['d']
    assert r[1]['lane']['fixed_defender'] is None


def test_edge_changes_distinguish_radius_coverage_and_quality():
    c=case_fixture();c['frames'][0]['players']['b']['raw']=[14.99,0]
    c['frames'][1]['players']['b']['raw']=[15.01,0]
    r=pn.build_replay(c,pn.NetworkConfig())['frames'][1]
    assert next(x for x in r['edge_changes'] if x['edge_id']=='a|b')['causes']==['distance_threshold_crossing']
    c=case_fixture();c['frames'][1]['players']['b']['visibility']='ESTIMATED'
    r=pn.build_replay(c,pn.NetworkConfig())['frames'][1]
    assert 'visibility_or_identity_change' in r['change_categories']


def test_raw_quality_survives_smoothed_display():
    c=case_fixture();c['frames'][1]['players']['a']['raw']=[80,0]
    r=pn.build_replay(c,pn.NetworkConfig(layer='smooth'))['frames'][1]
    assert r['status']=='quality_warning' and r['graph'] is None


def test_declared_schema_and_original_native_rows():
    c=case_fixture();r=pn.build_replay(c,pn.NetworkConfig())
    assert r['cadence_policy']['version']=='coordinate-cadence-v1'
    assert all('edge_changes' in f and 'coordinate_diagnostics' in f for f in r['frames'])
    assert [f['time'] for f in r['frames']]==[f['time'] for f in c['frames']]
