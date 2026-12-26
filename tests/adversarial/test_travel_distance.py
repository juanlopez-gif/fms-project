"""P16-T00a: a MOVE/EMPTY_MOVE cannot last less than its straight distance at profile speed.

Regression of finding P16-T00-NF1: SPEED and CONTINUITY grant TOL per segment and per
junction, so a movement split into many segments could cover speed*T*unit + 2*N*TOL metres.
TRAVEL_DISTANCE grants a single TOL per action, compared exactly.
"""
import json
from pathlib import Path

import pytest

from fms.domain.schemas import Instance, load_instance
from fms.validation.spatial import TOL, verify

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT/'instances/tiny/p6_joint_d05.json'   # source_dock (1,1) -> dock_M0 (3,1): 2 m, 1 s/tick


def with_speed(speed, path=SOURCE):
    data = json.loads(Path(path).read_text())
    for vehicle in data['vehicles']:
        vehicle['profile']['speed'] = speed
    return Instance.model_validate(data)


def movement(kind, speed, ticks, pieces, origin=None):
    """One action from (1,1) to (3,1) in `pieces` segments that spend every tolerance."""
    instance = with_speed(speed)
    vid = instance.vehicles[0].id
    loaded = kind == 'MOVE'
    job = instance.jobs[0].id if loaded else None
    if loaded:
        action = dict(id='m', type='MOVE', vehicle_id=vid, job_id=job, start=0, end=ticks,
                      origin_dock_id='source_dock', destination_dock_id='dock_M0',
                      resources=[dict(kind='vehicle', id=vid)])
        plan = dict(instance_hash=instance.content_hash(), actions=[action], vehicle_timeline=[])
        link = 'm'
    else:
        action = dict(id='e', type='EMPTY_MOVE', vehicle_id=vid, start=0, end=ticks,
                      origin=origin or dict(kind='dock', id='source_dock'),
                      destination=dict(kind='dock', id='dock_M0'))
        plan = dict(instance_hash=instance.content_hash(), actions=[], vehicle_timeline=[action])
        link = 'timeline/e'
    excess = max(2.0 - speed*ticks, 0.0)/(2*pieces - 1) if pieces > 1 else 0.0
    x, segments = 1.0, []
    for k in range(pieces):
        start = x + (excess if k else 0.0)
        end = 3.0 if k == pieces - 1 else start + speed*ticks/pieces + excess
        segments.append(dict(vehicle_id=vid, type=kind, start=k*ticks/pieces, end=(k + 1)*ticks/pieces,
                             start_position=[start, 1.0], end_position=[end, 1.0], start_yaw=0.0,
                             end_yaw=0.0, loaded=loaded, job_id=job, action_id=link))
        x = end
    segments.append(dict(vehicle_id=vid, type='WAIT', start=float(ticks), end=float(instance.horizon),
                          start_position=[3.0, 1.0], end_position=[3.0, 1.0], start_yaw=0.0, end_yaw=0.0,
                          loaded=loaded, job_id=job))
    trajectories = dict(instance_hash=instance.content_hash(), code_snapshot='test',
                        horizon=instance.horizon, segments=segments)
    return instance, trajectories, plan


def codes(report):
    return {d['code'] for d in report['diagnostics']}


@pytest.mark.parametrize('kind', ['MOVE', 'EMPTY_MOVE'])
@pytest.mark.parametrize('speed,pieces', [(0.9999, 12000), ((2.0 - 2.9*TOL)/2, 2)])
def test_tolerance_hidden_in_segments_is_rejected(kind, speed, pieces):
    instance, trajectories, plan = movement(kind, speed, 2, pieces)
    report = verify(instance, trajectories, plan=plan)
    assert not report['valid']
    assert codes(report) == {'TRAVEL_DISTANCE'}
    [diagnostic] = report['diagnostics']
    assert (diagnostic['vehicle_id'], diagnostic['timestamp']) == ('AMR0', 0)


@pytest.mark.parametrize('kind', ['MOVE', 'EMPTY_MOVE'])
@pytest.mark.parametrize('gap,valid', [(0.5, True), (2.9, False)])
def test_single_tolerance_boundary(kind, gap, valid):
    instance, trajectories, plan = movement(kind, (2.0 - gap*TOL)/2, 2, 1)
    report = verify(instance, trajectories, plan=plan)
    assert report['valid'] is valid
    assert ('TRAVEL_DISTANCE' in codes(report)) is not valid


@pytest.mark.parametrize('kind,ticks,pieces', [('MOVE', 2, 1), ('EMPTY_MOVE', 2, 50), ('MOVE', 3, 1), ('EMPTY_MOVE', 3, 4)])
def test_exact_and_slower_movements_are_accepted(kind, ticks, pieces):
    instance, trajectories, plan = movement(kind, 1.0, ticks, pieces)
    report = verify(instance, trajectories, plan=plan)
    assert report['valid'], report['diagnostics']


def test_trace_start_actions_are_checked_without_plan():
    instance, trajectories, plan = movement('EMPTY_MOVE', 0.9999, 2, 12000)
    action = dict(plan['vehicle_timeline'][0], id='timeline/e')
    trace = dict(instance_hash=instance.content_hash(), status='COMPLETED', snapshots=[],
                 events=[dict(type='START', action=action)])
    assert 'TRAVEL_DISTANCE' in codes(verify(instance, trajectories, trace=trace))


@pytest.mark.parametrize('kind', ['initial', 'parking'])
def test_empty_move_from_initial_or_parking(kind):
    # AMR0 starts at source_dock (1,1); park0 is at (1,3), sqrt(8) m from dock_M0.
    ref = dict(kind='initial', id='AMR0') if kind == 'initial' else dict(kind='parking', id='park0')
    instance, trajectories, plan = movement('EMPTY_MOVE', 0.9999, 2, 12000, origin=ref)
    found = codes(verify(instance, trajectories, plan=plan))
    assert 'TRAVEL_DISTANCE' in found
    if kind == 'parking':
        # 3 ticks at 1 m/s reach sqrt(8) m: only the endpoint mismatch of this hand-made route remains.
        instance, trajectories, plan = movement('EMPTY_MOVE', 1.0, 3, 1, origin=ref)
        assert codes(verify(instance, trajectories, plan=plan)) == {'MOVE_ENDPOINT'}


def test_unevaluable_actions_raise_nothing_new():
    instance, trajectories, plan = movement('EMPTY_MOVE', 0.9999, 2, 12000)
    # Unknown vehicle: the existing link checks report the action, no exception is raised.
    plan['vehicle_timeline'][0]['vehicle_id'] = 'ghost'
    report = verify(instance, trajectories, plan=plan)
    assert not report['valid'] and 'ACTION_LINK' in codes(report)
    assert not codes(report) & {'TRAVEL_DISTANCE', 'LINK_FORMAT'}
    # Unresolved reference on an uncovered action: ACTION_COVERAGE as before, no LINK_FORMAT.
    instance, trajectories, plan = movement('MOVE', 0.9999, 2, 12000)
    plan['actions'][0]['origin_dock_id'] = 'nowhere'
    plan['actions'][0]['end'] = 5
    found = codes(verify(instance, trajectories, plan=plan))
    assert 'ACTION_COVERAGE' in found and not found & {'TRAVEL_DISTANCE', 'LINK_FORMAT'}


@pytest.mark.parametrize('end', ['1/0', '1e2000000', float('inf')])
def test_malformed_action_times_raise_nothing_new(end):
    # Verify cycle-1 R1: non-numeric times reached Fraction() and raised ZeroDivisionError
    # (or hung on huge exponents). The base reports ACTION_COVERAGE; that must not change.
    instance, trajectories, plan = movement('MOVE', 1.0, 2, 1)
    plan['actions'].append(dict(plan['actions'][0], id='zz', start='0', end=end))
    report = verify(instance, trajectories, plan=plan)
    assert not report['valid'] and 'ACTION_COVERAGE' in codes(report)
    assert 'TRAVEL_DISTANCE' not in codes(report)


def test_zero_duration_stays_under_zero_travel():
    instance, trajectories, plan = movement('MOVE', 1.0, 2, 1)
    plan['actions'][0]['end'] = 0
    found = codes(verify(instance, trajectories, plan=plan))
    assert 'ZERO_TRAVEL' in found and 'TRAVEL_DISTANCE' not in found


@pytest.fixture(scope='module')
def real_bundle():
    from fms.routing.spacetime_model import solve
    from fms.simulation.spacetime_replay import verify_bundle
    instance = load_instance(SOURCE)
    plan = solve(instance, code_snapshot='5'*64)
    bundle = verify_bundle(instance, plan)
    assert bundle['report']['executable'], bundle['report']['diagnostics']
    return instance, bundle


def test_real_plan_has_no_travel_distance(real_bundle):
    instance, bundle = real_bundle
    report = verify(instance, bundle['trajectories'], plan=bundle['plan'], trace=bundle['trace'])
    assert report['valid'], report['diagnostics']
    assert any(a['type'] == 'MOVE' and a['end'] > a['start'] for a in bundle['plan']['actions'])


def test_real_plan_with_slower_profile_is_rejected(real_bundle):
    instance, bundle = real_bundle
    slow = with_speed(min(v.profile.speed for v in instance.vehicles)/10)
    report = verify(slow, bundle['trajectories'], plan=bundle['plan'])
    flagged = [d for d in report['diagnostics'] if d['code'] == 'TRAVEL_DISTANCE']
    assert flagged and not report['valid']
    moving = [a for a in bundle['plan']['actions'] if a['type'] == 'MOVE']
    moving += [a for a in bundle['plan']['vehicle_timeline'] if a['type'] == 'EMPTY_MOVE']
    assert {(d['vehicle_id'], d['timestamp']) for d in flagged} <= {(a['vehicle_id'], a['start']) for a in moving}
